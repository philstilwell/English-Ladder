import json
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

from bs4 import BeautifulSoup
import editorial
import update_site
from story_lessons import STORIES

ROOT = Path(__file__).resolve().parents[1]


class EditorialTests(unittest.TestCase):
    def test_daily_stories_navigation_keeps_the_readers_chosen_level_on_rebuild(self):
        from site_quality import enhance_page
        page = BeautifulSoup(editorial.document('Grammar', '<h1>Grammar lesson</h1><p>Lesson</p>', prefix='../'), 'html.parser')
        enhance_page(page, ROOT/'grammar-concepts/concept-59.html', '../')
        link = page.select_one('.site-links a[href="../beginner.html"]')
        self.assertEqual('Daily Stories', link.get_text())
        self.assertTrue(link.has_attr('data-level-link'))

    def test_optional_grammar_notes_are_collapsed_and_retained_in_ai_material(self):
        from grammar_curriculum import load_curriculum
        from ai_extensions import grammar_prompts
        for concept in load_curriculum():
            if not concept.get('more_detail'):
                continue
            with self.subTest(concept=concept['number']):
                page = BeautifulSoup((ROOT / f'grammar-concepts/concept-{concept["number"]:02}.html').read_text(), 'html.parser')
                notes = page.select_one('#core-idea details')
                self.assertIsNotNone(notes)
                self.assertFalse(notes.has_attr('open'))
                self.assertIn('optional', notes.summary.get_text().lower())
                self.assertEqual(concept['more_detail'], [p.get_text() for p in notes.select('p')])
                for paragraph in concept['rules']:
                    self.assertIn(paragraph, [p.get_text() for p in page.select('#core-idea > p')])
                for extension in grammar_prompts(concept):
                    for paragraph in concept['more_detail']:
                        self.assertIn(paragraph, extension['text'])

    def test_all_grammar_lessons_and_directory_keep_their_original_graphics(self):
        from grammar_curriculum import load_curriculum
        directory=BeautifulSoup((ROOT/'grammar-concepts.html').read_text(),'html.parser')
        previews=directory.select('[data-library-item] .grammar-thumb img')
        self.assertEqual(len(load_curriculum()),len(previews))
        for concept,preview in zip(load_curriculum(),previews):
            number=concept['number']
            image=f'assets/grammar-concepts/concept-{number:02}.png'
            with self.subTest(concept=number):
                page=BeautifulSoup((ROOT/f'grammar-concepts/concept-{number:02}.html').read_text(),'html.parser')
                images=page.select('.concept-graphic img')
                self.assertEqual(1,len(images))
                self.assertEqual('../'+image,images[0]['src'])
                from PIL import Image
                with Image.open(ROOT/image) as graphic:
                    self.assertEqual(tuple(map(str,graphic.size)),(images[0]['width'],images[0]['height']))
                self.assertIn(concept['title'],images[0]['alt'])
                trigger=images[0].parent
                self.assertEqual('../'+image,trigger['href'])
                self.assertEqual(trigger['href'],trigger['data-lightbox-src'])
                self.assertIsNotNone(page.select_one('.image-lightbox [role="dialog"]'))
                self.assertEqual('https://englishladder.com/'+image,page.select_one('meta[property="og:image"]')['content'])
                self.assertEqual(image,preview['src'])
                self.assertEqual('lazy',preview['loading'])
                self.assertEqual(f'grammar-concepts/concept-{number:02}.html',preview.parent['href'])
                self.assertTrue((ROOT/image).is_file())

    def test_all_curated_lessons_are_consistent_and_level_specific(self):
        for story in STORIES:
            readings = set()
            for level in update_site.LEVELS:
                data = story["levels"][level["name"].lower()]
                config = dict(level, min_sentence_count=6, min_vocabulary_count=3, min_quiz_count=5)
                self.assertEqual([], update_site.validate_lesson_data(data, config))
                readings.add(tuple(data["news_brief_sentences"]))
            self.assertEqual(3, len(readings))

    def test_news_selection_avoids_repeats_and_varies_emotional_tone(self):
        entries = [
            dict(title="War leaves people dead", summary="A report on war victims.", link="https://example.com/war"),
            dict(title="A new discovery", summary="Scientists have discovered a new species.", link="https://example.com/science"),
            dict(title="A different discovery", summary="A discovery about local birds.", link="https://example.com/birds"),
        ]
        self.assertEqual("https://example.com/science", update_site.select_news_entry(entries)["link"])
        self.assertEqual("https://example.com/birds", update_site.select_news_entry(entries, ["https://example.com/science"])["link"])
        self.assertIsNone(update_site.select_news_entry([dict(title="Missing evidence", link="javascript:alert(1)")]))

    def test_daily_news_skips_explicitly_excluded_links(self):
        entries = [
            dict(title="A new discovery", summary="Scientists have discovered a new species.",
                 link="https://example.com/science"),
            dict(title="A different discovery", summary="A discovery about local birds.",
                 link="https://example.com/birds"),
        ]

        class FeedResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self, size):
                return b"<rss></rss>"

        with TemporaryDirectory() as directory, \
                patch.object(update_site, 'ARCHIVE_DIR', Path(directory)), \
                patch.object(update_site, 'urlopen', return_value=FeedResponse()), \
                patch.object(update_site.feedparser, 'parse', return_value=type('Feed', (), {'entries': entries})()), \
                patch.object(update_site, 'fetch_article_evidence', return_value='Evidence text'):
            selected = update_site.get_daily_news(
                datetime(2026, 9, 6, tzinfo=timezone.utc),
                excluded_links={"https://example.com/science"})

        self.assertEqual("https://example.com/birds", selected["link"])

    def test_guided_rendering_is_repeatable_and_removes_retired_prereading(self):
        speaking_activities = set()
        for level in update_site.LEVELS:
            schema = update_site.build_response_schema(level)
            self.assertNotIn("prediction", schema["properties"])
            self.assertNotIn("prediction", schema["required"])
            data = STORIES[0]['levels'][level['name'].lower()]
            node = BeautifulSoup(update_site.render_lesson_html(data, level, datetime(2026, 9, 5, tzinfo=timezone.utc)), 'html.parser').details
            discussion = node.select_one('.discussion')
            self.assertEqual(6, len(discussion.select('ol > li')))
            self.assertEqual(data['discussion'], [item.get_text() for item in discussion.select('ol > li')[:2]])
            self.assertIsNone(discussion.select_one('textarea,label,.note-hint'))
            self.assertIn(data['vocabulary'][0]['term'], discussion.get_text())
            self.assertIn(data['grammar']['example_quote'], discussion.get_text())
            speaking_activities.add(tuple(item.get_text() for item in discussion.select('[data-discussion-activity]')))
            before = str(node)
            for element in list(BeautifulSoup('<label for="old-notes">Your ideas (optional)</label><textarea id="old-notes"></textarea><p class="note-hint">Old notes message</p>', 'html.parser').contents):
                discussion.append(element)
            editorial.enhance_lesson(node, data)
            self.assertEqual(before, str(node))
        self.assertEqual(3, len(speaking_activities))
        data = dict(STORIES[0]["levels"]["beginner"])
        data["prediction"] = '<img src=x onerror="alert(1)">'
        lesson = BeautifulSoup(update_site.render_lesson_html(data, update_site.LEVELS[0], datetime(2026, 9, 5, tzinfo=timezone.utc)), "html.parser").details
        before = str(lesson)
        self.assertIsNone(lesson.select_one(".prediction"))
        legacy = BeautifulSoup('<aside class="prediction"><h3>Before you read</h3><p>Read the title above.</p></aside>', "html.parser").aside
        lesson.select_one('[data-stage="read"]').insert(0, legacy)
        editorial.enhance_lesson(lesson, data)
        self.assertEqual(before, str(lesson))
        self.assertIsNone(lesson.select_one(".prediction"))
        self.assertEqual(3, len(lesson.select(".learning-panel")))
        self.assertEqual(5, len(lesson.select(".quiz-question")))

    def test_every_published_page_has_shared_design_and_valid_local_links(self):
        paths = [*ROOT.glob("*.html"), *ROOT.glob("grammar-concepts/*.html"), *ROOT.glob("stories/*/*.html")]
        parsed = {path.resolve(): BeautifulSoup(path.read_text(), "html.parser") for path in paths}
        failures = []
        for path, soup in parsed.items():
            self.assertTrue(any(urlparse(link["href"]).path.endswith("editorial.css")
                                for link in soup.select("link[href]")), str(path))
            self.assertEqual(1, len(soup.select(".site-header")), str(path))
            grammar_links = [a for a in soup.select('.site-links a') if a.get_text(strip=True) == 'Grammar']
            self.assertEqual(2, len(grammar_links), str(path))
            for link in grammar_links:
                self.assertEqual('grammar.html', urlparse(link['href']).path.split('/')[-1], str(path))
            self.assertEqual(1, len(soup.select("#main-content")), str(path))
            ids = [tag["id"] for tag in soup.select("[id]")]
            self.assertEqual(len(ids), len(set(ids)), str(path))
            for tag in soup.select("a[href], img[src], script[src], link[href]"):
                ref = tag.get("href", tag.get("src", ""))
                url = urlparse(ref)
                if not ref or url.scheme or url.netloc:
                    continue
                target = ((ROOT / unquote(url.path).lstrip("/")) if url.path.startswith("/") else (path.parent / unquote(url.path))).resolve() if url.path else path
                if not target.exists():
                    failures.append(f"{path.relative_to(ROOT)}: {ref}")
                elif url.fragment and target in parsed and not parsed[target].find(id=unquote(url.fragment)):
                    failures.append(f"{path.relative_to(ROOT)}: missing anchor {ref}")
        self.assertEqual([], failures)

    def test_shared_footer_on_every_public_page(self):
        from seo import published_pages
        for path in [*published_pages(), ROOT / 'syndicate/index.html']:
            relative = path.relative_to(ROOT)
            prefix = '/' if path.name == '404.html' else '../' * len(relative.parent.parts)
            with self.subTest(page=str(relative)):
                html = path.read_text()
                self.assertEqual(html.count('<footer'), 1)
                start = html.index('<footer')
                actual = BeautifulSoup(html[start:html.index('</footer>', start) + 9], 'html.parser')
                expected = BeautifulSoup(editorial.footer(prefix), 'html.parser')
                self.assertEqual(actual.footer, expected.footer)
                self.assertIn(f'href="{prefix}site.css?', html)

    def test_homepage_latest_story_matches_archive_and_points_to_all_levels(self):
        archive = sorted((ROOT / "archive/lessons").glob("*.json"))[-1]
        data = json.loads(archive.read_text())
        home = BeautifulSoup((ROOT / "index.html").read_text(), "html.parser")
        self.assertIn(data["levels"]["beginner"]["lesson"]["title"], home.get_text())
        self.assertEqual(f'news/{data["release_date"]}', home.select_one('.feature-story')['data-completion-story'])
        for level in ["beginner", "intermediate", "advanced"]:
            href = f'{level}.html#lesson-{data["release_date"]}'
            self.assertIsNotNone(home.find("a", href=href))

    def test_homepage_completion_targets_follow_new_editions_and_the_evergreen_fallback(self):
        latest = json.loads(sorted((ROOT / "archive/lessons").glob("*.json"))[-1].read_text())
        latest['release_date'] = '2030-03-12'
        with TemporaryDirectory() as directory, patch.object(editorial, 'ROOT', Path(directory)):
            for edition, expected in [(latest, 'news/2030-03-12'), (None, 'stories/city-trees')]:
                with self.subTest(edition=expected), patch('daily_images.latest_lesson', return_value=(None, edition)), patch('daily_images.image_for_lesson', return_value=None):
                    editorial.build_homepage()
                    home = BeautifulSoup((Path(directory) / 'index.html').read_text(), 'html.parser')
                    self.assertEqual(expected, home.select_one('.feature-story')['data-completion-story'])
                    promo = home.select_one('.home-syndication')
                    self.assertEqual('syndicate/index.html', promo.a['href'])
                    self.assertEqual('footer', promo.find_next_sibling().name)
                    footer = home.select_one('.home-footer')
                    self.assertEqual(['Learn', 'Site info'], [h.text for h in footer.select('nav h2')])
                    self.assertCountEqual([a['href'] for a in footer.select('a')], [
                        'https://englishroad.com', 'sitemap.html', 'study-routes.html', 'archive.html',
                        'ai-practice.html', 'about.html', 'syndicate/index.html', 'photo-credits.html', 'privacy.html',
                    ])
                    for card in home.select('.explore-story'):
                        self.assertEqual(card['href'].rsplit('/', 1)[0], card['data-completion-story'])
                        self.assertIsNotNone(card.select_one('h3 .lesson-title-text'))

    def test_external_sources_require_https(self):
        self.assertEqual("", editorial.safe_url("javascript:alert(1)"))
        self.assertEqual("", editorial.safe_url("//example.com"))
        self.assertEqual("https://example.com/story", editorial.safe_url("https://example.com/story"))


if __name__ == "__main__":
    unittest.main()
