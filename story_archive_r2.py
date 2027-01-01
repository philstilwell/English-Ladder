"""Publish reviewed edition files to the dedicated R2 bucket, then verify public bytes."""
import argparse
from datetime import date
from hashlib import sha256
from html import escape
import json
import mimetypes
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request
from uuid import uuid4

from story_archive import ARCHIVE, ORIGIN, START, STATIC, digest, encoded, open_archive_request, public_files

BUCKET = "english-ladder-public-archive"
ENDPOINT = "https://35f54f15edb91fa1d38da7b8eb7583f5.r2.cloudflarestorage.com"
PRODUCTION_WORKER = "https://englishladder.philstilwell.workers.dev"


def verify_url(origin, key, data, *, canonical=False):
    expected = digest(data)
    headers = {"Cache-Control": "no-cache", "Accept-Encoding": "identity"}
    if data and origin == ARCHIVE:
        headers["Range"] = f"bytes=0-{len(data)-1}"
    # Avoid cached 404s while the site or archive is updating.
    freshness = f"&check={uuid4().hex}"
    url = f"{origin}/{key}"
    if not canonical:
        url += f"?archive_verify={expected}{freshness}"
    request = Request(url, headers=headers)
    with open_archive_request(request) as result:
        if result.status == 206 and result.headers.get("Content-Range") != f"bytes 0-{len(data)-1}/{len(data)}":
            raise ValueError(f"Incomplete representation at {origin}/{key}")
        if sha256(result.read(len(data) + 1)).hexdigest() != expected:
            raise ValueError(f"Incorrect bytes at {origin}/{key}")


def put(client, key, data, kind=None):
    # A resumed publication can reuse an object only after verifying its public bytes.
    print(f"Checking archived object: {key}", flush=True)
    try:
        verify_url(ARCHIVE, key, data)
    except HTTPError as error:
        if error.code not in (404, 416):
            raise
    except ValueError:
        pass
    else:
        return
    print(f"Uploading archived object: {key} ({len(data)} bytes)", flush=True)
    client.put_object(Bucket=BUCKET, Key=key, Body=data,
                      ContentType=kind or mimetypes.guess_type(key)[0] or "application/octet-stream",
                      CacheControl="public, max-age=31536000, immutable" if key.startswith("shared/") else "no-cache")
    verify_url(ARCHIVE, key, data)


def catalog(client):
    from editorial import footer

    editions = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix="editions/"):
        for entry in page.get("Contents", []):
            if entry["Key"].endswith(".json"):
                item = json.loads(client.get_object(Bucket=BUCKET, Key=entry["Key"])["Body"].read())
                editions.append(item)
    rows = []
    for item in sorted(editions, key=lambda e: e["date"], reverse=True):
        links = []
        for level in ("beginner", "intermediate", "advanced"):
            url = escape(item["levels"][level], quote=True)
            links.append(f'<a href="{url}">{level.title()}</a>')
        links.append(f'<a href="{escape(item["plans"], quote=True)}">Lesson plans and PDFs</a>')
        rows.append(f'<li><time>{escape(item["date"])}</time><h2>{escape(item["title"])}</h2>'
                    f'<p>{escape(item["topic"])}</p><p class="archive-levels">{" · ".join(links)}</p></li>')
    if not rows:
        rows.append("<li>The first archived edition is scheduled for December 9, 2026.</li>")
    stylesheets = []
    for name in ('styles.css', 'site.css'):
        css = Path(__file__).with_name(name).read_bytes()
        stylesheet = f"shared/{digest(css)}/{name}"
        put(client, stylesheet, css, "text/css; charset=utf-8")
        stylesheets.append(f'<link rel="stylesheet" href="/{stylesheet}">')
    body = ("<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport "
            "content='width=device-width,initial-scale=1'><title>English News Lesson Archive | English Ladder</title>"
            f'<link rel="canonical" href="{ARCHIVE}/index.html">'
            '<meta name="description" content="Browse archived English Ladder news lessons at three levels. '
            'Find older stories by topic or date, with printable ESL lesson plans and student handouts.">'
            + "".join(stylesheets) +
            "<style>body{max-width:52rem;margin:3rem auto;padding:0 1.2rem;color:#182e42;font:1.06rem/1.6 system-ui}"
            "a{color:#165984}li{padding:1rem 0;border-top:1px solid #ccd7de}ul{padding:0;list-style:none}"
            ".site-footer{margin-top:3rem;font-size:.875rem}.home-footer a{box-sizing:border-box}"
            "h2,p{margin:.3rem 0}input{font:inherit;padding:.35rem;width:min(24rem,95%)}</style>"
            "<main><a href='https://englishladder.com/'>English Ladder</a><h1>Daily story archive</h1>"
            "<p>Find older news lessons at Beginner, Intermediate, and Advanced levels, along with classroom plans.</p>"
            "<label>Find a story by title, date, or topic<br><input type=search id=q></label><ul>" +
            "".join(rows) + "</ul>" + footer(ORIGIN + "/") + "</main><script>q.oninput=()=>{for(const e of document.querySelectorAll('li'))"
            "e.hidden=!e.textContent.toLowerCase().includes(q.value.trim().toLowerCase())}</script></html>")
    put(client, "index.html", body.encode(), "text/html; charset=utf-8")


