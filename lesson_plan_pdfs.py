"""Print the reviewed daily reading and classroom activities, entirely offline."""
from datetime import date
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
import json
import re
from tempfile import TemporaryDirectory

from bs4 import BeautifulSoup


from daily_images import image_for_lesson

FIRST_EDITION = '2026-12-09'
DIRECTORY = Path('pdf/lesson-plans')
BANDS = {'beginner': 'A1–A2', 'intermediate': 'B1–B2', 'advanced': 'C1+'}
BLUE = '#174c77'
INK = '#162938'
ARCHIVE = DIRECTORY / 'archive.html'


def plan_page(day):
    return DIRECTORY / (date.fromisoformat(day).isoformat() + '.html')


def packet_path(day, level):
    return DIRECTORY / f'English-Ladder_{day}_{level.title()}.pdf'


def edition_paths(day):
    return [plan_page(day), *(packet_path(day, level) for level in BANDS)]


def published_plans(root):
    return sorted((root / DIRECTORY).glob('????-??-??.html'), reverse=True)


def published_plan_pdfs(root):
    return [packet_path(page.stem, level).as_posix() for page in published_plans(root) for level in BANDS]


def outcome(level, terms):
    first, second = [item['term'] for item in terms[:2]]
    return {
        'beginner': f'Retell two details using “{first}” or “{second}”.',
        'intermediate': f'Explain the main event to a partner using “{first}” and “{second}”.',
        'advanced': f'Discuss the report using “{first}” and “{second}”, and distinguish a reported detail from an interpretation.',
    }[level]


