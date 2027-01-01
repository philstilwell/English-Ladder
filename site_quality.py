"""Shared offline publishing checks and durable learner-facing pages."""
from datetime import date as calendar_date, timedelta
import html
import json
from pathlib import Path
from urllib.parse import urljoin
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parent
ORIGIN='https://englishladder.com/'
LEVELS=('beginner','intermediate','advanced')
def e(s):return html.escape(str(s),quote=True)

def enhance_page(soup,path,prefix):
    relative=path.relative_to(ROOT).as_posix()
    if not soup.select_one('script[src*="site.js"]'):
        tag=soup.new_tag('script',src=prefix+'site.js?v=20260906b',defer=True);soup.head.append(tag)
    if not soup.select_one('link[href*="site.css"]'):
        soup.head.append(soup.new_tag('link',rel='stylesheet',href=prefix+'site.css?v=20260906b'))
    for a in soup.select('.site-links a'):
        if a.get_text(strip=True).lower() in {'daily news', 'daily stories'}:a['data-level-link']=''
    footer=soup.select_one('.site-footer')
    if footer:
        for a in footer.select('a[href]'):
            if Path(a['href']).name=='continue.html':a.decompose()
        for target,label in [('study-routes.html','Study routes'),('archive.html','News archive'),('about.html','About & corrections'),('privacy.html','Privacy')]:
            if not footer.find('a',href=prefix+target):
                a=soup.new_tag('a',href=prefix+target);a.string=label;footer.append(a)
    for a in soup.select('a.explore-story'):
        a['data-level-link']=''
    for a in soup.select('.story-levels a'):
        a['data-level-choice']=Path(a.get('href','')).stem
    for panel in soup.select('[data-study-controls],.save-word'):
        panel.decompose()
    for textarea in soup.select('[data-study-draft]'):
        del textarea['data-study-draft']
    if path.name in [v+'.html' for v in LEVELS] and path.parent==ROOT:
        hero=soup.select_one('.page-hero')
        if hero and not hero.select_one('[data-archive-link]'):
            a=soup.new_tag('a',href='archive.html',attrs={'data-archive-link':'','class':'text-link'});a.string='Browse all dated lessons →';hero.append(a)
        for lesson in soup.select('.daily-lesson'):
            key=lesson.get('data-lesson-key','')
            if not lesson.select_one('.permanent-lesson-link'):
                p=soup.new_tag('p',attrs={'class':'permanent-lesson-link'})
                a=soup.new_tag('a',href=f'news/{key}/{path.name}');a.string='Dated lesson page · available for 50 days';p.append(a)
                lesson.select_one('.lesson-content').append(p)
            else:
                lesson.select_one('.permanent-lesson-link a').string='Dated lesson page · available for 50 days'
    for textarea in soup.select('textarea'):
        if not textarea.get('maxlength'):textarea['maxlength']='8000'
    if relative.startswith('grammar-concepts/'):
        from grammar_curriculum import remove_graphic_correction_panels
        remove_graphic_correction_panels(soup)
    from reading_layout import prepare_reading_layout, finish_reading_layout
    prepare_reading_layout(soup,path,ROOT,prefix)
    if path.name == 'us-life.html':
        from us_life_content import enhance_page as enhance_life_content
        enhance_life_content(soup)
        from us_life_language_ui import enhance_page as enhance_life_languages
        enhance_life_languages(soup)
    from ai_extensions import enhance_page as enhance_ai
    enhance_ai(soup,path,prefix)
    from study_routes import enhance_page as enhance_routes
    enhance_routes(soup,relative,prefix)
    # Give returning readers the current controls instead of cached older files.
    updated_assets={'app.js','learning.js','site.js','tools.js','work.js','us-life.js','styles.css','editorial.css','site.css','work.css','work-ai.css','ai-practice.js','work-ai.js','work-ready.js'}
    for tag in soup.select('script[src],link[rel="stylesheet"][href]'):
        attr='src' if tag.name=='script' else 'href'
        asset=tag[attr].split('?',1)[0]
        if not asset.startswith(('https:','http:','//')) and Path(asset).name in updated_assets:
            version={'styles.css':'20261008-quality-pass2','tools.js':'20261008-teaching-quality1','work-ai.css':'20260930-prompt-spacing1','site.js':'20260915-stable-reading1','site.css':'20261008-quality-pass2','us-life.js':'20261008-quality-pass2','learning.js':'20261008-quality-pass2','app.js':'20260907-plain-titles1','editorial.css':'20261008-quality-pass2','ai-practice.js':'20261008-quality-pass2','work-ai.js':'20260908-ai-languages1','work-ready.js':'20260908-ai-languages1','work.css':'20261014-book-web1','work.js':'20261014-book-web1'}.get(Path(asset).name,'20260906-quality1')
            if Path(asset).name == 'site.css':
                version = '20270101-footer'
            elif Path(asset).name in {'site.js', 'learning.js', 'editorial.css'}:
                version = '20261210-reader'
            if Path(asset).name == 'learning.js' and soup.select_one('[data-lesson-stage="practice"]'):
                version = '20261224-check'
            tag[attr]=asset+'?v='+version
    from seo import enhance_page as enhance_search
    enhance_search(soup,path,prefix)
    finish_reading_layout(soup)

