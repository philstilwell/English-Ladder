"""Build public feeds from the same saved edition featured on Discover."""
from datetime import datetime
from email.utils import format_datetime
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from daily_images import image_for_lesson

ROOT = Path(__file__).resolve().parent
ORIGIN = 'https://englishladder.com'
ARCHIVE = 'https://archive.englishladder.com'
LEVELS = ('beginner', 'intermediate', 'advanced')
ATOM = 'http://www.w3.org/2005/Atom'
MEDIA = 'http://search.yahoo.com/mrss/'
ET.register_namespace('atom', ATOM)
ET.register_namespace('media', MEDIA)


def daily_items(root):
    # Use the actual published selection. Build clocks and archive upload timing vary.
    home = (root / 'index.html').read_text(encoding='utf-8')
    match = re.search(r'data-completion-story="news/(\d{4}-\d\d-\d\d)"', home)
    if not match:
        raise ValueError('Discover has no daily edition')
    latest = match[1]
    paths = sorted((root / 'archive/lessons').glob('*.json'), reverse=True)
    retained = [p for p in paths if '2026-12-09' <= p.stem <= latest]
    if not retained or retained[0].stem != latest:
        raise ValueError(f'Missing featured edition {latest}')
    for path in retained[:14]:
        day = path.stem
        edition = json.loads(path.read_text(encoding='utf-8'))
        if edition['release_date'] != day:
            raise ValueError(f'Incorrect release date in {path.name}')
        picture = image_for_lesson(edition, root)
        for level in LEVELS:
            page = f'news/{day}/{level}.html'
            lesson = edition['levels'][level]['lesson']
            if not (root / page).is_file() or not all(lesson[k].strip() for k in ('title', 'overview')):
                raise ValueError(f'Incomplete lesson {page}')
            # The archive is populated after the main site goes live.
            host = ORIGIN if day == latest else ARCHIVE
            item = dict(id=f'{ARCHIVE}/{page}', url=f'{host}/{page}',
                        title=lesson['title'], content_text=lesson['overview'],
                        date_published=edition['release_iso'], tags=[level], _edition=day)
            if picture:
                item['image'] = f"{host}/{picture['path']}"
            yield item


class PageMetadata(HTMLParser):
    """Read public page titles and descriptions, without copying course bodies."""
    def __init__(self, path):
        super().__init__()
        self.title = self.description = ''
        self.in_title = False
        with path.open(encoding='utf-8') as stream:
            self.feed(stream.read(16384))
        if not self.title or not self.description:
            raise ValueError(f'Missing syndication metadata for {path.name}')

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == 'title':
            self.in_title = True
        if tag == 'meta' and fields.get('name') == 'description':
            self.description = fields['content']

    def handle_data(self, data):
        if self.in_title:
            self.title += data

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False


def catalogue(root, pattern):
    paths = root.glob(pattern)
    if pattern.startswith('grammar'):
        paths = sorted(paths, key=lambda p: int(p.stem.split('-')[-1]), reverse=True)
    else:
        paths = sorted(paths)
    for path in paths:
        page = PageMetadata(path)
        url = f'{ORIGIN}/{path.relative_to(root).as_posix()}'
        yield dict(id=url, url=url, title=page.title.removesuffix(' | English Ladder'),
                   content_text=page.description)


def rss(filename, title, items):
    tree = ET.Element('rss', version='2.0')
    channel = ET.SubElement(tree, 'channel')
    ET.SubElement(channel, 'title').text = 'English Ladder · ' + title
    ET.SubElement(channel, 'link').text = ORIGIN + '/'
    ET.SubElement(channel, 'description').text = 'Explore ' + title + ' with English Ladder.'
    ET.SubElement(channel, 'language').text = 'en'
    ET.SubElement(channel, f'{{{ATOM}}}link', href=f'{ORIGIN}/{filename}',
                  rel='self', type='application/rss+xml')
    for entry in items:
        node = ET.SubElement(channel, 'item')
        label = ''
        if 'date_published' in entry:
            level = entry['tags'][0].title()
            label = level + ' · '
            ET.SubElement(node, 'category').text = level
            stamp = datetime.fromisoformat(entry['date_published'].replace('Z', '+00:00'))
            ET.SubElement(node, 'pubDate').text = format_datetime(stamp)
        ET.SubElement(node, 'title').text = label + entry['title']
        ET.SubElement(node, 'link').text = entry['url']
        ET.SubElement(node, 'guid', isPermaLink='false').text = entry['id']
        # RSS readers commonly render descriptions as HTML.
        ET.SubElement(node, 'description').text = escape(entry['content_text'], quote=False)
        if 'image' in entry:
            ET.SubElement(node, f'{{{MEDIA}}}content', medium='image', url=entry['image'])
    ET.indent(tree)
    return ET.tostring(tree, encoding='utf-8', xml_declaration=True).decode() + '\n'


def feeds(root=ROOT):
    items = list(daily_items(root))
    result = {
        'feed.json': json.dumps(dict(version='https://jsonfeed.org/version/1.1',
                                     title='English Ladder · Daily lessons', language='en',
                                     home_page_url=ORIGIN + '/', feed_url=ORIGIN + '/feed.json',
                                     items=items), ensure_ascii=False, indent=2) + '\n',
        'feed.xml': rss('feed.xml', 'Daily lessons', items),
    }
    for level in LEVELS:
        name = f'feeds/{level}.xml'
        result[name] = rss(name, level.title() + ' news', [i for i in items if level in i['tags']])
    result['feeds/grammar.xml'] = rss('feeds/grammar.xml', 'Grammar concepts',
                                      catalogue(root, 'grammar-concepts/concept-*.html'))
    result['feeds/work.xml'] = rss('feeds/work.xml', 'English for Work', catalogue(root, 'efsp-*.html'))
    return result


if __name__ == '__main__':
    print(json.dumps(feeds()))