def print_packet(path, root, edition, level, picture, revised):
    from PIL import Image as PillowImage
    from pypdf import PdfReader
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (HRFlowable, Image, KeepTogether, PageBreak, Paragraph,
                                    SimpleDocTemplate, Spacer, Table, TableStyle)

    day = edition['release_date']
    lesson = edition['levels'][level]['lesson']
    title = lesson['title']
    source = edition['source']
    words = lesson['vocabulary'][:4]
    grammar = lesson['grammar']
    questions = lesson['quiz'][:3]
    sentences = lesson['news_brief_sentences']
    paragraphs = [' '.join(sentences[i:i + 3]) for i in range(0, len(sentences), 3)]
    discussion = lesson['discussion'][:2]
    target = outcome(level, words)
    for name, filename in [('Ladder', 'Vera.ttf'), ('LadderBold', 'VeraBd.ttf')]:
        pdfmetrics.registerFont(TTFont(name, str(root / 'assets/fonts' / filename)))
    styles = {}
    for name, font, size, leading, ink, before, after in [
        ('title', 'LadderBold', 22, 26, INK, 0, 9),
        ('section', 'LadderBold', 13, 16, BLUE, 8, 5),
        ('text', 'Ladder', 10.5, 14, INK, 0, 4),
        ('small', 'Ladder', 8.5, 12, '#3e5362', 0, 4),
        ('label', 'LadderBold', 9, 12, BLUE, 0, 5),
    ]:
        styles[name] = ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                                     textColor=colors.HexColor(ink), spaceBefore=before,
                                     spaceAfter=after, keepWithNext=name == 'section')

    def p(text, style='text'):
        return Paragraph(escape(str(text)), styles[style])

    def lines(n):
        return [item for _ in range(n) for item in (
            Spacer(1, 14), HRFlowable(width='100%', thickness=.45, color=colors.HexColor('#a8bac0')))]

    with PillowImage.open(root / picture['path']) as im:
        im.thumbnail((480, 320))
        photo = BytesIO()
        im.convert('RGB').save(photo, 'JPEG', quality=87)
        photo_width, photo_height = im.size
    # Crop the original artwork so its transparent margins don't shrink the printed ladder.
    with PillowImage.open(root / 'English-Ladder.png') as original:
        cropped = original.crop(original.getchannel('A').getbbox())
        logo = ImageReader(cropped)
        logo_height = 68
        logo_width = logo_height * cropped.width / cropped.height
    terms = ', '.join('“' + word['term'] + '”' for word in words[:2])
    task = {'beginner': 'Tell your partner two things that happened. Ask one question. Then change roles.',
            'intermediate': 'Brief a partner who has missed the news. Give two details. Your partner asks a follow-up question, then summarizes your answer.',
            'advanced': 'Brief your partner on the report. Identify a detail the text supports and one question it leaves open. Your partner asks what evidence would help.'}[level]
    steps = [
        ('1 · Predict', '3 min', 'Look at the picture together. Collect predictions, then come back to them after reading.'),
        ('2 · Read', '8 min', 'Read once for the main idea. Read again and mark a detail in the text.'),
        ('3 · Check the story', '8 min', 'Students compare their choices and point to the words that support them.'),
        ('4 · Use the language', '8 min', f'Use the sentence in Activity 4 to demonstrate {grammar["concept"]}. Students try it in a new sentence.'),
        ('5 · Discuss', '15 min', 'Give thinking time, exchange roles, then ask each pair to report one detail or question.'),
        ('6 · Exit check', '3 min', 'Listen to each learner’s short report or collect a written response.'),
    ]

    def coach():
        rows = [[p(name, 'label'), p(t, 'small'), p(action)] for name, t, action in steps]
        timetable = Table(rows, colWidths=[117, 48, 341], hAlign='LEFT', style=TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Ladder'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('LINEBELOW', (0, 0), (-1, -2), .35, colors.HexColor('#c9d4dd'))]))
        return [p(title, 'title'), p(f'{level.title()} · {BANDS[level]}   |   45 minutes   |   Reading and speaking', 'label'),
                p('Lesson goals', 'section'), p(f'Identify the main event and locate one supporting detail. {target}'),
                p('Teaching sequence', 'section'), timetable,
                p('For a 30-minute class', 'section'),
                p('Use 2 minutes for prediction, 6 for reading, 4 for one comprehension question, 5 for language, 10 for speaking and 3 for the exit check.'),
                p('For a 60-minute class', 'section'),
                p('Add a second interview with a new partner (8 minutes). Have students revise their summary using feedback (7 minutes).'),
                p('Teaching one-to-one', 'section'),
                p('Take the listener’s role in Activity 5. Ask for a detail from the text, then let the learner interview you.'),
                PageBreak(), p('Teaching notes and answer key', 'title'),
                p('1–2 · Predict and read', 'section'),
                p('Accept different predictions. Ask learners to verify theirs in the text. For the reading task, accept any accurate detail.'),
                p(f'Paragraph 1 supplies this example: “{sentences[0]}”'),
                p('3 · Check the story', 'section'),
                *[p(f'{i}. {chr(65 + q["correct_option_index"])}. {q["options"][q["correct_option_index"]]}  {q["option_feedback"][q["correct_option_index"]]}')
                  for i, q in enumerate(questions, 1)],
                p('4 · Use the language', 'section'), p(grammar['explanation']),
                p(f'Model from the reading: “{grammar["example_quote"]}” Accept a new sentence that uses the same pattern accurately.'),
                p('5 · Discuss', 'section'), p(f'Model a factual opening: “{sentences[0]}” Invite different views on the discussion questions. Ask which part of the answer comes from the reading.'),
                p('6 · Exit check', 'section'), p(f'Listen for an accurate account and appropriate use of the target language. {target}')]

    def students():
        from editorial import safe_url
        primary = source.get("primary_report", {})
        url = safe_url(primary.get("link", ""))
        credit = f'Source: {source["name"]} · {source.get("published_at", day)} · {source["title"]}'
        reports = ([primary] if url else []) + [report for report in source.get("additional_primary_reports", [])
                                                  if safe_url(report.get("link", ""))]
        if reports:
            source_day = (source.get("published_at") or day)[:10]
            credit = f'Sources: {source["name"]} · {source_day} and '
            credit = escape(credit) + ' · '.join(
                f'<link href="{escape(safe_url(report["link"]))}" color="{BLUE}"><u>{escape(report["name"])}</u></link>'
                for report in reports)
        else:
            credit = escape(credit)
        intro = Table([[Image(BytesIO(photo.getvalue()), width=145, height=145*photo_height/photo_width),
                        [p('1 · Before you read', 'section'), p('Look at the picture. What might the story be about? Tell a partner.')]]],
                      colWidths=[157, 349], hAlign='LEFT', style=TableStyle([
                          ('FONTNAME', (0, 0), (-1, -1), 'Ladder'),
                          ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('LEFTPADDING', (0, 0), (-1, -1), 0)]))
        return [p(title, 'title'), p(f'{level.title()} · {BANDS[level]}   |   {day}', 'label'),
                intro, p('AI-generated illustration inspired by the story.', 'small'),
                p('2 · Read the story', 'section'), p('Check your prediction. Underline one detail that helps explain the story.'),
                *[p(f'{i}: {part}') for i, part in enumerate(paragraphs, 1)],
                Paragraph(credit, styles['small']),
                KeepTogether([p('Words in the story', 'section'),
                              *[p(f'{word["term"]} — {word["definition"]}') for word in words]]),
                practice_break(), p('3 · Check the story', 'section'),
                *[KeepTogether([p(f'{i}. {q["question"]}'),
                                Paragraph('<br/>'.join(f'{chr(65+j)}. {escape(s)}' for j, s in enumerate(q['options'])), styles['small'])])
                  for i, q in enumerate(questions, 1)],
                p('4 · Use the language', 'section'), p(grammar['concept'], 'label'),
                p(grammar['explanation']), p(f'Example: “{grammar["example_quote"]}”'),
                KeepTogether([p('Write one new sentence with this pattern.'), *lines(2)]),
                KeepTogether([p('5 · Discuss', 'section'), p(task), p(f'Try these words: {terms}.'),
                              *[p(f'{i}. {v}') for i, v in enumerate(discussion, 1)],
                              p('6 · Exit check', 'section'), p(target), *lines(2)])]

    # Measure actual section lengths first. Advance the printed range if either
    # the teacher notes or the reading needs an extra page for this edition.
    def render(parts, decorate):
        buf = BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=47, rightMargin=47,
                                topMargin=65, bottomMargin=55, invariant=1, title=title, initialFontName='Ladder',
                                author='English Ladder', subject=f'{day} · {level.title()} · Lesson plan')
        doc.build(parts, onFirstPage=decorate, onLaterPages=decorate)
        return buf.getvalue()

    def blank(canvas, doc):
        pass

    practice_break = PageBreak
    sample = students()
    split = next(i for i, part in enumerate(sample) if isinstance(part, PageBreak))
    if len(PdfReader(BytesIO(render(sample[:split], blank))).pages) > 1:
        practice_break = lambda: Spacer(1, 14)
    teacher_pages = len(PdfReader(BytesIO(render(coach(), blank))).pages)
    student_pages = len(PdfReader(BytesIO(render(students(), blank))).pages)
    first, last = teacher_pages + 1, teacher_pages + student_pages

    def furniture(c, doc):
        n = doc.page
        c.setFillColor(colors.HexColor(BLUE))
        logo_x = doc.pagesize[0] - 18 - logo_width
        header_right = logo_x - 8
        c.drawImage(logo, logo_x, 698, width=logo_width, height=logo_height, mask='auto')
        c.setFont('LadderBold', 10)
        c.drawString(53, 751, 'English Ladder')
        c.setFont('LadderBold', 9)
        c.drawRightString(header_right, 751, 'TEACHER GUIDE' if n < first else 'STUDENT HANDOUT')
        if n == 1:
            c.setFont('LadderBold', 10)
            c.drawRightString(header_right, 732, f'Print pages {first}–{last} for students.')
        c.setStrokeColor(colors.HexColor('#a8bac0'))
        c.line(47, 43, 565, 43)
        c.setFillColor(colors.HexColor(INK))
        c.setFont('Ladder', 8)
        label = title
        while label and pdfmetrics.stringWidth(label + '…', 'Ladder', 8) > 260:
            label = label.rsplit(' ', 1)[0] if ' ' in label else label[:-1]
        if label != title:
            label += '…'
        c.drawString(47, 28, f'{day}   ·   {level.title()}   ·   {label}' + (f'   ·   Revised {revised}' if revised else ''))
        c.drawRightString(565, 28, f'{n} / {last}')

    data = render([*coach(), PageBreak(), *students()], furniture)
    reader = PdfReader(BytesIO(data))
    if len(reader.pages) != last:
        raise ValueError(f'Print range mismatch for {day} {level}')
    def compact(value):
        return ''.join(value.split())
    # Running headers come before body text even when a sentence spans pages.
    bodies = []
    for number in range(first, last + 1):
        header, mark, body = reader.pages[number - 1].extract_text().partition(f'{number} / {last}\n')
        if not mark or 'STUDENT HANDOUT' not in header:
            raise ValueError(f'Missing handout header for {day} {level} page {number}')
        bodies.append(body)
    learner_text = compact(' '.join(bodies))
    if any(compact(s) not in learner_text for s in sentences):
        raise ValueError(f'Student handout is missing reading text for {day} {level}')
    path.write_bytes(data)
    return first, last


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def input_signature(edition, picture):
    # Only fields used in the lesson packets can trigger a content revision.
    fields = ('title', 'news_brief_sentences', 'vocabulary', 'grammar', 'quiz', 'discussion')
    content = {level: {key: edition['levels'][level]['lesson'][key] for key in fields} for level in BANDS}
    source = edition['source']
    credit = {key: source.get(key) for key in ('name', 'published_at', 'title')}
    if source.get('primary_report'):
        credit['primary_report'] = source['primary_report']
    if source.get('additional_primary_reports'):
        credit['additional_primary_reports'] = source['additional_primary_reports']
    identity = [content, credit, picture['sha256']]
    return sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def build_edition(root, edition):
    from editorial import document
    day = edition['release_date']
    page = root / plan_page(day)
    page.parent.mkdir(parents=True, exist_ok=True)
    picture = image_for_lesson(edition, root)
    if not picture:
        raise ValueError(f'Lesson plans require the verified {day} illustration')
    signature = input_signature(edition, picture)
    content = {lv: data['lesson'] for lv, data in edition['levels'].items()}
    revised = ''
    if page.exists():
        prior = BeautifulSoup(page.read_text(), 'html.parser').select_one('[data-lesson-signature]')
        if prior:
            revised = prior.get('data-revised', '')
            if signature != prior['data-lesson-signature']:
                revised = date.today().isoformat()
    title = content['beginner']['title']
    links = []
    with TemporaryDirectory(dir=page.parent) as scratch:
        dest = Path(scratch)
        for level, band in BANDS.items():
            filename = packet_path(day, level).name
            staged = dest / filename
            first, last = print_packet(staged, root, edition, level, picture, revised)
            slug = re.sub(r'[^\w-]+', '-', title, flags=re.UNICODE).strip('-')[:80]
            download = escape(f'English-Ladder_{day}_{slug}_{level.title()}.pdf', quote=True)
            links.append(
                f'<li class="packet-card packet-{level}"><div class="packet-heading">'
                f'<h3>{level.title()}</h3><span class="packet-band">{band}</span></div>'
                f'<p class="packet-goal">{escape(outcome(level, content[level]["vocabulary"]))}</p>'
                f'<p class="packet-print">Student handout <strong>pp. {first}–{last}</strong></p>'
                f'<a class="packet-download" href="{filename}" download="{download}" data-sha256="{digest(staged)}" '
                f'aria-label="Download {level} lesson plan (PDF)">Download PDF'
                '<span class="packet-arrow" aria-hidden="true">↓</span></a></li>')
        date_label = date.fromisoformat(day).strftime('%B %d, %Y').replace(' 0', ' ')
        caption = picture.get('caption') or 'AI-generated illustration · Inspired by this lesson; not a news photograph.'
        body = (f'<article class="lesson-plan" data-lesson-signature="{signature}" data-revised="{revised}">'
                '<header class="plan-cover"><div class="plan-cover-copy">'
                f'<p class="plan-dateline"><span>Lesson plans</span><time datetime="{day}">{date_label}</time></p>'
                f'<h1 data-story-title>{escape(title)}</h1>'
                '<p class="plan-intro">Teach this story offline with a timed teacher guide, answer key, '
                'illustrated reading, and printable student activities.</p>'
                '<p class="plan-duration"><strong>45 minutes</strong><span>30- and 60-minute options</span></p></div>'
                f'<figure class="plan-art"><img src="../../{escape(picture["path"], quote=True)}" '
                f'width="{picture["width"]}" height="{picture["height"]}" fetchpriority="high" '
                f'alt="{escape(picture["alt"], quote=True)}"><figcaption>{escape(caption)}</figcaption></figure></header>'
                '<section aria-labelledby="plan-levels"><div class="plan-section-head">'
                '<h2 id="plan-levels">Choose your class level</h2>'
                '<a href="archive.html">Browse earlier lesson plans</a></div>'
                f'<ul class="plan-downloads packet-grid">{"".join(links)}</ul></section></article>')
        (dest / page.name).write_text(document('Lesson Plans · ' + title, body, prefix='../../'))
        # Install the landing page after all three validated files.
        for item in [*(packet_path(day, level).name for level in BANDS), page.name]:
            (dest / item).replace(page.parent / item)