def news_dateline(day, category):
    stamp = calendar_date.fromisoformat(day)
    label = f'{stamp:%b} {stamp.day}, {stamp.year}'
    topic = category.replace('-', ' ').capitalize()
    return f'<time datetime="{day}">{label}</time> · {e(topic)}'


def archive_listing(editions):
    from daily_images import image_for_lesson
    latest = []
    weeks = {}
    categories = set()
    for index, data in enumerate(editions):
        day = data['release_date']
        lesson = data['levels']['beginner']['lesson']
        category = data.get('source', {}).get('category', 'world')
        categories.add(category)
        stamp = calendar_date.fromisoformat(day)
        search_date = f'{stamp:%b} {stamp.day}, {stamp.year} {stamp:%B} {stamp.day}'
        search = ' '.join([lesson['title'], day, search_date, category, category.replace('-', ' '), lesson['topic'],
                           lesson['grammar']['concept'], *(word['term'] for word in lesson['vocabulary'])])
        links = ' '.join(f'<a href="news/{day}/{level}.html">{level.title()}</a>' for level in LEVELS)
        picture = image_for_lesson(data, ROOT) if index < 3 else None
        thumbnail = ''
        if picture:
            thumbnail = (f'<figure class="archive-thumbnail"><img src="{e(picture["path"])}" '
                         f'width="{picture["width"]}" height="{picture["height"]}" alt="{e(picture["alt"])}" '
                         'loading="lazy" decoding="async"><figcaption>AI illustration</figcaption></figure>')
        card = (f'<article class="library-card" data-library-item data-news-date="{day}" '
                f'data-search="{e(search)}" data-category="{e(category)}">{thumbnail}'
                f'<p class="news-dateline">{news_dateline(day, category)}</p>'
                f'<h2><a data-level-link href="news/{day}/beginner.html">{e(lesson["title"])}</a></h2>'
                f'<p class="archive-overview">{e(lesson["overview"])}</p><p class="archive-levels">{links}</p></article>')
        if index < 3:
            latest.append(card)
        else:
            monday = stamp - timedelta(days=stamp.weekday())
            weeks.setdefault(monday, []).append(card)
    groups = []
    if latest:
        groups.append('<section class="archive-latest" data-archive-group aria-label="Latest stories">'
                      f'<div class="library-grid">{"".join(latest)}</div></section>')
    for monday, cards in weeks.items():
        groups.append(f'<section class="archive-week" data-archive-group aria-label="Week of {monday:%B} {monday.day}">'
                      f'<h2 class="archive-week-heading">Week of {monday:%B} {monday.day}, {monday.year}</h2>'
                      f'{"".join(cards)}</section>')
    return ''.join(groups), sorted(categories)


