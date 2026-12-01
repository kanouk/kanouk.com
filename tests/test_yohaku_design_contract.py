from __future__ import annotations

import json
from pathlib import Path
import re
import unittest


REPO_ROOT = Path(__file__).parents[1]
WEB_ROOT = REPO_ROOT / "apps/web"


def load_jsonc(path: Path) -> dict[str, object]:
    source = re.sub(r"^\s*//.*$", "", path.read_text(), flags=re.MULTILINE)
    source = re.sub(r",\s*([}\]])", r"\1", source)
    return json.loads(source)


class YohakuDesignContractTests(unittest.TestCase):
    def test_blog_and_photos_are_declared_as_worker_custom_domains(self) -> None:
        config = load_jsonc(WEB_ROOT / "wrangler.jsonc")
        self.assertTrue(config.get("workers_dev"))
        self.assertTrue(config.get("preview_urls"))
        routes = config.get("routes")
        self.assertIsInstance(routes, list)
        self.assertEqual(
            routes,
            [
                {"pattern": "blog.kanouk.com", "custom_domain": True},
                {"pattern": "photos.kanouk.com", "custom_domain": True},
            ],
        )

    def test_ga4_continuity_is_limited_to_production_hosts(self) -> None:
        head = (WEB_ROOT / "src/components/YohakuHead.astro").read_text()
        self.assertIn('const GA4_MEASUREMENT_ID = "G-94EQ0WN7B9"', head)
        self.assertIn('["blog.kanouk.com", "photos.kanouk.com"]', head)
        self.assertIn("Astro.url.hostname", head)
        self.assertIn("googletagmanager.com/gtag/js", head)

    def test_pages_do_not_define_route_specific_style_systems(self) -> None:
        offenders = [
            str(path.relative_to(WEB_ROOT))
            for path in (WEB_ROOT / "src/pages").rglob("*.astro")
            if "<style" in path.read_text()
        ]
        self.assertEqual(offenders, [])

    def test_article_lead_and_body_share_one_reading_axis(self) -> None:
        css = (WEB_ROOT / "src/styles/theme.css").read_text()
        for selector in (".article-lead", ".article-main"):
            self.assertRegex(css, rf"{re.escape(selector)}\s*\{{[^}}]*grid-column:\s*1;")

    def test_image_lists_do_not_add_mechanical_rules_below_every_image(self) -> None:
        css = (WEB_ROOT / "src/styles/theme.css").read_text()
        album_overlay = re.search(r"\.album-overlay\s*\{([^}]*)\}", css)
        photo_copy = re.search(
            r"\.photo-card__title\s*\{([^}]*)\}",
            css,
        )
        self.assertIsNotNone(album_overlay)
        self.assertIsNotNone(photo_copy)
        self.assertNotIn("border-top", album_overlay.group(1))
        self.assertNotIn("border-top", photo_copy.group(1))

    def test_album_photos_flow_left_to_right_in_chronological_order(self) -> None:
        css = (WEB_ROOT / "src/styles/theme.css").read_text()
        page = (WEB_ROOT / "src/pages/albums/[slug].astro").read_text()
        photo_grid = re.search(r"\.photo-grid\s*\{([^}]*)\}", css)
        self.assertIsNotNone(photo_grid)
        declarations = photo_grid.group(1)
        self.assertIn("display: grid", declarations)
        self.assertIn("grid-template-columns: repeat(5, minmax(0, 1fr))", declarations)
        self.assertRegex(css, r"\.photo-grid\[data-custom-size\]\s*\{[^}]*grid-template-columns:\s*repeat\(auto-fill")
        self.assertIn("grid-auto-flow: row", declarations)
        self.assertNotRegex(declarations, r"(?:^|;)\s*columns\s*:")
        self.assertIn("chronologicalPhotos.map", page)

    def test_album_thumbnails_are_square_crops_with_a_persistent_size_control(self) -> None:
        css = (WEB_ROOT / "src/styles/theme.css").read_text()
        page = (WEB_ROOT / "src/pages/albums/[slug].astro").read_text()
        size_utility = (WEB_ROOT / "src/utils/photo-grid-size.mjs").read_text()
        self.assertIn('class="photo-card__media"', page)
        self.assertIn("crop", page)
        self.assertRegex(css, r"\.photo-card__media\s*\{[^}]*aspect-ratio:\s*1;")
        self.assertRegex(
            css,
            r"\.photo-card__media img\s*\{[^}]*object-fit:\s*cover;",
        )
        self.assertIn('type="range"', page)
        self.assertIn("data-photo-grid-size-input", page)
        self.assertIn("localStorage.getItem(PHOTO_GRID_SIZE.storageKey)", page)
        self.assertIn("localStorage.setItem(PHOTO_GRID_SIZE.storageKey", page)
        self.assertIn('"yohaku:photo-grid-size"', size_utility)
        # Issue #98: the slider sits in a toolbar above the grid, not floating over photos.
        self.assertIn('<div class="album-toolbar">', page)
        self.assertNotRegex(css, r"\.photo-grid-size\s*\{[^}]*position:\s*fixed;")

    def test_japanese_headings_disable_proportional_compression(self) -> None:
        css = (WEB_ROOT / "src/styles/theme.css").read_text()
        headings = re.search(r"h1, h2, h3, h4, h5, h6\s*\{([^}]*)\}", css)
        self.assertIsNotNone(headings)
        self.assertIn('font-feature-settings: "palt" 0', headings.group(1))
        self.assertIn("letter-spacing: 0.01em", headings.group(1))

    def test_cms_images_publish_a_css_aspect_ratio_before_decode(self) -> None:
        component = (WEB_ROOT / "src/components/YohakuImage.astro").read_text()
        css = (WEB_ROOT / "src/styles/theme.css").read_text()
        self.assertIn("const aspectRatio = width && height ? width / height", component)
        self.assertIn("--yohaku-image-ratio:${aspectRatio}", component)
        self.assertIn('class:list={["yohaku-image", className]}', component)
        self.assertIn("aspect-ratio: var(--yohaku-image-ratio, auto)", css)

    def test_public_typography_prefers_local_noto_without_network_bootstrap(self) -> None:
        config = (WEB_ROOT / "astro.config.mjs").read_text()
        head = (WEB_ROOT / "src/components/YohakuHead.astro").read_text()
        css = (WEB_ROOT / "src/styles/theme.css").read_text()
        self.assertNotIn("fontProviders", config)
        self.assertNotIn("<Font", head)
        self.assertNotIn('from "astro:assets"', head)
        self.assertIn('--font-body: "Noto Sans JP"', css)
        self.assertIn('--font-mono: "SFMono-Regular"', css)

    def test_public_images_use_bounded_responsive_cloudflare_variants(self) -> None:
        component = (WEB_ROOT / "src/components/YohakuImage.astro").read_text()
        worker = (WEB_ROOT / "src/worker.ts").read_text()
        self.assertIn("(preview || cropSafely) && !lowResolution", component)
        self.assertIn("/_yohaku/media/preview-v2/", component)
        self.assertIn("/_yohaku/media/external-v1/", component)
        self.assertIn("const allowedWidths = [320, 480, 768, 1200, 1600]", component)
        self.assertIn(
            "const RESPONSIVE_WIDTHS = new Set([320, 480, 768, 1200, 1600])",
            worker,
        )
        self.assertIn('format: "avif" | "webp"', worker)
        self.assertIn('fit: "scale-down"', worker)
        self.assertIn('format === "avif" ? 62 : 78', worker)
        self.assertIn("isTrustedLegacyImageUrl", worker)
        self.assertIn('<source type="image/avif"', component)
        self.assertIn("srcset={webpSrcset}", component)
        self.assertIn("sizes={responsiveSizes}", component)

        portable = (WEB_ROOT / "src/components/YohakuPortableImage.astro").read_text()
        album_archive = (WEB_ROOT / "src/pages/albums/index.astro").read_text()
        album_detail = (WEB_ROOT / "src/pages/albums/[slug].astro").read_text()
        self.assertIn("<YohakuImage", portable)
        self.assertIn("preview", portable)
        self.assertIn("priority={index < 4}", album_archive)
        self.assertIn("crop", album_detail)
        self.assertIn("preview", album_detail)
        self.assertIn("priority={index < 3}", album_detail)

    def test_album_archive_bounds_cover_size_across_breakpoints(self) -> None:
        css = (WEB_ROOT / "src/styles/theme.css").read_text()
        album_grid = re.search(r"\.album-grid\s*\{([^}]*)\}", css)
        album_card = re.search(r"\.album-card\s*\{([^}]*)\}", css)
        album_cover = re.search(r"\.album-card \.cover\s*\{([^}]*)\}", css)
        album_overlay = re.search(r"\.album-overlay\s*\{([^}]*)\}", css)
        self.assertIsNotNone(album_grid)
        self.assertIsNotNone(album_card)
        self.assertIsNotNone(album_cover)
        self.assertIsNotNone(album_overlay)
        self.assertIn("repeat(auto-fill, minmax(11.25rem, 1fr))", album_grid.group(1))
        self.assertIn("position: relative", album_card.group(1))
        self.assertIn("aspect-ratio: 1", album_cover.group(1))
        self.assertIn("position: absolute", album_overlay.group(1))
        self.assertIn(
            '.album-card:hover .cover img:not([data-low-resolution="true"])',
            css,
        )
        self.assertIn(
            '.album-card .cover img[data-low-resolution="true"]',
            css,
        )
        self.assertRegex(
            css,
            r"@media \(max-width: 34rem\)[\s\S]*?\.album-grid\s*\{[^}]*repeat\(2, minmax\(0, 1fr\)\)",
        )

    def test_photo_detail_shows_the_caption_below_the_photo_without_filename_titles(self) -> None:
        detail = (WEB_ROOT / "src/pages/p/[slug].astro").read_text()
        album = (WEB_ROOT / "src/pages/albums/[slug].astro").read_text()
        css = (WEB_ROOT / "src/styles/theme.css").read_text()
        self.assertIn("publicPhotoTitle", detail)
        # Issue #97: nothing covers the photo; the caption is a row under the stage.
        self.assertIn('class="photo-overlay viewer-caption"', detail)
        self.assertIn('class="photo-overlay__copy"', detail)
        self.assertNotIn("<h1 {...photo.edit.title}>{photo.data.title}</h1>", detail)
        self.assertIn("publicPhotoTitle", album)
        overlay = re.search(r"\.photo-overlay\s*\{([^}]*)\}", css)
        self.assertIsNotNone(overlay)
        self.assertNotIn("position: absolute", overlay.group(1))
        self.assertIn(".sr-only { position: absolute !important;", css)

    def test_article_uses_one_reading_axis_without_duplicate_left_metadata(self) -> None:
        article = (WEB_ROOT / "src/pages/posts/[slug].astro").read_text()
        theme = (WEB_ROOT / "src/styles/theme.css").read_text()
        self.assertNotIn('class="article-meta-col"', article)
        self.assertIn('class="article-footer-tags"', article)
        self.assertIn(".article-lead { grid-column: 1;", theme)
        self.assertIn(".article-main { grid-column: 1;", theme)

    def test_home_cards_and_sidebar_share_the_requested_visual_language(self) -> None:
        home = (WEB_ROOT / "src/pages/index.astro").read_text()
        card = (WEB_ROOT / "src/components/PostCard.astro").read_text()
        sidebar = (WEB_ROOT / "src/components/SidebarTaxonomies.astro").read_text()
        theme = (WEB_ROOT / "src/styles/theme.css").read_text()
        self.assertIn("getPostExcerpt", home)
        self.assertIn("excerpt={getPostExcerpt", home)
        self.assertIn('variant="list"', home)
        self.assertLess(card.index('class="card-media"'), card.index('class="card-body"'))
        # Cards show date and reading time, not categories (the sidebar lists them).
        self.assertNotIn("card-category", card)
        self.assertNotIn("categories", card)
        # The thumbnail fills its box whatever the image size or ratio.
        thumbnail = re.search(r"\.card-image img\s*\{([^}]*)\}", theme)
        self.assertIsNotNone(thumbnail)
        self.assertIn("position: absolute; inset: 0;", thumbnail.group(1))
        self.assertIn("object-fit: cover", thumbnail.group(1))
        self.assertNotIn('.card-image img[data-low-resolution="true"]', theme)
        self.assertIn('class="widget__title"', sidebar)
        self.assertIn("<Folder", sidebar)
        self.assertIn("<Tags", sidebar)
        self.assertIn("border-radius: 999px", theme)
        self.assertIn(".widget-categories > li:last-child { border-bottom: 0; }", theme)

    def test_article_taxonomies_and_age_use_publication_context(self) -> None:
        article = (WEB_ROOT / "src/pages/posts/[slug].astro").read_text()
        theme = (WEB_ROOT / "src/styles/theme.css").read_text()
        # Categories appear only in the breadcrumb and the article footer.
        self.assertNotIn("article-meta-categories", article)
        self.assertIn('getEntryTerms("posts", post.data.id, "category")', article)
        self.assertIn('getEntryTerms("posts", post.data.id, "tag")', article)
        # The author and age are shown only to signed-in admins, whose requests
        # bypass the shared cache.
        self.assertIn("const showByline = Boolean(Astro.locals.user)", article)
        self.assertIn("showByline && (", article)
        self.assertIn('class="article-footer-tags"', article)
        self.assertIn("post.data.publishedAt ?? post.data.createdAt", article)
        footer_tag = re.search(r"\.article-footer-tag\s*\{([^}]*)\}", theme)
        self.assertIsNotNone(footer_tag)
        self.assertNotIn("border:", footer_tag.group(1))
        self.assertNotIn("background:", footer_tag.group(1))

    def test_article_detail_uses_requested_content_order(self) -> None:
        article = (WEB_ROOT / "src/pages/posts/[slug].astro").read_text()
        theme = (WEB_ROOT / "src/styles/theme.css").read_text()
        breadcrumb = article.index('class="article-breadcrumb"')
        title = article.index('class="article-title"')
        metadata = article.index('class="article-meta"')
        toc = article.index('class="toc article-toc"')
        body = article.index('class="article-content"')
        tags = article.index('class="article-footer-tags"')
        self.assertLess(breadcrumb, title)
        self.assertLess(title, metadata)
        self.assertLess(metadata, toc)
        self.assertLess(toc, body)
        self.assertLess(body, tags)
        self.assertNotIn('class="article-hero"', article)
        self.assertIn("word-break: auto-phrase", theme)
        phrases = (WEB_ROOT / "src/utils/title-phrases.mjs").read_text()
        self.assertIn("titleSegments = titlePhrases(post.data.title)", article)
        self.assertIn('new Intl.Segmenter("ja", { granularity: "word" })', phrases)
        self.assertIn(".article-title__segment { white-space: nowrap; }", theme)

    def test_gallery_image_styles_are_scoped_away_from_the_site_logo(self) -> None:
        gallery = (
            WEB_ROOT / "plugins/yohaku-content-blocks/src/astro/Gallery.astro"
        ).read_text()
        head = (WEB_ROOT / "src/components/YohakuHead.astro").read_text()
        theme = (WEB_ROOT / "src/styles/theme.css").read_text()
        self.assertIn(".yohaku-gallery :global(img)", gallery)
        self.assertNotRegex(gallery, r"(?m)^\s*:global\(img\)\s*\{")
        self.assertRegex(
            theme,
            r"\.site-brand__image\s*\{[^}]*border:\s*0;[^}]*background:\s*transparent;",
        )
        self.assertIn("background: transparent", head)

    def test_profile_and_kano_favicon_are_shared_across_blog_pages(self) -> None:
        base = (WEB_ROOT / "src/layouts/Base.astro").read_text()
        article = (WEB_ROOT / "src/pages/posts/[slug].astro").read_text()
        profile = (WEB_ROOT / "src/components/ProfileCard.astro").read_text()
        head = (WEB_ROOT / "src/components/YohakuHead.astro").read_text()
        self.assertIn("hasPageProfileSidebar", base)
        self.assertIn("<ProfileCard />", article)
        self.assertIn('src="/kano-profile.webp"', profile)
        # The kanolog.net profile box's mini cover sits above the icon and stays decorative.
        self.assertRegex(
            profile,
            r'profile-card__cover" aria-hidden="true">[\s\S]*src="/kano-profile-cover\.webp"[\s\S]*alt=""[\s\S]*profile-card__visual',
        )
        self.assertTrue((WEB_ROOT / "public/kano-profile-cover.webp").is_file())
        self.assertIn('href="/favicon.svg"', head)
        self.assertIn('href="/kano-profile.png"', head)

    def test_article_archive_selector_is_bounded_with_full_history_link(self) -> None:
        archive_nav = (WEB_ROOT / "src/components/PostArchiveNav.astro").read_text()
        self.assertIn("getPostArchiveMonths(24)", archive_nav)
        self.assertIn('href="/archives"', archive_nav)
        self.assertIn("selectedArchive", archive_nav)
        self.assertIn(
            "selected={archive.year === selected.year && archive.month === selected.month}",
            archive_nav,
        )

    def test_semantic_quote_resets_the_generic_blockquote_frame(self) -> None:
        quote = (
            WEB_ROOT
            / "plugins/yohaku-content-blocks/src/astro/Quote.astro"
        ).read_text()
        components = (
            WEB_ROOT
            / "plugins/yohaku-content-blocks/src/astro/index.ts"
        ).read_text()
        self.assertIn('class="yohaku-quote__body"', quote)
        body = re.search(r"\.yohaku-quote__body\s*\{([^}]*)\}", quote)
        self.assertIsNotNone(body)
        self.assertIn("padding: 0", body.group(1))
        self.assertIn("border: 0", body.group(1))
        self.assertIn("font: inherit", body.group(1))
        self.assertIn('"yohaku.quote": Quote', components)


if __name__ == "__main__":
    unittest.main()