def write_archive(root):
    from editorial import document
    archive = root / ARCHIVE
    entries = []
    for page in published_plans(root):
        html = page.read_text()
        soup = BeautifulSoup(html, 'html.parser')
        title = soup.select_one('[data-story-title]').get_text(strip=True)
        # Packet pages outlive the rolling news assets. Keep their original artwork on R2.
        image = soup.select_one('.plan-art img[src^="../../assets/news/"]')
        if image and not (page.parent / image['src']).exists() and not (root / 'archive/lessons' / f'{page.stem}.json').exists():
            from story_archive import ARCHIVE as public_archive
            archived_src = public_archive + '/' + image['src'].removeprefix('../../')
            page.write_text(html.replace(f'src="{image["src"]}"', f'src="{archived_src}"', 1))
        label = date.fromisoformat(page.stem).strftime('%B %d, %Y').replace(' 0', ' ')
        entries.append(f'<li><time datetime="{page.stem}">{label}</time> · <a href="{page.name}">{escape(title)}</a></li>')
    body = ('<section class="plan-sheet"><h1>Printable ESL lesson plans</h1>'
            '<p>Teach a news story with a free teacher guide, answer key, and printable student handouts. '
            'Each story has Beginner, Intermediate, and Advanced packets for a 45-minute class, '
            'with options for 30 or 60 minutes.</p>'
            '<h2>Browse plans by story</h2><ul class="plan-downloads">' + ''.join(entries) + '</ul>'
            '<p>For a grammar-focused class, browse the <a href="../../grammar-concepts.html">'
            'English grammar topics and teaching guides</a>.</p></section>')
    archive.write_text(document('Lesson plan archive', body, prefix='../../'))


