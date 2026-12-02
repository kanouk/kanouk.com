import { changeGenerations } from "./change-gen.mjs";
import { edgeMemo } from "./edge-memo.mjs";

// Article-independent post lists (newest posts, posts with a given tag or
// category). Every article sharing the same terms asks EmDash the same
// question, and each answer costs D1 hundreds to thousands of rows (the
// taxonomy join is sorted by date across every tagged post). Keep each answer
// in the isolate for a few minutes, like the sidebar counts, and let concurrent
// cold renders share one in-flight read. Results hold Dates and full entries,
// so they stay in memory instead of the Cache API. Errors are never kept.
export const POST_LIST_TTL_SECONDS = 300;
const inFlight = new Map();

// A post leaving the published set (unpublished, trashed, deleted), a new
// post, a moved publication date or a changed tag/category turns one of these
// stamps over (migrations kanouk/0002 and 0003). Keying the lists by them drops
// a deleted post from 「続けて読む」 on the next render instead of after the
// TTL; otherwise the re-render that follows EmDash's route-cache purge would
// store the stale list in the page cache again. Title or excerpt edits move no
// stamp and still turn over with the TTL, as before.
export const POST_LIST_STAMPS = Object.freeze(["posts", "terms"]);

/** @param {any} database @returns {Promise<string | null>} */
export function postListStamp(database) {
	return changeGenerations(database, POST_LIST_STAMPS);
}

/**
 * @template {{ error?: unknown }} T
 * @param {string} key
 * @param {() => Promise<T>} load
 * @param {{ stamp?: string | null }} [options]  from postListStamp(); without one
 *   the list is kept for the TTL only.
 * @returns {Promise<T>}
 */
export function sharedPostList(key, load, { stamp = null } = {}) {
	const memoKey = stamp ? `${key}@${stamp}` : key;
	const pending = inFlight.get(memoKey);
	if (pending) return pending;
	const promise = edgeMemo(`post-list:${memoKey}`, POST_LIST_TTL_SECONDS, load, {
		cacheable: (value) => !value?.error,
		shared: false,
	}).finally(() => inFlight.delete(memoKey));
	inFlight.set(memoKey, promise);
	return promise;
}

/** Memo key for a term filter: the order of slugs does not change the answer. */
export function termListKey(taxonomy, slugs, limit) {
	return `${taxonomy}:${[...slugs].sort().join(",")}:${limit}`;
}
