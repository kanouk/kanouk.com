import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import test from "node:test";
import { d1 } from "./d1-fixture.mjs";
import { clearEdgeMemo } from "../src/utils/edge-memo.mjs";
import { postListStamp, sharedPostList, termListKey } from "../src/utils/post-list-memo.mjs";

test("articles with the same terms share one post-list read", async () => {
	clearEdgeMemo();
	let loads = 0;
	const load = async () => {
		loads += 1;
		await new Promise((resolve) => setTimeout(resolve, 5));
		return { entries: [{ id: "a" }], cacheHint: { tags: ["posts"] } };
	};
	const key = termListKey("tag", ["kyoto", "cafe"], 4);
	assert.equal(key, termListKey("tag", ["cafe", "kyoto"], 4));
	assert.notEqual(key, termListKey("category", ["cafe", "kyoto"], 4));
	assert.notEqual(key, termListKey("tag", ["cafe", "kyoto"], 5));
	const [first, second] = await Promise.all([sharedPostList(key, load), sharedPostList(key, load)]);
	assert.equal(loads, 1, "concurrent renders share the in-flight read");
	assert.equal(first, second);
	assert.equal(await sharedPostList(key, load), first);
	assert.equal(loads, 1, "later renders reuse the kept answer");
});

test("a failed post-list read is not kept", async () => {
	clearEdgeMemo();
	let loads = 0;
	const failing = async () => {
		loads += 1;
		return { entries: [], error: new Error("D1 overloaded") };
	};
	await sharedPostList("recent:4", failing);
	await sharedPostList("recent:4", failing);
	assert.equal(loads, 2);
	await assert.rejects(sharedPostList("recent:thrown", async () => { throw new Error("boom"); }));
	assert.deepEqual(await sharedPostList("recent:thrown", async () => ({ entries: [] })), { entries: [] });
});

const CHANGE_GEN_UP = readFileSync(new URL("../migrations/kanouk/0002_change_gen.up.sql", import.meta.url), "utf8");
const POSTS_GEN_UP = readFileSync(new URL("../migrations/kanouk/0003_posts_gen.up.sql", import.meta.url), "utf8");

function stampedFixture() {
	const sqlite = new DatabaseSync(":memory:");
	sqlite.exec(`
		CREATE TABLE taxonomies (id TEXT PRIMARY KEY, name TEXT, slug TEXT, label TEXT, translation_group TEXT, locale TEXT);
		CREATE TABLE content_taxonomies (collection TEXT, entry_id TEXT, taxonomy_id TEXT, PRIMARY KEY (collection, entry_id, taxonomy_id));
		CREATE TABLE _emdash_taxonomy_defs (id TEXT PRIMARY KEY, name TEXT, collections TEXT);
		CREATE TABLE ec_posts (id TEXT PRIMARY KEY, title TEXT, status TEXT, deleted_at TEXT, translation_group TEXT, locale TEXT, published_at TEXT, draft_revision_id TEXT);
		CREATE TABLE ec_photos (id TEXT PRIMARY KEY, album TEXT, status TEXT, deleted_at TEXT, position REAL);
		INSERT INTO ec_posts VALUES ('p1', 'one', 'published', NULL, 'p1', 'ja', '2026-11-30', NULL);
		INSERT INTO ec_posts VALUES ('p2', 'two', 'published', NULL, 'p2', 'ja', '2026-12-02', NULL);
		INSERT INTO taxonomies VALUES ('t1', 'tag', 'ai', 'AI', 't1', 'ja');
	`);
	sqlite.exec(CHANGE_GEN_UP);
	sqlite.exec(POSTS_GEN_UP);
	return { sqlite, db: d1(sqlite) };
}

test("a deleted post leaves 「続けて読む」 on the next render, not after the TTL", async () => {
	clearEdgeMemo();
	const { sqlite, db } = stampedFixture();
	let loads = 0;
	const load = async () => {
		loads += 1;
		const rows = sqlite.prepare("SELECT id FROM ec_posts WHERE status = 'published' AND deleted_at IS NULL ORDER BY published_at DESC").all();
		return { entries: rows.map((row) => ({ id: row.id })) };
	};
	const read = async () => sharedPostList("recent:4", load, { stamp: await postListStamp(db) });

	assert.deepEqual((await read()).entries.map((post) => post.id), ["p2", "p1"]);
	assert.deepEqual((await read()).entries.map((post) => post.id), ["p2", "p1"]);
	assert.equal(loads, 1, "unchanged posts reuse the kept list");

	sqlite.exec("UPDATE ec_posts SET title = 'edited', draft_revision_id = 'r2' WHERE id = 'p1'");
	await read();
	assert.equal(loads, 1, "a title edit or draft save keeps the list (TTL as before)");

	sqlite.exec("UPDATE ec_posts SET deleted_at = '2026-12-02T08:00:00Z' WHERE id = 'p1'");
	assert.deepEqual((await read()).entries.map((post) => post.id), ["p2"]);
	assert.equal(loads, 2);

	sqlite.exec("UPDATE ec_posts SET status = 'draft' WHERE id = 'p2'");
	assert.deepEqual((await read()).entries.map((post) => post.id), []);

	sqlite.exec("UPDATE ec_posts SET status = 'published', deleted_at = NULL");
	assert.deepEqual((await read()).entries.map((post) => post.id), ["p2", "p1"]);
	const before = loads;
	sqlite.exec("INSERT INTO content_taxonomies VALUES ('posts', 'p1', 't1')");
	await read();
	assert.equal(loads, before + 1, "a tag change turns the list over");
});

test("without the change stamps the post lists fall back to the TTL", async () => {
	clearEdgeMemo();
	const sqlite = new DatabaseSync(":memory:");
	const db = d1(sqlite);
	assert.equal(await postListStamp(db), null);
	assert.equal(await postListStamp(undefined), null);
	let loads = 0;
	const load = async () => ({ entries: [{ id: String(++loads) }] });
	await sharedPostList("recent:4", load, { stamp: await postListStamp(db) });
	await sharedPostList("recent:4", load, { stamp: null });
	assert.equal(loads, 1);
});
