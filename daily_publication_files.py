"""Stage the complete generated edition and reject missing or changed Git bytes."""
import argparse
import re
import hashlib
from pathlib import Path
import subprocess

from lesson_plan_pdfs import ARCHIVE, FIRST_EDITION
from daily_publication import ROOT, LEVELS, edition_fingerprint, saved_edition_status


def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root)


def required_files(root, release):
    paths = set(edition_fingerprint(root, release))
    paths.update(['index.html', 'archive.html', 'lesson-data.json'])
    if release >= FIRST_EDITION:
        paths.add(ARCHIVE.as_posix())
    paths.update(f'{level}.html' for level in LEVELS)
    return sorted(paths)


def generated(path):
    p = Path(path)
    return (p.suffix == '.html' or path in {'sitemap.xml', 'lesson-data.json', 'content/seo-index.json'}
            or p.parent == ARCHIVE.parent and p.suffix == '.pdf' and re.fullmatch(
                r'English-Ladder_\d{4}-\d{2}-\d{2}_(Beginner|Intermediate|Advanced)', p.stem)
            or path.startswith('sitemaps/') and p.suffix == '.xml'
            or path.startswith(('archive/lessons/', 'data/vocabulary-translations/')) and p.suffix == '.json'
            or path.startswith('assets/news/') and p.suffix in {'.json', '.webp'})


def check_tree(root, release, tree):
    for name in required_files(root, release):
        spec = f':{name}' if tree == 'index' else f'HEAD:{name}'
        try:
            body = git(root, 'show', spec)
        except subprocess.CalledProcessError as error:
            raise ValueError(f'Required publication file missing from {tree}: {name}') from error
        if hashlib.sha256(body).digest() != hashlib.sha256((Path(root) / name).read_bytes()).digest():
            raise ValueError(f'Required publication file differs in {tree}: {name}')


def stage(root, release):
    # Include generated updates and expiry deletions; reject code/audio or other work.
    changed = set(git(root, 'diff', '--name-only', 'HEAD', '-z').decode().split('\0'))
    changed.update(git(root, 'ls-files', '--others', '--exclude-standard', '-z').decode().split('\0'))
    changed.discard('')
    unexpected = sorted(p for p in changed if not generated(p))
    if unexpected:
        raise ValueError(f'Unrelated changes must be resolved before publication: {unexpected}')
    paths = sorted(changed | set(required_files(root, release)))
    git(root, 'add', '-A', '--', *paths)
    check_tree(root, release, 'index')
    git(root, 'diff', '--cached', '--check')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--date', required=True)
    parser.add_argument('--stage', action='store_true')
    parser.add_argument('--check-head', action='store_true')
    args = parser.parse_args()
    complete, reason = saved_edition_status(ROOT, args.date)
    if not complete:
        raise ValueError(reason)
    if args.stage:
        stage(ROOT, args.date)
    else:
        check_tree(ROOT, args.date, 'HEAD' if args.check_head else 'index')
    print(f'Complete publication file set verified for {args.date}.')


if __name__ == '__main__':
    main()
