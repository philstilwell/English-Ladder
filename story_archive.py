"""Export only published teaching materials, and retain a private, restorable edition."""
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import json
import os
import re
import ssl

import certifi
from bs4 import BeautifulSoup
from daily_images import image_for_lesson
from daily_publication import edition_fingerprint
from lesson_plan_pdfs import BANDS, edition_paths, plan_page

START = "2026-12-09"
ORIGIN = "https://englishladder.com"
ARCHIVE = "https://archive.englishladder.com"
# Build inputs and editorial records never enter this public allowlist.
STATIC = frozenset("styles.css editorial.css site.css study-routes.css seo.css app.js learning.js site.js ai-practice.js study-routes.js assets/brand/favicon.png assets/brand/ladder-mark.png".split())


def encoded(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def digest(data):
    return sha256(data).hexdigest()


def open_archive_request(request, timeout=20):
    request.add_header("User-Agent", "EnglishLadderArchive/1.0 (+https://englishladder.com/)")
    return urlopen(request, context=ssl.create_default_context(cafile=certifi.where()), timeout=timeout)


def safe_file(root, path):
    full = root / path
    if full.resolve() != root.resolve() / path or not full.is_file():
        raise ValueError(f"Archive input must be a regular file: {path}")
    return full.read_bytes()


def archive_reading_metadata(page, path, illustration):
    urls = {f"{ORIGIN}/{key}": f"{ARCHIVE}/{key}" for key in (path, illustration)}
    urls[f"{ORIGIN}/archive.html"] = f"{ARCHIVE}/index.html"
    for tag in page.select('meta[property="og:url"], meta[property="og:image"], meta[name="twitter:image"]'):
        tag['content'] = urls.get(tag['content'], tag['content'])
    schema = page.select_one('[data-seo-schema]')
    if schema:
        def replace_urls(value):
            if isinstance(value, dict):
                return {key: replace_urls(item) for key, item in value.items()}
            if isinstance(value, list):
                return [replace_urls(item) for item in value]
            if isinstance(value, str):
                base, fragment, suffix = value.partition('#')
                return urls.get(base, base) + fragment + suffix
            return value

        from seo import write_schema
        write_schema(page, replace_urls(json.loads(schema.string)))


def public_files(root, day):
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("Invalid edition date")
    edition = json.loads(safe_file(root, f"archive/lessons/{day}.json"))
    if edition["release_date"] != day:
        raise ValueError("Edition date differs from the requested day")
    picture = image_for_lesson(edition, root)
    if not picture:
        raise ValueError("Verified illustration missing")
    materials = {f"news/{day}/{level}.html" for level in BANDS}
    materials.update(p.as_posix() for p in edition_paths(day))
    materials.add(picture["path"])
    shared = {}
    output = {}
    plan = plan_page(day).as_posix()
    for path in sorted(materials):
        raw = safe_file(root, path)
        if not path.endswith(".html"):
            output[path] = raw
            continue
        page = BeautifulSoup(raw, "html.parser")
        for tag in page.select("[href], [src]"):
            for attr in ("href", "src"):
                href = tag.get(attr)
                if not href or href.startswith(("#", "data:", "mailto:")):
                    continue
                url = urlsplit(urljoin(f"{ORIGIN}/{path}", href))
                if url.netloc != "englishladder.com":
                    continue
                is_canonical = tag.name == "link" and "canonical" in (tag.get("rel") or [])
                if is_canonical and path == plan:
                    # Dated plans remain permanently available on the main site.
                    tag[attr] = f"{ORIGIN}/{plan}"
                    continue
                key = url.path.lstrip("/")
                if key in STATIC:
                    if key not in shared:
                        data = safe_file(root, key)
                        name = f"shared/{digest(data)}/{Path(key).name}"
                        shared[key] = name
                        output[name] = data
                    target = "/" + shared[key]
                elif key in materials:
                    target = "/" + key
                elif key in ("archive.html", "pdf/lesson-plans/archive.html"):
                    target = "/index.html"
                elif tag.name in ("img", "script") or (tag.name == "link" and "stylesheet" in (tag.get("rel") or [])):
                    raise ValueError(f"Unpackaged lesson dependency: {key}")
                else:
                    tag[attr] = url.geturl()
                    continue
                value = urlunsplit(("", "", target, "", url.fragment))
                tag[attr] = ARCHIVE + value if is_canonical else value
        if path.startswith("news/"):
            archive_reading_metadata(page, path, picture['path'])
        for tag in page.select("[data-site-root]"):
            tag["data-site-root"] = ORIGIN + "/"
        output[path] = page.encode()
    info = {"date": day, "title": edition["levels"]["beginner"]["lesson"]["title"],
            "topic": edition["levels"]["beginner"]["lesson"].get("topic", ""),
            "levels": {level: f"/news/{day}/{level}.html" for level in BANDS},
            "plans": "/" + edition_paths(day)[0].as_posix()}
    return output, info


def stage_private(root, day, state):
    """An atomic, immutable ZIP per revision. Repeated identical captures reuse it."""
    paths = edition_fingerprint(root, day)
    files = {}
    for name, expected in paths.items():
        data = safe_file(root, name)
        if digest(data) != expected:
            raise ValueError(f"Edition changed during capture: {name}")
        files[name] = data
    # Current generation writes these output types; exclude logs, locks, receipts,
    # environment files and anything outside the edition working directory.
    for path in sorted(state.rglob("*")):
        if (path.name in ("producer-active.json", "publication-pending.json", "publication-complete.json")
                or any(part.startswith(".") for part in path.relative_to(state).parts)
                or path.suffix not in (".json", ".txt", ".png", ".webp")):
            continue
        rel = path.relative_to(state).as_posix()
        files["production/" + rel] = safe_file(state, rel)
    rendered, info = public_files(root, day)
    for name, data in rendered.items():
        files["public/" + name] = data
    manifest = encoded({"schema": 1, "edition": info, "files": {k: digest(v) for k, v in sorted(files.items())}})
    revision = digest(manifest)
    queue = root / ".daily-agent" / "archive-queue" / day
    queue.mkdir(parents=True, exist_ok=True, mode=0o700)
    archive = queue / (revision + ".zip")
    if not archive.exists():
        with TemporaryDirectory(dir=queue) as tmp:
            temp = Path(tmp) / "edition.zip"
            with ZipFile(temp, "w") as out:
                for name, data in sorted({**files, "manifest.json": manifest}.items()):
                    out.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
            with ZipFile(temp) as check:
                if check.testzip() or digest(check.read("manifest.json")) != revision:
                    raise ValueError("Archive validation failed")
            temp.chmod(0o600)
            os.replace(temp, archive)
    return archive


def verify_private(path):
    with ZipFile(path) as archive:
        data = archive.read("manifest.json")
        if digest(data) != path.stem:
            raise ValueError("Archive revision differs from its manifest")
        manifest = json.loads(data)
        if set(archive.namelist()) != set(manifest["files"]) | {"manifest.json"}:
            raise ValueError("Incomplete archive")
        for name, checksum in manifest["files"].items():
            if digest(archive.read(name)) != checksum:
                raise ValueError(f"Invalid archived object: {name}")
    return digest(path.read_bytes())


def protect_expiring(root, release):
    """On the production path, keep affected sources until both destinations verify."""
    from datetime import timedelta
    from lesson_retention import RETENTION_DAYS
    from story_archive_b2 import drain
    cutoff = (date.fromisoformat(release) - timedelta(days=RETENTION_DAYS - 1)).isoformat()
    if cutoff <= START:
        return
    for src in sorted((root / "archive/lessons").glob("*.json")):
        day = src.stem
        if not START <= day < cutoff:
            continue
        revision = stage_private(root, day, root / ".daily-agent" / day)
        receipt = revision.with_suffix(".b2.json")
        if not receipt.exists():
            drain(root)
        if not receipt.exists() or json.loads(receipt.read_text()).get("sha256") != verify_private(revision):
            raise ValueError(f"Retaining {day} until its B2 restore is verified.")
        files, info = public_files(root, day)
        with open_archive_request(Request(f"{ARCHIVE}/editions/{day}.json")) as response:
            saved = json.load(response)
        if saved.get("date") != day or saved.get("files") != {k: digest(v) for k, v in files.items()}:
            raise ValueError(f"Retaining {day} until its current R2 files verify.")
