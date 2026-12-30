"""Approved lesson corrections must stay aligned across source, pages, and prompts."""
import json
import re
from pathlib import Path
import unittest

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]


class EditorialCorrectionTests(unittest.TestCase):
    @staticmethod
    def edition(date):
        path = ROOT / 'archive' / 'lessons' / f'{date}.json'
        if not path.is_file():
            raise unittest.SkipTest(f'{date} is no longer in the retained daily archive')
        return json.loads(path.read_text())

    @staticmethod
    def lesson_nodes(date, level):
        permanent = ROOT / 'news' / date / f'{level}.html'
        soup = BeautifulSoup(permanent.read_text(), 'html.parser')
        node = soup.find(class_='daily-lesson', attrs={'data-lesson-key': date})
        if node is None:
            raise AssertionError(f'{permanent}: missing {date} lesson')
        yield permanent, node

        # Level feeds intentionally retain only the latest 14 editions. Check
        # this copy while it is present without making an older retained lesson
        # fail merely because it has rotated out of the feed.
        feed = ROOT / f'{level}.html'
        soup = BeautifulSoup(feed.read_text(), 'html.parser')
        node = soup.find(class_='daily-lesson', attrs={'data-lesson-key': date})
        if node is not None:
            yield feed, node

    def assert_rendered_quiz_item(self, date, level, index, item):
        for path, node in self.lesson_nodes(date, level):
            question = node.select('.quiz-question')[index]
            self.assertEqual(
                f'{index + 1}. {item["question"]}',
                question.find('p', recursive=False).get_text(' ', strip=True),
                str(path),
            )
            buttons = question.select('button')
            options = [re.sub(r'^[abc]\)\s*', '', button.get_text(' ', strip=True))
                       for button in buttons]
            self.assertEqual(sorted(item['options']), sorted(options), str(path))
            expected_answer = item['options'][item['correct_option_index']]
            rendered_answer = [re.sub(r'^[abc]\)\s*', '', button.get_text(' ', strip=True))
                               for button in buttons
                               if button.get('data-bg') == '#e6ffe6']
            self.assertEqual([expected_answer], rendered_answer, str(path))
            expected_feedback = {
                option: ('Correct: ' if option_index == item['correct_option_index']
                         else 'Incorrect: ') + item['option_feedback'][option_index]
                for option_index, option in enumerate(item['options'])
            }
            rendered_feedback = {
                re.sub(r'^[abc]\)\s*', '', button.get_text(' ', strip=True)):
                    button.get('data-feedback')
                for button in buttons
            }
            self.assertEqual(expected_feedback, rendered_feedback, str(path))

    def assert_prompts_contain(self, date, level, required, forbidden):
        for path, node in self.lesson_nodes(date, level):
            prompts = node.select('.ai-prompt-text')
            self.assertEqual(3, len(prompts), str(path))
            for prompt in prompts:
                text = prompt.get_text(' ', strip=True)
                for phrase in required:
                    self.assertIn(phrase, text, f'{path}: {prompt.get("id")}')
                for phrase in forbidden:
                    self.assertNotIn(phrase, text, f'{path}: {prompt.get("id")}')

    def test_december_30_gucci_brand_revenue(self):
        from pypdf import PdfReader
        from lesson_plan_pdfs import packet_path, verify_edition
        from vocabulary_translations import LANGUAGES, lesson_definitions
        from news_quality import validate_evidence
        from daily_images import image_for_lesson

        day = '2026-12-30'
        edition = self.edition(day)
        source = edition['source']
        reports = [source['primary_report'], *source['additional_primary_reports']]
        for level, indices in [('beginner', [4]), ('advanced', [1, 11])]:
            lesson = edition['levels'][level]['lesson']
            phrase = ("Gucci's sales fell from 10.5 billion euros in 2022 to 6 billion euros in 2025."
                      if level == 'beginner' else
                      "Gucci's revenue fell from €10.5 billion in 2022 to €6 billion in 2025.")
            self.assertIn(phrase, lesson['news_brief_sentences'])
            self.assertEqual([], validate_evidence(lesson, source))
            self.assert_prompts_contain(day, level, [phrase],
                                        ["Kering's sales fell from 10.5 billion euros", "Kering's revenue fell from €10.5 billion"])
            for i in indices:
                self.assert_rendered_quiz_item(day, level, i, lesson['quiz'][i])
            for path, node in self.lesson_nodes(day, level):
                links = [a['href'] for a in node.select('.lesson-source a')]
                self.assertTrue(all(report['link'] in links for report in reports), str(path))
            definitions = lesson_definitions(lesson, level)
            self.assertEqual(len(lesson['vocabulary']), len(definitions))
            self.assertTrue(all(set(d) == set(LANGUAGES) for d in definitions))
            pages = [' '.join(page.extract_text().split()) for page in PdfReader(ROOT / packet_path(day, level)).pages]
            self.assertIn(phrase, ' '.join(pages[2:]))
        self.assertEqual("They fell.", edition['levels']['beginner']['lesson']['quiz'][4]['options'][1])
        self.assertIn("Gucci's revenue", edition['levels']['advanced']['lesson']['quiz'][11]['question'])
        self.assertIsNotNone(image_for_lesson(edition))
        verify_edition(ROOT, day, edition)

    def test_december_26_release_dates_and_fan_attribution(self):
        from pypdf import PdfReader
        from lesson_plan_pdfs import packet_path
        from vocabulary_translations import LANGUAGES, lesson_definitions

        day = '2026-12-26'
        edition = self.edition(day)
        schedule = edition['source']['primary_report']['link']
        for level, changed in [('beginner', []), ('intermediate', [0, 1]), ('advanced', [1, 4])]:
            with self.subTest(level=level):
                lesson = edition['levels'][level]['lesson']
                reading = ' '.join(lesson['news_brief_sentences'])
                quiz = lesson['quiz']
                required = ['early January', 'Sunday 3 January in New York', 'Monday 4 January',
                            'the UK', 'Jennifer Peiro', 'Harry Potter fan']
                if level != 'beginner':
                    required += ['8 pm on Sunday', '1 am on Monday']
                    self.assertIn('Jennifer Peiro', quiz[1]['question'])
                self.assertEqual(reading.index('Peiro'), reading.index('Jennifer Peiro') + len('Jennifer '))
                self.assert_prompts_contain(day, level, required, ['weekly from 4 January', 'each week from 4 January'])
                definitions = lesson_definitions(lesson, level)
                self.assertEqual(len(lesson['vocabulary']), len(definitions))
                self.assertTrue(all(set(d) == set(LANGUAGES) for d in definitions))
                for path, node in self.lesson_nodes(day, level):
                    self.assertIn(schedule, [a['href'] for a in node.select('.lesson-source a')], str(path))
                for i in changed:
                    self.assert_rendered_quiz_item(day, level, i, quiz[i])

                packet = PdfReader(ROOT / packet_path(day, level))
                pages = [' '.join(page.extract_text().split()) for page in packet.pages]
                student = ' '.join(pages[2:])
                for phrase in required:
                    self.assertIn(phrase, reading)
                    self.assertIn(phrase, student)
                self.assertIn('BBC · 2026-12-25', student)
                for i, item in enumerate(quiz[:3], 1):
                    self.assertIn(item['question'], student)
                    answer = item['correct_option_index']
                    self.assertIn(f'{i}. {chr(65 + answer)}. {item["options"][answer]}', pages[1])
                    self.assertIn(item['option_feedback'][answer], pages[1])

    def test_december_21_model_training_and_safety_testing(self):
        from pypdf import PdfReader
        from lesson_plan_pdfs import packet_path
        from vocabulary_translations import LANGUAGES, lesson_definitions

        day = '2026-12-21'
        edition = self.edition(day)
        report = edition['source']['primary_report']['link']
        forbidden = ('attempted to train', 'attempted training', 'tried to train',
                     'attempt to train', 'safety training')
        for level, changed in [('beginner', [0, 1, 2, 5]), ('intermediate', [0, 2]),
                               ('advanced', [2, 5])]:
            with self.subTest(level=level):
                lesson = edition['levels'][level]['lesson']
                reading = ' '.join(lesson['news_brief_sentences'])
                quiz = lesson['quiz']
                required = ['trained a small language model',
                            'necessary safety testing' if level == 'advanced' else 'necessary safety tests']
                self.assert_prompts_contain(day, level, required, forbidden)
                definitions = lesson_definitions(lesson, level)
                self.assertEqual(len(lesson['vocabulary']), len(definitions))
                self.assertTrue(all(set(d) == set(LANGUAGES) for d in definitions))
                for path, node in self.lesson_nodes(day, level):
                    self.assertIn(report, [a['href'] for a in node.select('.lesson-source a')], str(path))
                for i in changed:
                    self.assert_rendered_quiz_item(day, level, i, quiz[i])

                packet = PdfReader(ROOT / packet_path(day, level))
                pages = [' '.join(page.extract_text().split()) for page in packet.pages]
                student = ' '.join(pages[2:])
                for phrase in required:
                    self.assertIn(phrase, reading)
                    self.assertIn(phrase, student)
                for phrase in forbidden:
                    self.assertNotIn(phrase, (reading + str(quiz) + ' '.join(pages)).lower())
                for i, item in enumerate(quiz[:3], 1):
                    self.assertIn(item['question'], student)
                    answer = item['correct_option_index']
                    key = f'{i}. {chr(65 + answer)}. {item["options"][answer]}'
                    self.assertIn(key, pages[1])
                    self.assertIn(item['option_feedback'][answer], pages[1])
                if level == 'advanced':
                    answers = [q['options'][q['correct_option_index']] for q in quiz]
                    self.assertIn('trained a small language model on their poetry', answers[2])
                    self.assertIn('created a virtual setting', answers[2])
                    self.assertIn('investigation and necessary safety testing', answers[5])

    def test_november_19_readings_and_prompts_omit_unsupported_first_claim(self):
        from vocabulary_translations import LANGUAGES, lesson_definitions

        edition = self.edition('2026-11-19')
        replacements = {
            'intermediate': 'Anthropic plans to go public, which means people will be able to buy its shares on the stock market.',
            'advanced': 'The debut will test confidence in an industry whose enormous investments face questions about profitability.',
        }
        forbidden = ['the first US company focused entirely on AI',
                     'the first US company focused exclusively on AI']
        for level, corrected in replacements.items():
            with self.subTest(level=level):
                lesson = edition['levels'][level]['lesson']
                self.assertEqual(corrected, lesson['news_brief_sentences'][2])
                self.assertIn(lesson['sentence_evidence'][2], edition['source']['evidence_text'])
                self.assertNotIn('first US', lesson['sentence_evidence'][2])
                prompt_parts = (['Anthropic plans to go public',
                                 'which means people will be able to buy its shares on the stock market.']
                                if level == 'intermediate' else [corrected])
                self.assert_prompts_contain('2026-11-19', level, prompt_parts, forbidden)
                for path, node in self.lesson_nodes('2026-11-19', level):
                    text = re.sub(r'\s+([.,;:!?])', r'\1', node.get_text(' ', strip=True))
                    self.assertIn(corrected, text, str(path))
                    for phrase in forbidden:
                        self.assertNotIn(phrase, text, str(path))
                # The factual copyedit must not remove reviewed language support.
                definitions = lesson_definitions(lesson, level)
                self.assertEqual(len(lesson['vocabulary']), len(definitions))
                self.assertTrue(all(set(item) == set(LANGUAGES) for item in definitions))
                for index, item in enumerate(lesson['quiz']):
                    self.assert_rendered_quiz_item('2026-11-19', level, index, item)

    def test_november_23_beginner_headline_is_consistent_across_published_copies(self):
        from daily_images import image_for_lesson

        edition = self.edition('2026-11-23')
        title = 'Countries Fail to Agree on Major Climate Plan'
        self.assertEqual(title, edition['levels']['beginner']['lesson']['title'])
        path = ROOT / 'news' / '2026-11-23' / 'beginner.html'
        soup = BeautifulSoup(path.read_text(), 'html.parser')
        heading = soup.h1.select_one('.lesson-title-text') or soup.h1
        self.assertEqual(title, heading.get_text(' ', strip=True))
        self.assertIn(title, soup.title.get_text())
        archive = BeautifulSoup((ROOT / 'archive.html').read_text(), 'html.parser')
        card = archive.select_one('[data-news-date="2026-11-23"]')
        self.assertEqual(title, card.h2.get_text(' ', strip=True))
        self.assert_prompts_contain('2026-11-23', 'beginner', [title],
                                    ['Countries fail to agree on major climate plan'])
        image = image_for_lesson(edition)
        self.assertIsNotNone(image, 'A capitalization edit must preserve the illustration')
        for level in ('beginner', 'intermediate', 'advanced'):
            page = ROOT / 'news' / '2026-11-23' / f'{level}.html'
            figure = BeautifulSoup(page.read_text(), 'html.parser').select_one('.lesson-cover img')
            self.assertIsNotNone(figure, str(page))
            self.assertEqual('/' + image['path'], figure['src'], str(page))

    def test_october_10_return_question_uses_hammonds_stated_reason(self):
        edition = self.edition('2026-10-10')
        lesson = edition['levels']['intermediate']['lesson']
        item = lesson['quiz'][4]
        self.assertEqual(0, item['correct_option_index'])
        self.assertEqual(
            'She feared that if she delayed her return, she might never come back.',
            item['options'][item['correct_option_index']],
        )
        self.assertIn("if I don't come back today, I probably wouldn't come back",
                      edition['source']['evidence_text'])
        self.assert_rendered_quiz_item('2026-10-10', 'intermediate', 4, item)
        self.assert_prompts_contain(
            '2026-10-10', 'intermediate',
            ["fearing that if she didn't come back immediately, she might never do so"],
            ['She feared the show itself was causing her panic'],
        )

    def test_october_11_attributes_each_affected_intermediate_copy_to_roberts(self):
        edition = self.edition('2026-10-11')
        lesson = edition['levels']['intermediate']['lesson']
        self.assertIn('Liz Saville Roberts', edition['source']['evidence_text'])
        self.assertEqual(
            'Plaid Cymru MP Liz Saville Roberts highlighted the need for proper regulations '
            'and community benefits from large-scale developments.',
            lesson['news_brief_sentences'][9],
        )
        self.assertEqual(
            'She also noted Wales has a history of extractive industries that often left '
            'little benefit for communities.',
            lesson['news_brief_sentences'][10],
        )
        self.assertTrue(lesson['grammar']['example_quote'].startswith('She also noted'))
        for index in (4, 5, 7):
            self.assert_rendered_quiz_item('2026-10-11', 'intermediate', index,
                                           lesson['quiz'][index])
        for path, node in self.lesson_nodes('2026-10-11', 'intermediate'):
            text = node.get_text(' ', strip=True)
            self.assertIn('Liz Saville Roberts', text, str(path))
            self.assertNotIn('What concern does Ernest Dyson', text, str(path))
            self.assertNotIn('Why does Ernest Dyson', text, str(path))
            self.assertNotIn('He also noted Wales has a history of extractive industries',
                             text, str(path))
        self.assert_prompts_contain(
            '2026-10-11', 'intermediate',
            ['Liz Saville Roberts highlighted the need for proper regulations',
             'She also noted Wales has a history of extractive industries'],
            ['Local opponent Ernest Dyson highlighted the need for appropriate regulations',
             'He also noted Wales has a history of extractive industries'],
        )

        advanced = edition['levels']['advanced']['lesson']
        self.assertTrue(any(sentence.startswith('Liz Saville Roberts,')
                            for sentence in advanced['news_brief_sentences']))
        self.assertIn("Roberts highlighted Wales's", advanced['grammar']['example_quote'])

    def test_october_12_names_ukraines_operations_in_every_advanced_copy(self):
        edition = self.edition('2026-10-12')
        lesson = edition['levels']['advanced']['lesson']
        corrected = ("Moscow asserts these installations are legitimate targets supporting "
                     "Ukraine's military operations, while Kyiv views its attacks as essential "
                     "to curtailing Russia's war finance capabilities.")
        self.assertEqual(corrected, lesson['news_brief_sentences'][10])
        self.assertIn("supported Ukraine's military operation",
                      edition['source']['evidence_text'])
        item = lesson['quiz'][9]
        self.assertEqual(1, item['correct_option_index'])
        self.assertIn("support Ukraine's military operations",
                      item['options'][item['correct_option_index']])
        self.assert_rendered_quiz_item('2026-10-12', 'advanced', 9, item)
        self.assert_prompts_contain(
            '2026-10-12', 'advanced',
            ["supporting Ukraine's military operations"],
            ['supporting its military operations'],
        )
        current = json.loads((ROOT / 'lesson-data.json').read_text())
        if current['advanced'].get('url') == 'news/2026-10-12/advanced.html':
            self.assertIn("supporting Ukraine's military operations",
                          current['advanced']['brief'])
            self.assertNotIn('supporting its military operations',
                             current['advanced']['brief'])

    def test_october_13_advanced_quiz_labels_clause_and_post_mortem_purpose(self):
        edition = self.edition('2026-10-13')
        lesson = edition['levels']['advanced']['lesson']

        clause_item = lesson['quiz'][5]
        self.assertEqual(0, clause_item['correct_option_index'])
        self.assertEqual(
            'Incorrect. This is a non-defining relative clause adding information about '
            'friendship. It does not explain when Cranston felt despair.',
            clause_item['option_feedback'][2],
        )
        self.assert_rendered_quiz_item('2026-10-13', 'advanced', 5, clause_item)

        post_mortem_item = lesson['quiz'][9]
        self.assertEqual(
            'What is the purpose of the post-mortem examination mentioned in the reading?',
            post_mortem_item['question'],
        )
        self.assertEqual(0, post_mortem_item['correct_option_index'])
        self.assertEqual(
            "To medically determine the exact circumstances surrounding Mitte's death.",
            post_mortem_item['options'][post_mortem_item['correct_option_index']],
        )
        self.assertIn('adding that a post-mortem examination would be performed',
                      edition['source']['evidence_text'])
        self.assert_rendered_quiz_item('2026-10-13', 'advanced', 9, post_mortem_item)

        for path, node in self.lesson_nodes('2026-10-13', 'advanced'):
            rendered = str(node)
            self.assertNotIn('functions as an adjective phrase modifying', rendered, str(path))
            self.assertNotIn('Why did the local justice of the peace order', rendered, str(path))
            prompts = node.select('.ai-prompt-text')
            self.assertEqual(3, len(prompts), str(path))
            for prompt in prompts:
                prompt_text = prompt.get_text(' ', strip=True)
                self.assertNotIn('functions as an adjective phrase modifying', prompt_text,
                                 f'{path}: {prompt.get("id")}')
                self.assertNotIn('Why did the local justice of the peace order', prompt_text,
                                 f'{path}: {prompt.get("id")}')

    def test_october_14_advanced_q5_keeps_92_percent_statistic_broad(self):
        edition = self.edition('2026-10-14')
        lesson = edition['levels']['advanced']['lesson']
        item = lesson['quiz'][4]

        self.assertEqual("What did the survey's 92% figure describe?", item['question'])
        self.assertEqual(0, item['correct_option_index'])
        self.assertEqual(
            'Employers who had encountered or suspected AI misconduct in the job selection '
            'process.',
            item['options'][item['correct_option_index']],
        )
        self.assertEqual(
            'Correct. The 92% figure covers employers who had encountered or suspected AI '
            'misconduct across the job selection process; real-time interview assistance and '
            'completing online assessments were common examples.',
            item['option_feedback'][item['correct_option_index']],
        )
        evidence = edition['source']['evidence_text']
        self.assertIn('92% of employers had encountered or suspected AI "misconduct"', evidence)
        self.assertIn('during online video interviews or to complete online assessments', evidence)
        self.assert_rendered_quiz_item('2026-10-14', 'advanced', 4, item)
        self.assert_prompts_contain(
            '2026-10-14', 'advanced',
            ['Nevertheless, 92% of these employers suspected unethical practices'],
            ['What "unethical practice" did 92% of surveyed employers suspect?',
             '92% of employers suspected individuals of using real-time generative assistants'],
        )


if __name__ == '__main__':
    unittest.main()
