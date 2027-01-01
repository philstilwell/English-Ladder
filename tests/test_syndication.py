import json
import unittest
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import syndication as syn


class SyndicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.feeds = syn.feeds()
        cls.items = json.loads(cls.feeds['feed.json'])['items']

    def test_all_formats_and_per_level_subscriptions_match(self):
        self.assertEqual(set(self.feeds), {'feed.json', 'feed.xml', 'feeds/grammar.xml',
                                           'feeds/work.xml', *(f'feeds/{level}.xml' for level in syn.LEVELS)})
        self.assertEqual(len(self.items), 14 * len(syn.LEVELS))
        self.assertEqual(len({i['id'] for i in self.items}), len(self.items))
        self.assertEqual([i['_edition'] for i in self.items],
                         sorted((i['_edition'] for i in self.items), reverse=True))
        for level in (*syn.LEVELS, None):
            name = f'feeds/{level}.xml' if level else 'feed.xml'
            rss = ET.fromstring(self.feeds[name])
            self.assertEqual(rss.get('version'), '2.0')
            nodes = rss.findall('channel/item')
            items = [i for i in self.items if not level or level in i['tags']]
            self.assertEqual([n.findtext('guid') for n in nodes], [i['id'] for i in items])
            for node, item in zip(nodes, items):
                self.assertEqual(node.findtext('link'), item['url'])
                self.assertEqual(parsedate_to_datetime(node.findtext('pubDate')),
                                 datetime.fromisoformat(item['date_published']))
                self.assertTrue(item['id'].startswith(syn.ARCHIVE + '/news/'))
                self.assertLessEqual(set(item), {'id', 'url', 'tags', 'title', 'content_text',
                                                  'date_published', '_edition', 'image'})
        for item in self.items[:3]:
            self.assertTrue(item['url'].startswith(syn.ORIGIN + '/news/'))
            self.assertTrue(item['image'].startswith(syn.ORIGIN + '/assets/news/'))

    def test_catalogues_cover_all_published_pages(self):
        for name, pattern in [('grammar', 'grammar-concepts/concept-*.html'), ('work', 'efsp-*.html')]:
            rss = ET.fromstring(self.feeds[f'feeds/{name}.xml'])
            links = [node.text for node in rss.findall('channel/item/link')]
            self.assertCountEqual(links, [f'{syn.ORIGIN}/{p.relative_to(syn.ROOT).as_posix()}'
                                          for p in syn.ROOT.glob(pattern)])
            self.assertGreater(len(links), 0)

    def test_only_featured_and_older_editions_are_used(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / 'archive/lessons'
            archive.mkdir(parents=True)
            day = '2026-12-11'
            (root / 'index.html').write_text(f'<section data-completion-story="news/{day}">')
            (archive / '2030-01-01.json').write_text('incomplete future draft')
            lesson = {'title': 'A & B', 'overview': 'A < B & C'}
            edition = dict(release_date=day, release_iso=day + 'T05:30:00Z',
                           levels={level: dict(lesson=lesson) for level in syn.LEVELS})
            (archive / f'{day}.json').write_text(json.dumps(edition))
            pages = root / 'news' / day
            pages.mkdir(parents=True)
            for level in syn.LEVELS:
                (pages / f'{level}.html').touch()
            items = list(syn.daily_items(root))
            self.assertEqual(len(items), 3)
            self.assertNotIn('image', items[0])
            rss = ET.fromstring(syn.rss('feed.xml', 'News', items))
            self.assertEqual(rss.findtext('channel/item/title'), 'Beginner · A & B')
            self.assertEqual(rss.findtext('channel/item/description'), 'A &lt; B &amp; C')
            (pages / 'advanced.html').unlink()
            with self.assertRaisesRegex(ValueError, 'Incomplete lesson'):
                list(syn.daily_items(root))