def verify_source(key, data):
    origin = PRODUCTION_WORKER if key.endswith(".html") else ORIGIN
    # The deployment manifest can reach the public site before individual files.
    for delay in (10, 20, 40, 60, 120, None):
        try:
            return verify_url(origin, key, data)
        except HTTPError as error:
            if error.code != 404:
                raise
            if delay is None:
                raise RuntimeError(f"Still missing after retries: {origin}/{key}") from error
            error.close()
            print(f"HTTP 404 at {origin}/{key}. Retrying in {delay}s.", flush=True)
            sleep(delay)


def publish(root, day, client):
    files, edition = public_files(root, day)
    sources = {key: (root / key).read_bytes() for key in files if not key.startswith("shared/")}
    for key in STATIC:
        path = root / key
        if path.is_file():
            data = path.read_bytes()
            if f"shared/{digest(data)}/{path.name}" in files:
                sources[key] = data
    hashes = {key: digest(data) for key, data in sources.items()}
    edition_version = hashes[f"news/{day}/beginner.html"]
    # The branded site publishes hashes before the CDN adds analytics to HTML.
    for attempt in range(61):
        try:
            manifest = Request(f"{ORIGIN}/deployment.json?archive_verify={edition_version}",
                               headers={"Cache-Control": "no-cache"})
            with open_archive_request(manifest) as response:
                deployed = json.load(response)["files"]
            if any(deployed.get(key) != checksum for key, checksum in hashes.items()):
                raise ValueError(f"The primary deployment does not contain the complete {day} edition yet")
            break
        except (HTTPError, URLError, OSError, ValueError):
            if attempt == 60:
                raise
            sleep(30)
    for key, data in sources.items():
        verify_source(key, data)
    for key, data in sorted(files.items(), key=lambda pair: pair[0].endswith(".html")):
        put(client, key, data)
    edition["files"] = {key: digest(data) for key, data in sorted(files.items())}
    put(client, f"editions/{day}.json", encoded(edition), "application/json")
    print(f"{day}: verified {len(files)} public files on R2", flush=True)


def main():
    import boto3
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dates", nargs="*")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    client = boto3.client("s3", endpoint_url=ENDPOINT, region_name="auto")
    if args.dates == ["auto"]:
        # Reconcile the entire live window. Two quick pushes or a failed previous
        # job cannot skip an edition. Remote records survive local expiry.
        dates = [p.stem for p in sorted((root / "archive/lessons").glob("*.json")) if p.stem >= START]
        from botocore.exceptions import ClientError
        for day in dates:
            files, info = public_files(root, day)
            info["files"] = {key: digest(data) for key, data in files.items()}
            try:
                previous = client.get_object(Bucket=BUCKET, Key=f"editions/{day}.json")
                if json.loads(previous["Body"].read()) == info:
                    continue
            except ClientError as error:
                if error.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                    raise
            publish(root, day, client)
    else:
        for day in sorted(set(args.dates)):
            if date.fromisoformat(day).isoformat() != day or day < START:
                raise ValueError(f"Expected a published archive date from {START} onwards")
            publish(root, day, client)
    catalog(client)


if __name__ == "__main__":
    main()