def verify_edition(root, day, edition, check_archive=True):
    page = root / plan_page(day)
    soup = BeautifulSoup(page.read_text(), 'html.parser')
    picture = image_for_lesson(edition, root)
    if not picture or not soup.find(attrs={'data-lesson-signature': input_signature(edition, picture)}):
        raise ValueError(f'{day}: lesson plans do not match the reviewed story and illustration')
    artwork = soup.select_one('.plan-art img')
    if not artwork or artwork.get('src') != '../../' + picture['path'] or artwork.get('alt') != picture['alt']:
        raise ValueError(f'{day}: lesson plan page is missing its story illustration')
    downloads = {a['href']: a.get('data-sha256') for a in soup.select('.plan-downloads a[href]')}
    expected = {packet_path(day, level).name for level in BANDS}
    if downloads.keys() != expected:
        raise ValueError(f'{day}: missing or unexpected lesson plan downloads')
    for name, expected_hash in downloads.items():
        if digest(page.parent / name) != expected_hash:
            raise ValueError(f'{day}: incorrect PDF bytes for {name}')
    if not check_archive:
        return
    index = BeautifulSoup((root / ARCHIVE).read_text(), 'html.parser')
    if index.find('a', href=page.name) is None:
        raise ValueError(f'{day}: lesson plan archive entry missing')

def refresh_plans(root, target):
    # Reuse unchanged reviewed editions and keep their durable pages after the
    # site's rolling news archive expires. A corrected reading rebuilds in place.
    for source in sorted((root / 'archive/lessons').glob('*.json')):
        day = source.stem
        if day < FIRST_EDITION or (target and day > target):
            continue
        edition = json.loads(source.read_text())
        if day != edition['release_date']:
            raise ValueError(f'Lesson plan date mismatch: {source}')
        page = root / plan_page(day)
        if page.is_file():
            try:
                verify_edition(root, day, edition, check_archive=False)
                continue
            except (ValueError, OSError):
                pass
        build_edition(root, edition)
    if (root / DIRECTORY).is_dir():
        write_archive(root)
