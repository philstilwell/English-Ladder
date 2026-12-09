"""Exercise the actual PDF writer with a fully offline illustrated edition."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bs4 import BeautifulSoup
from PIL import Image
from pypdf import PdfReader

import daily_images
import lesson_plan_pdfs as plans

ROOT = Path(__file__).resolve().parents[1]
DAY = '2026-12-09'


class PacketTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        (self.root / 'assets').mkdir()
        (self.root / 'assets/fonts').symlink_to(ROOT / 'assets/fonts')
        (self.root / 'English-Ladder.png').symlink_to(ROOT / 'English-Ladder.png')
        lesson = {
            'title': 'A new train route', 'overview': 'Learn about rail travel.',
            'news_brief_sentences': ['A passenger train reached the town.', 'The station opened on Friday.'],
            'vocabulary': [{'term': 'route', 'definition': 'A way between places.'},
                           {'term': 'station', 'definition': 'A place where trains stop.'}],
            'grammar': {'concept': 'Simple past', 'explanation': 'Use the past to say what happened.',
                        'example_quote': 'The station opened on Friday.'},
            'quiz': [{'question': 'When did the station open?', 'options': ['Monday', 'Friday', 'Sunday'],
                     'correct_option_index': 1, 'option_feedback': ['Try again.', 'The report gives Friday.', 'Try again.']}],
            'discussion': ['Would you use the train? Why?'],
        }
        self.edition = {'release_date': DAY, 'source': {'name': 'Rail News', 'title': 'Station opens',
                        'evidence_text': 'PRIVATE SOURCE NOTES'},
                        'levels': {k: {'lesson': dict(lesson)} for k in plans.BANDS}}
        folder = self.root / 'archive/lessons'
        folder.mkdir(parents=True)
        self.archive = folder / f'{DAY}.json'
        self.archive.write_text(json.dumps(self.edition))
        source_image = self.root / 'art.png'
        Image.new('RGB', (600, 600), 'teal').save(source_image)
        daily_images.import_daily_image(self.archive, source_image, self.root, model='test', surface='fixture')

    def test_print_ranges_offline_images_retry_corrections_and_permanent_archive(self):
        plans.refresh_plans(self.root, DAY)
        plans.verify_edition(self.root, DAY, self.edition)
        for level in plans.BANDS:
            reader = PdfReader(self.root / plans.packet_path(DAY, level))
            text = [page.extract_text() for page in reader.pages]
            self.assertIn(f'Print pages 3–{len(text)} for students.', text[0])
            self.assertIn('B. Friday', text[1])
            self.assertIn('AI-generated illustration', text[2])
            self.assertIn('The station opened on Friday.', text[2])
            self.assertGreaterEqual(len(reader.pages[2].images), 2)  # logo and daily picture
            self.assertNotIn('PRIVATE SOURCE NOTES', ''.join(text))
            self.assertNotIn('Teaching notes and answer key', ''.join(text[2:]))
        page = self.root / plans.plan_page(DAY)
        picture = daily_images.image_for_lesson(self.edition, self.root)
        artwork = BeautifulSoup(page.read_text(), 'html.parser').select_one('.plan-art img')
        self.assertEqual((page.parent / artwork['src']).resolve(), (self.root / picture['path']).resolve())
        self.assertEqual(artwork['alt'], picture['alt'])
        expected = page.read_bytes()
        packet = self.root / plans.packet_path(DAY, 'advanced')
        expected_pdf = packet.read_bytes()
        packet.write_bytes(b'broken')
        with self.assertRaisesRegex(ValueError, 'incorrect PDF bytes'):
            plans.verify_edition(self.root, DAY, self.edition)
        plans.refresh_plans(self.root, DAY)
        self.assertEqual(expected_pdf, packet.read_bytes())
        self.assertEqual(expected, page.read_bytes())

        self.edition['levels']['advanced']['lesson']['discussion'] = ['What other routes would help?']
        self.archive.write_text(json.dumps(self.edition))
        plans.refresh_plans(self.root, DAY)
        self.assertNotEqual(expected_pdf, packet.read_bytes())
        self.assertTrue(BeautifulSoup(page.read_text(), 'html.parser').article['data-revised'])
        self.archive.unlink()
        (self.root / picture['path']).unlink()
        plans.refresh_plans(self.root, '2027-02-28')
        expired_art = BeautifulSoup(page.read_text(), 'html.parser').select_one('.plan-art img')
        self.assertEqual(expired_art['src'], 'https://archive.englishladder.com/' + picture['path'])
        self.assertTrue(packet.is_file())
        self.assertIn(DAY, (self.root / plans.ARCHIVE).read_text())

    def test_complete_long_reading_survives_page_breaks(self):
        lesson = self.edition['levels']['advanced']['lesson']
        lesson['news_brief_sentences'] = [
            f'Passenger {i} took the train and explained the details of the journey to a visitor waiting at the station.'
            for i in range(36)]
        path = self.root / 'long.pdf'
        picture = daily_images.image_for_lesson(self.edition, self.root)
        first, last = plans.print_packet(path, self.root, self.edition, 'advanced', picture, '')
        self.assertGreater(last - first + 1, 2)
        self.assertEqual(last, len(PdfReader(path).pages))

    def test_missing_illustration_blocks_new_page_and_downloads(self):
        _, picture = daily_images.image_paths(self.edition, self.root)
        picture.unlink()
        with self.assertRaisesRegex(ValueError, 'illustration'):
            plans.refresh_plans(self.root, DAY)
        self.assertFalse((self.root / plans.plan_page(DAY)).exists())
