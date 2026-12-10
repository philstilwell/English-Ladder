import json
import unittest
from pathlib import Path
from bs4 import BeautifulSoup
import power_grammar

ROOT = Path(__file__).resolve().parents[1]

class PowerGrammarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = power_grammar.load_exercises()
        cls.page = BeautifulSoup((ROOT / 'power-grammar.html').read_text(), 'html.parser')

    def test_complete_source_collection_is_published_as_text(self):
        section = self.page.select_one('#power-grammar')
        self.assertEqual(20, len(section.select('details.pg-set')))
        self.assertEqual(200, len(section.select('article.pg-exercise')))
        self.assertEqual(554, len(section.select('.pg-alternatives li')))
        self.assertEqual(654, len(section.select('.pg-correction .pg-caret')))
        self.assertIsNone(section.find('img'))
        self.assertFalse(section.select('details[open]'))
        for item in self.items:
            article = section.select_one(f'#power-grammar-{item["number"]}')
            self.assertEqual(item['original'], article.select_one('.pg-original').get_text())
            self.assertEqual(item['alternatives'], [li.get_text() for li in article.select('.pg-alternatives li')])
            self.assertEqual(item['source_caret_count'], len(article.select('.pg-correction .pg-caret')))
            self.assertEqual(64, len(item['source_sha256']))
        ids = [tag['id'] for tag in self.page.select('[id]')]
        self.assertEqual(len(ids), len(set(ids)))

    def test_partial_word_colors_and_source_notes_survive(self):
        self.assertIn('success<span class="pg-added">ful</span>', str(self.page.select_one('#power-grammar-100 .pg-correction')))
        for number in [42, 94, 158, 197]:
            self.assertIsNotNone(self.page.select_one(f'#power-grammar-{number} .pg-note'))
        self.assertEqual(3, len(self.page.select('#power-grammar-157 .pg-alternatives li')))
        self.assertEqual(3, len(self.page.select('#power-grammar-190 .pg-alternatives li')))

    def test_landing_and_destinations_are_separate_and_linked(self):
        landing = BeautifulSoup((ROOT / 'grammar.html').read_text(), 'html.parser')
        topics = BeautifulSoup((ROOT / 'grammar-concepts.html').read_text(), 'html.parser')
        cards = landing.select('.grammar-path')
        self.assertEqual(['power-grammar.html', 'grammar-concepts.html'], [card.a['href'] for card in cards])
        self.assertTrue(all(card.h2 and card.p for card in cards))
        self.assertEqual('power-grammar.html', topics.select_one('#power-grammar a')['href'])
        self.assertEqual('grammar-topics', topics.select_one('[data-library]')['id'])
        curriculum = json.loads((ROOT / 'content/grammar-curriculum.json').read_text())['concepts']
        self.assertEqual(len(curriculum), len(topics.select('[data-library-item]')))
        self.assertFalse(topics.select('.pg-exercise'))
        self.assertFalse(self.page.select('[data-library]'))
        self.assertFalse(landing.select('[data-library], .pg-exercise'))
        for page in [landing, topics, self.page]:
            self.assertEqual(1, len(page.select('h1')))
            links = page.select('.site-links a[aria-current="page"]')
            self.assertEqual(['grammar.html'] * 2, [a['href'] for a in links])
        for page in [topics, self.page]:
            self.assertIsNotNone(page.select_one('.seo-breadcrumbs a[href="grammar.html"]'))

    def test_text_cannot_inject_markup(self):
        value = power_grammar.marked_text('<script>[<b>]&^')
        self.assertNotIn('<script>', value)
        self.assertNotIn('<b>', value)
        self.assertIn('&lt;b&gt;', value)
        self.assertIn('&amp;', value)

if __name__ == '__main__':
    unittest.main()