def build_news_archive():
    from editorial import document,level_links,decorate_page
    from update_site import render_lesson_html,render_lesson_title,LEVELS as CONFIG,release_datetime_from_archive,require_archive_lesson_minimums
    require_archive_lesson_minimums(ROOT/'archive/lessons')
    editions=[];compact={}
    paths=sorted((ROOT/'archive/lessons').glob('*.json'),reverse=True)
    for path in paths:
        data=json.loads(path.read_text());date=data['release_date'];source=data.get('source',{})
        editions.append(data)
        category=source.get('category','world')
        for config in CONFIG:
            level=config['name'].lower();lesson=data['levels'][level]['lesson']
            lesson_soup=BeautifulSoup(render_lesson_html(lesson,config,release_datetime_from_archive(data),source),'html.parser')
            lesson_soup.details['open']=''
            lesson_soup.summary['hidden']=''
            for duplicate in lesson_soup.select('.lesson-description, .lesson-content > .header'):
                duplicate.decompose()
            content=str(lesson_soup)
            reviewed=data.get('editorial_review',{}).get('date') or lesson.get('editorial_check',{}).get('date','')[:10]
            notice=(f'Teaching text revised {reviewed}; this summary is limited to the saved source evidence.' if reviewed else 'Archive lesson. This older lesson has not yet received the September 2026 editorial review. Check the linked source for context.')
            body=f'<section class="page-hero"><p class="eyebrow news-dateline">{news_dateline(date, category)}</p><h1>{render_lesson_title(lesson["title"])}</h1><p>{e(lesson["overview"])}</p>{level_links(level)}<p class="archive-notice">{e(notice)}</p><a href="../../archive.html">Browse the archive</a></section>{content}'
            target=ROOT/'news'/date/f'{level}.html';target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(document(lesson['title'],body,f'theme-{level} news-permalink','../../',f'{level}.html'))
            decorate_page(target)
            if not compact.get(level):compact[level]={'headline':lesson['title'],'brief':' '.join(lesson['news_brief_sentences']),'url':f'news/{date}/{level}.html'}
    listing, cats = archive_listing(editions)
    body=f'<section class="page-hero"><p class="eyebrow">Return to a story</p><h1>News lesson archive</h1><p>Explore the last 50 days of news lessons by date, topic, word, or grammar point. The <a href="https://archive.englishladder.com/index.html">permanent daily story archive</a> starts with the December 9, 2026 edition.</p><p>Prefer everyday topics? Try <a href="stories/food-market/beginner.html" data-level-link>the food market</a> or <a href="stories/city-trees/beginner.html" data-level-link>trees in the city</a>.</p></section><section data-library><div class="library-filters"><label>Search the archive<input type="search" data-library-search placeholder="Try a date, travel, or passive"></label><label>Topic<select data-library-category><option value="">All topics</option>{"".join(f"<option>{e(c)}</option>" for c in cats)}</select></label></div><p data-library-count role="status">{len(editions)} stories</p><p data-library-empty hidden>No stories match. Try another word or date.</p>{listing}</section>'
    target=ROOT/'archive.html';target.write_text(document('News lesson archive',body));decorate_page(target)
    (ROOT/'lesson-data.json').write_text(json.dumps(compact,ensure_ascii=False,indent=2)+'\n')

