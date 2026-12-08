import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from datetime import datetime, timezone

import global_news as g
import update_site as u


def assessment(i=0, **changes):
    return dict(id=i, eligible=True, reason='Substantive research with broad interest',
                region='Africa', countries=['Kenya'], topic='science', event_key='new-discovery',
                global_relevance=3, evidence_quality=3, celebrity_led=False,
                international_celebrity=False, international_event=False, **changes)


def article(name='CNA'):
    return dict(title='Discovery', source_name=name, link='https://www.channelnewsasia.com/a')


class GlobalNewsTests(unittest.TestCase):
    def test_domestic_celebrity_event_fails_even_with_global_name_and_high_scores(self):
        a = assessment()
        a.update(celebrity_led=True, international_celebrity=True, international_event=False)
        with self.assertRaisesRegex(ValueError, 'No story passed'):
            g.select([article()], [a], [])
        a.update(international_event=True, international_celebrity=False)
        with self.assertRaises(ValueError):
            g.select([article()], [a], [])

    def test_quality_precedes_diversity(self):
        a, b = assessment(), assessment(1)
        a.update(countries=['United Kingdom'], region='Europe')
        b['evidence_quality'] = 2
        source, _ = g.select([article('BBC'), article('CNA')], [a, b],
                             [dict(publisher='BBC', countries=['United Kingdom'], region='Europe')] * 13)
        self.assertEqual(source['source_name'], 'BBC')

    def test_balance_prefers_underrepresented_country_region_and_publisher(self):
        a, b = assessment(), assessment(1)
        a.update(countries=['United Kingdom'], region='Europe')
        source, report = g.select([article('BBC'), article('CNA')], [a, b],
                                  [dict(publisher='BBC', countries=['United Kingdom'], region='Europe')] * 13)
        self.assertEqual(source['source_name'], 'CNA')
        self.assertTrue(report['exceptions'])

    def test_repeat_event_and_incomplete_assessments_are_rejected(self):
        with self.assertRaises(ValueError):
            g.select([article()], [], [])
        with self.assertRaises(ValueError):
            g.select([article()], [assessment()], [{'event_key': 'new-discovery'}])

    def test_history_never_infers_location_from_outlet(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '2026-12-01.json').write_text(json.dumps({'source': {'link': 'https://www.bbc.com/a'}}))
            rows = g.history(root, '2026-12-02')
            self.assertNotIn('countries', rows[0])
            self.assertIn('Historical geography unknown; no location inferred from outlet', g.exceptions(rows))

    def test_only_exact_approved_https_publishers(self):
        self.assertEqual(g.publisher('https://www.aljazeera.com/news/a'), 'Al Jazeera')
        for link in ['http://www.bbc.com/a', 'https://bbc.com.evil.test/a', 'https://evil.test/a',
                     'https://user:secret@bbc.com/a', 'https://bbc.com:8443/a']:
            self.assertIsNone(g.publisher(link))

    def test_each_enabled_non_bbc_extractor_excludes_unrelated_content(self):
        text = 'Scientists describe a new discovery and explain the methods used to test their results. '
        cases = {
            'Al Jazeera': '<main id="main-content-area"><div class="wysiwyg">{}</div></main>',
            'CNA': '<article><div class="text-long">{}</div></article>',
            'MercoPress': '<section class="content-page"><div class="cnt">{}</div></section>',
            'France 24': '<div id="main-content" class="t-content--article"><div class="t-content__body">{}</div></div>',
        }
        for name, template in cases.items():
            with self.subTest(name=name):
                paragraphs = ''.join(f'<p>Section {i}. {text * 3}</p>' for i in range(6))
                markup = '<nav><p>NOT EVIDENCE</p></nav>' + template.format(paragraphs + '<aside><p>ADVERTISEMENT</p></aside>')
                result = u.extract_article_evidence(markup, name)
                self.assertNotIn('ADVERTISEMENT', result)
                self.assertNotIn('NOT EVIDENCE', result)
                self.assertGreaterEqual(len(result.split()), 200)
                with self.assertRaises(ValueError):
                    u.extract_article_evidence(template.format('<p>Too short.</p>'), name)

    def test_saved_source_is_reused_without_collecting_or_judging(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            (state / 'source.json').write_text('{}')
            model = Mock()
            with patch('plan_daily.prepare_source', return_value=state / 'source.json') as prepare, \
                    patch.object(g, 'collect') as collect:
                g.prepare('codex', '2026-12-08', state, model)
            prepare.assert_called_once()
            collect.assert_not_called()
            model.assert_not_called()

    def test_unavailable_publishers_do_not_prevent_other_evidence(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, size): return b'feed'
        entry = dict(title='New research', link='https://www.channelnewsasia.com/science/a',
                     summary='Research', published='Mon, 07 Dec 2026 10:00:00 GMT')
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(g, 'urlopen', side_effect=lambda request, **kwargs: Response() if 'channelnewsasia.com' in request.full_url else (_ for _ in ()).throw(OSError('Unavailable'))), \
                patch.object(u.feedparser, 'parse', return_value=type('Feed', (), {'entries': [entry]})()), \
                patch.object(u, 'fetch_article_evidence', return_value='Full validated evidence'):
            pool, recent, rejected = g.collect(datetime(2026,12,8,tzinfo=timezone.utc), Path(directory),
                       [('BBC', 'https://bbc.com/feed'), ('CNA', 'https://channelnewsasia.com/feed')])
        self.assertEqual(len(pool), 1)
        self.assertEqual(pool[0]['source_name'], 'CNA')
        self.assertTrue(rejected)

    def test_domestic_tv_is_rejected_even_if_editorial_assessment_is_overgenerous(self):
        candidate = article()
        candidate.update(title="Wayne Rooney wins I'm A Celebrity", summary='A domestic television final')
        a = assessment()
        a.update(celebrity_led=True, international_celebrity=True, international_event=True)
        with self.assertRaises(ValueError):
            g.select([candidate], [a], [])

    def test_new_selection_retains_report_and_archive_metadata_without_model_retries(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            candidate = article()
            candidate['evidence_text'] = 'Saved evidence'
            def judge(executable, prompt, schema, result):
                self.assertIn('domestic reality-TV victory fails', prompt.read_text())
                result.write_text(json.dumps({'assessments': [assessment()]}))
            with patch.object(g, 'collect', return_value=([candidate], [], [])):
                path = g.prepare('codex', '2026-12-09', state, judge)
            self.assertEqual(json.loads(path.read_text())['selection']['countries'], ['Kenya'])
            report = json.loads((state / 'news-selection-report.json').read_text())
            self.assertEqual(report['selected_link'], candidate['link'])
            self.assertTrue(report['exceptions'])

    def test_empty_evidence_pool_stops_before_model_and_retains_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            model = Mock()
            with patch.object(g, 'collect', return_value=([], [], [{'feed': 'CNA', 'reason': 'Unavailable'}])):
                with self.assertRaisesRegex(ValueError, 'No approved publisher'):
                    g.prepare('codex', '2026-12-09', state, model)
            model.assert_not_called()
            report = json.loads((state / 'news-selection-report.json').read_text())
            self.assertEqual(report['retrieval_rejections'][0]['reason'], 'Unavailable')

    def test_cna_nested_promotion_does_not_duplicate_or_remove_reporting(self):
        paragraphs = [f'Report {i}: Scientists measured the changing environment carefully and published their detailed findings for public review.' for i in range(14)]
        markup = '<article><div class="text-long">' + ''.join(f'<p>{p}</p>' for p in paragraphs[:7])
        markup += '<p><div class="in-article-games"><p>CNA Games Guess Word Crack the word Show More Show Less</p></div>'
        markup += ''.join(f'<p>{p}</p>' for p in paragraphs[7:]) + '</p></div></article>'
        evidence = u.extract_article_evidence(markup, 'CNA')
        self.assertNotIn('CNA Games', evidence)
        self.assertNotIn('Show More', evidence)
        for paragraph in paragraphs:
            self.assertEqual(evidence.count(paragraph), 1)
        with self.assertRaises(ValueError):
            u.extract_article_evidence('<article><div class="text-long"><div class="in-article-games"><p>' + 'Games promotional material repeated. ' * 100 + '</p></div></div></article>', 'CNA')

    def test_sidecar_geography_is_bound_to_source_without_editing_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / 'archive/lessons'
            archive.mkdir(parents=True)
            source = {'title':'Science in Brazil','link':'https://bbc.com/a','evidence_text':'Reporting from Brazil.'}
            path = archive / '2026-12-01.json'
            path.write_text(json.dumps({'source':source}))
            before = path.read_bytes()
            metadata = root / 'data/news-geography.json'
            metadata.parent.mkdir()
            label = {'source_sha256':g.geography_fingerprint(source), 'region':'Latin America/Caribbean','countries':['Brazil']}
            metadata.write_text(json.dumps({'version':1,'editions':{'2026-12-01':label}}))
            rows = g.history(archive, '2026-12-02')
            self.assertEqual(rows[0]['countries'], ['Brazil'])
            self.assertEqual(path.read_bytes(), before)
            label['source_sha256'] = 'stale'
            metadata.write_text(json.dumps({'version':1,'editions':{'2026-12-01':label}}))
            rows = g.history(archive, '2026-12-02')
            self.assertNotIn('countries', rows[0])
            self.assertIn('stale', rows[0]['geography_status'])
