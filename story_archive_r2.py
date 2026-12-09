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
from urllib.request import Request, urlopen

from story_archive import ARCHIVE, ORIGIN, START, digest, encoded, public_files

BUCKET = "english-ladder-public-archive"
ENDPOINT = "https://35f54f15edb91fa1d38da7b8eb7583f5.r2.cloudflarestorage.com"


def verify_url(origin, key, data):
    expected = digest(data)
    request = Request(f"{origin}/{key}?archive_verify={expected}", headers={"Cache-Control": "no-cache"})
    with urlopen(request, timeout=20) as result:
        if sha256(result.read(len(data) + 1)).hexdigest() != expected:
            raise ValueError(f"Incorrect bytes at {origin}/{key}")


def put(client, key, data, kind=None):
    client.put_object(Bucket=BUCKET, Key=key, Body=data,
                      ContentType=kind or mimetypes.guess_type(key)[0] or "application/octet-stream",
                      CacheControl="public, max-age=31536000, immutable" if key.startswith("shared/") else "no-cache")
    verify_url(ARCHIVE, key, data)


def catalog(client):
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
                    f'<p>{escape(item["topic"])}</p><p>{" · ".join(links)}</p></li>')
    if not rows:
        rows.append("<li>The first archived edition is scheduled for December 9, 2026.</li>")
    body = ("<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport "
            "content='width=device-width,initial-scale=1'><title>Daily story archive | English Ladder</title>"
            "<style>body{max-width:52rem;margin:3rem auto;padding:0 1.2rem;color:#182e42;font:1.06rem/1.6 system-ui}"
            "a{color:#165984}li{padding:1rem 0;border-top:1px solid #ccd7de}ul{padding:0;list-style:none}"
            "h2,p{margin:.3rem 0}input{font:inherit;padding:.35rem;width:min(24rem,95%)}</style>"
            "<main><a href='https://englishladder.com/'>English Ladder</a><h1>Daily story archive</h1>"
            "<label>Find a story by title, date, or topic<br><input type=search id=q></label><ul>" +
            "".join(rows) + "</ul></main><script>q.oninput=()=>{for(const e of document.querySelectorAll('li'))"
            "e.hidden=!e.textContent.toLowerCase().includes(q.value.trim().toLowerCase())}</script></html>")
    put(client, "index.html", body.encode(), "text/html; charset=utf-8")


def publish(root, day, client):
    files, edition = public_files(root, day)
    # Wait for this exact edition to reach the primary site. Never publish a fixture
    # or a superseded edition from a stale checkout.
    source = root / f"news/{day}/beginner.html"
    for attempt in range(61):
        try:
            verify_url(ORIGIN, source.relative_to(root).as_posix(), source.read_bytes())
            break
        except (HTTPError, URLError, OSError, ValueError):
            if attempt == 60:
                raise
            sleep(30)
    # Bind all original dated teaching files (including the three PDFs) to live bytes.
    for key in files:
        if key.startswith("shared/"):
            continue
        verify_url(ORIGIN, key, (root / key).read_bytes())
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