def build_information_pages():
    from editorial import document,decorate_page
    pages={
      'about':('About English Ladder','''<h2>How lessons are made</h2><p>Grammar lessons and work courses use locally maintained teaching material. Daily news lessons use an automated drafting process based on saved source evidence. Automated checks test the lesson structure, evidence references, and question format. These checks reduce errors; they do not replace editorial judgment.</p><p>Level labels are study guidance, not certified assessments. Beginner lessons aim for short, useful language; higher levels add nuance and reasoning. Choose the level where you can understand the main idea and still learn something.</p><h2>News and difficult topics</h2><p>News may cover disasters, violence, or other difficult events. Topic notes help you choose. For a lighter starting point, use the everyday stories on Discover. Source links show where reporting came from; the lesson date is the release date, which may differ from the article date.</p><p>Lesson illustrations are labeled as AI-generated and are not photographs of reported events. Photographs have credits. English Ladder uses blue; English Road uses green so you can recognize where you are.</p><h2 id="corrections">Report a correction</h2><p>Found an unclear rule, incorrect answer, or layout problem? <a href="https://github.com/philstilwell/English-Ladder/issues/new?title=Lesson%20correction">Open a correction report</a> with the page address, the sentence or question, and a brief explanation. GitHub requires an account; please include no private learner information. You can also ask your teacher to submit a report.</p><h2>Recent corrections</h2><p>6 September 2026: revised all 44 grammar concepts and their PDF editions; converted all grammar response activities to multiple choice with feedback for each selected option; repaired incomplete diagnostic feedback; limited sentence tools to contextual suggestions; revised the latest seven news lessons to remove details unsupported by their saved summaries.</p><p>Corrections are also recorded with the affected news lesson data. See <a href="archive.html">the archive</a> for lesson dates.</p>'''),
      'privacy':('Privacy and your practice','''<p>You can read lessons and use practice activities without creating an English Ladder account.</p><h2>Practice and browser preferences</h2><p>News lessons offer speaking activities without a writing box. Quiz and grammar answers stay on the current page. The retired general learning-history feature, saved vocabulary lists, and saved grammar selections remain unavailable. Any records left by the retired saving feature can be removed through your browser’s site-data settings.</p><p>When you select Finish lesson, a completion marker for that story and level is saved in this browser. Colored circles show every level you have finished for that story in the dated lesson list and news archive, even when you switch levels. Select Completed again to mark the current level unfinished and remove only its circle. These markers contain no answers or notes, are not uploaded, and do not sync between browsers or devices. Clear this site’s data in your browser settings to remove them. If browser storage is unavailable, the marker lasts only on the current page.</p><p>Everyday English units have a Mark as completed button. It saves only a completion marker for that unit in this browser and shows a checkmark beside the unit icon in its heading and shortcut box. Select Completed again to remove the marker. These markers are not uploaded and do not sync between browsers or devices. If browser storage is unavailable, your change lasts only on the current page.</p><p>Your selected level and explanation language may still be stored in this browser. The vocabulary language buttons remember only your selected language, including Simplified Chinese or Brazilian Portuguese. Definitions are prepared before publication; clicking a language button does not send your reading or answers to an AI service.</p><p>English for Work does not save course drafts, answers, completion records, or reading history. Its lesson dots show your scroll position on the current page only. Earlier saved work-course drafts and progress are removed when you open an English for Work page, if browser settings permit removal. If browser storage is blocked, any old records remain unused and can be removed through your browser's site-data settings.</p><p>Your writing is not submitted for automatic grading. Use fictional details for work practice.</p><h2>Optional AI practice</h2><p>AI extension buttons copy published lesson material to your clipboard. They do not include your drafts, saved answers, or recordings, and English Ladder does not send the prompts to an AI service. If you paste a prompt into another service, that service handles it under its own terms. Review its privacy and pricing information and use fictional details. The prompts are optional; the regular lessons work without AI.</p><h2>Audio and recording</h2><p>The optional practice recorder requests microphone permission only when you press Record. Recordings are kept in the current page for playback and are not uploaded by English Ladder. Leaving the page releases the microphone. The older model-voice control uses the browser's speech service; its implementation can vary by browser and device. It is optional.</p><h2>Visits and external services</h2><p>The site includes Cloudflare Web Analytics for aggregate traffic information. The site does not attach practice answers, notes, or recordings to custom analytics events. <a href="https://www.cloudflare.com/privacypolicy/">Cloudflare explains its data practices here</a>. The site is hosted on Cloudflare; hosting providers may process connection information such as IP addresses in serving the site. External links, including English Road and correction reports on GitHub, have their own privacy practices.</p><p>Daily lesson generation happens separately from your browser practice. It uses news sources and external generation services; your drafts are not included.</p><p>Updated 30 September 2026.</p>'''),
      'continue':('Review your English','''<p>Revisit a lesson or practice a useful expression from memory. No learning record is needed.</p><section data-review-practice><h2>Polite requests and clarification</h2><p>Read these expressions, then look away and try saying each one in a new situation.</p><ul><li>Could you say that again, please?</li><li>Do you mean the morning or the afternoon?</li><li>Could we meet on Friday?</li></ul><p>For a guided conversation and a short quiz, copy the complete AI prompt below.</p></section><h2>Choose another lesson</h2><div class="stage-actions"><a class="secondary-button" href="archive.html">Browse news lessons</a><a class="secondary-button" href="grammar-concepts.html">Review grammar</a><a class="secondary-button" href="efsp.html">Practice English for Work</a></div>'''),
      '404':('Let’s find your lesson','''<p>This address does not point to a published page. You can still find the lesson by topic or date.</p><div class="stage-actions"><a class="primary-button" href="/archive.html">Search news lessons</a><a class="secondary-button" href="/grammar-concepts.html">Browse grammar</a><a class="secondary-button" href="/index.html">Go to Discover</a></div>''')
    }
    for name,(title,copy) in pages.items():
        hero = f'<section class="page-hero"><p class="eyebrow">English Ladder</p><h1>{title}</h1></section>'
        if name == 'about':
            hero = f'''<section class="page-hero about-intro">
              <div><h1>{title}</h1>
                <p>English Ladder offers practical English for independent learners and teachers: daily news, grammar, everyday conversations, and English for Work. English Road, our sister site, helps you check your level.</p>
              </div>
              <figure class="about-editor">
                <img class="about-portrait" src="assets/editorial/phil-stilwell.webp" alt="Portrait of Phil Stilwell" width="672" height="896">
                <figcaption><strong>Phil Stilwell</strong><span>Site editor</span></figcaption>
              </figure>
            </section>'''
        path = ROOT / f'{name}.html'
        path.write_text(document(title, f'{hero}<div class="reading-width information-page">{copy}</div>'))
        decorate_page(path)
        if name=='404':
            s=BeautifulSoup(path.read_text(),'html.parser')
            for tag in s.find_all(['a','link','script','img']):
                for attr in ['href','src']:
                    value=tag.get(attr,'')
                    if value and not value.startswith(('/','#','https:','http:')):tag[attr]='/'+value
            path.write_text(str(s))

