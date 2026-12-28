"""Exercise the actual PDF writer with a fully offline illustrated edition."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pdfplumber
from bs4 import BeautifulSoup
from PIL import Image
from pypdf import PdfReader

import daily_images
import lesson_plan_pdfs as plans
import seo
import story_archive

ROOT = Path(__file__).resolve().parents[1]
DAY = '2026-12-09'


class PublishedPacketTests(unittest.TestCase):
    def setUp(self):
        archive = sorted((ROOT / 'archive/lessons').glob('*.json'))[-1]
        self.edition = json.loads(archive.read_text())
        self.day = self.edition['release_date']
        self.page = ROOT / plans.plan_page(self.day)
        self.cover = BeautifulSoup(self.page.read_text(), 'html.parser')

    def test_featured_story_and_plan_cards_use_the_current_edition(self):
        picture = daily_images.image_for_lesson(self.edition, ROOT)
        home = BeautifulSoup((ROOT / 'index.html').read_text(), 'html.parser')
        feature = home.select_one('.feature-story')
        self.assertEqual(feature.select_one('.feature-plans a')['href'], plans.plan_page(self.day).as_posix())
        self.assertEqual(feature.select_one('.feature-media figure img')['src'], picture['path'])
        self.assertIsNotNone(feature.select_one('.feature-media .feature-route a'))
        art = self.cover.select_one('.plan-cover figure img')
        self.assertEqual((self.page.parent / art['src']).resolve(), (ROOT / picture['path']).resolve())
        self.assertEqual(art['alt'], picture['alt'])
        self.assertEqual(len(self.cover.select('.packet-card')), len(plans.BANDS))
        for level, band in plans.BANDS.items():
            with self.subTest(level=level):
                card = self.cover.select_one(f'.packet-card.packet-{level}')
                self.assertEqual(card.select_one('.packet-band').get_text(strip=True), band)
                packet = ROOT / plans.packet_path(self.day, level)
                download = card.select_one('a[download]')
                self.assertEqual((self.page.parent / download['href']).resolve(), packet.resolve())
                self.assertEqual(download['data-sha256'], plans.digest(packet))

    def test_printed_logo_placement_and_student_ranges(self):
        with Image.open(ROOT / 'English-Ladder.png') as original:
            logo_size = original.crop(original.getchannel('A').getbbox()).size
        for level in plans.BANDS:
            with pdfplumber.open(ROOT / plans.packet_path(self.day, level)) as pdf:
                headers = []
                for sheet in pdf.pages:
                    with self.subTest(level=level, page=sheet.page_number):
                        logos = [im for im in sheet.images if im['srcsize'] == logo_size]
                        self.assertEqual(len(logos), 1, 'Expected one full-resolution ladder')
                        logo = logos[0]
                        self.assertGreater(logo['x0'], sheet.width * .75)
                        self.assertLess(logo['top'], 40)
                        self.assertGreaterEqual(logo['height'], 60)
                        header = [c for c in sheet.chars
                                  if c['top'] < logo['bottom'] and c['bottom'] > logo['top']]
                        self.assertLess(max(c['x1'] for c in header), logo['x0'])
                    headers.append(sheet.crop((0, 0, sheet.width, 66)).extract_text())
                student_pages = [i for i, h in enumerate(headers, 1) if 'STUDENT HANDOUT' in h]
                self.assertTrue(student_pages, level)
                self.assertEqual(student_pages, list(range(student_pages[0], len(headers) + 1)))
                print_range = f'{student_pages[0]}–{len(headers)}'
                self.assertIn(f'Print pages {print_range} for students.', headers[0])
                card_range = self.cover.select_one(f'.packet-{level} .packet-print strong')
                self.assertEqual(card_range.get_text(strip=True), f'pp. {print_range}')

    def test_teacher_pages_and_packets_are_discoverable(self):
        plan = self.page.relative_to(ROOT).as_posix()
        archive = plans.ARCHIVE.as_posix()
        home = BeautifulSoup((ROOT / 'index.html').read_text(), 'html.parser')
        self.assertEqual(home.select_one(f'.home-intro a[href="{archive}"]').get_text(strip=True), 'printable ESL lesson plans')
        self.assertEqual(self.cover.select_one('link[rel="canonical"]')['href'], seo.canonical(plan))
        self.assertIn('ESL Lesson Plan', self.cover.title.get_text())
        graph = json.loads(self.cover.select_one('[data-seo-schema]').string)['@graph']
        material = next(item for item in graph if item['@type'] == 'LearningResource')
        self.assertEqual(material['audience']['educationalRole'], 'teacher')
        self.assertEqual(material['educationalLevel'], list(plans.BANDS.values()))
        self.assertEqual(material['teaches'], [card.get_text(strip=True) for card in self.cover.select('.packet-goal')])
        packets = {seo.canonical(plans.packet_path(self.day, level).as_posix()) for level in plans.BANDS}
        self.assertEqual({entry['contentUrl'] for entry in material['encoding']}, packets)
        for group, expected in [('pages', {seo.canonical(archive)}), ('reading', {seo.canonical(plan)}), ('pdfs', packets)]:
            entries = ET.parse(ROOT / f'sitemaps/{group}.xml').findall(f'.//{{{seo.SITEMAP_NS}}}loc')
            self.assertTrue(expected <= {node.text for node in entries}, f'{group} sitemap')

    def test_public_archive_preserves_plan_canonical_and_owns_reading_canonical(self):
        files, _ = story_archive.public_files(ROOT, self.day)
        plan = self.page.relative_to(ROOT).as_posix()
        archived_plan = BeautifulSoup(files[plan], 'html.parser')
        self.assertEqual(archived_plan.select_one('link[rel="canonical"]')['href'], seo.canonical(plan))
        path = f'news/{self.day}/beginner.html'
        archived_reading = BeautifulSoup(files[path], 'html.parser')
        url = f'{story_archive.ARCHIVE}/{path}'
        self.assertEqual(archived_reading.select_one('link[rel="canonical"]')['href'], url)
        self.assertEqual(archived_reading.select_one('meta[property="og:url"]')['content'], url)
        graph = json.loads(archived_reading.select_one('[data-seo-schema]').string)['@graph']
        reading = next(item for item in graph if item['@type'] == 'LearningResource')
        self.assertEqual(reading['url'], url)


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
            self.assertIn('1: A passenger train reached the town.', text[2])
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
        expired = BeautifulSoup(page.read_text(), 'html.parser')
        with patch.object(seo, 'ROOT', self.root):
            seo.enhance_page(expired, page, '../../')
        self.assertEqual(expired.select_one('meta[property="og:image"]')['content'], expired_art['src'])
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
        reader = PdfReader(path)
        self.assertGreater(last - first + 1, 2)
        self.assertEqual(last, len(reader.pages))
        student_text = '\n'.join(page.extract_text() for page in reader.pages[first - 1:])
        for number, passenger in enumerate(range(0, 36, 3), 1):
            self.assertIn(f'{number}: Passenger {passenger} took the train', student_text)

    def test_missing_illustration_blocks_new_page_and_downloads(self):
        _, picture = daily_images.image_paths(self.edition, self.root)
        picture.unlink()
        with self.assertRaisesRegex(ValueError, 'illustration'):
            plans.refresh_plans(self.root, DAY)
        self.assertFalse((self.root / plans.plan_page(DAY)).exists())