def write_sitemap():
    from seo import write_sitemaps
    return write_sitemaps()

def publish_quality_pages():
    from ai_extensions import build_library
    from study_routes import build_page
    build_page()
    build_library()
    build_news_archive();build_information_pages()

def rebuild_news_levels():
    """Rebuild rolling pages from archived data using the current renderer."""
    from update_site import render_lesson_html, LEVELS as CONFIG, LESSON_LIMIT, release_datetime_from_archive,require_archive_lesson_minimums
    require_archive_lesson_minimums(ROOT/'archive/lessons')
    archives=sorted((ROOT/'archive/lessons').glob('*.json'),reverse=True)[:LESSON_LIMIT]
    for config in CONFIG:
        path=ROOT/config['file_path']
        soup=BeautifulSoup(path.read_text(),'html.parser');container=soup.select_one('#lesson-container')
        if not container:continue
        container.clear()
        if not archives:
            empty=soup.new_tag('p',id='empty-state')
            empty.string='No news lessons are available from the last 50 days. Explore the everyday stories on Discover.'
            container.append(empty)
        for archive in archives:
            data=json.loads(archive.read_text());lesson=data['levels'][config['name'].lower()]['lesson']
            node=BeautifulSoup(render_lesson_html(lesson,config,release_datetime_from_archive(data),data.get('source')),'html.parser').details
            container.append(node)
        path.write_text(str(soup))
