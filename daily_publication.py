"""Read-only shortcut for a complete daily edition that is already live.

No generation, page rendering, paid requests, or email delivery occurs here.
An incomplete edition or an inconclusive network check leaves recovery enabled.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from daily_images import image_for_lesson, image_paths
from daily_schedule import scheduled_release_date
from lesson_plan_pdfs import FIRST_EDITION, edition_paths, verify_edition
from vocabulary_translations import read_record, source_data, source_key

ROOT = Path(__file__).resolve().parent
LEVELS = ("beginner", "intermediate", "advanced")
CHATGPT_NODE = Path("/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node")
# Existing receipts from before the public archive became a completion requirement stay valid.
PUBLIC_ARCHIVE_REQUIRED_FROM = "2026-12-23"


def edition_fingerprint(root, release_date):
    """Bind a completion receipt to the actual lesson, page and supporting bytes."""
    root = Path(root)
    archive = root / "archive/lessons" / f"{release_date}.json"
    edition = json.loads(archive.read_text())
    paths = [archive, *image_paths(edition, root)]
    if release_date >= FIRST_EDITION:
        paths.extend(root / p for p in edition_paths(release_date))
    for level in LEVELS:
        paths.append(root / "news" / release_date / f"{level}.html")
        source = source_data(edition["levels"][level]["lesson"], level)
        paths.append(root / "data/vocabulary-translations" / f"{source_key(source)}.json")
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in paths}


def public_archive_verified(record):
    archive = record.get("public_archive")
    return (isinstance(archive, dict) and archive.get("status") == "complete"
            and archive.get("release_date") == record.get("release_date")
            and bool(archive.get("verified_at"))
            and isinstance(archive.get("manifest_sha256"), str)
            and len(archive["manifest_sha256"]) == 64
            and all(char in "0123456789abcdef" for char in archive["manifest_sha256"])
            and type(archive.get("files")) is int and archive["files"] > 0)


def completion_record(root, release_date, public_archive=None):
    """Called by finish_publication only after the full live checks pass."""
    record = {"version": 1, "release_date": release_date,
              "verified_at": datetime.now(timezone.utc).isoformat(),
              "files": edition_fingerprint(root, release_date)}
    if public_archive is not None:
        record["public_archive"] = public_archive
    if release_date >= PUBLIC_ARCHIVE_REQUIRED_FROM and not public_archive_verified(record):
        raise ValueError("The permanent public archive must be verified before completion.")
    return record


def completed_publication_status(root, release_date):
    """Local-only shortcut; uncertain or pending publications must use recovery."""
    state = Path(root) / ".daily-agent" / release_date
    try:
        if (state / "publication-pending.json").exists():
            return False, "Publication handoff still needs its owning chat."
        record = json.loads((state / "publication-complete.json").read_text())
        if (record.get("version") == 1 and record.get("release_date") == release_date
                and record.get("verified_at")
                and record.get("files") == edition_fingerprint(root, release_date)):
            if release_date >= PUBLIC_ARCHIVE_REQUIRED_FROM and not public_archive_verified(record):
                return False, "The permanent public archive has no matching verification receipt."
            return True, "Edition already fully verified; local completion record matches."
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return False, "No matching completion record; continue normal publication checks."


def node_executable():
    """Resolve Node explicitly because scheduled macOS tasks have a minimal PATH."""
    configured = os.environ.get("ENGLISH_LADDER_NODE")
    candidates = (configured, shutil.which("node"), str(CHATGPT_NODE),
                  "/opt/homebrew/bin/node", "/usr/local/bin/node")
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate))
    raise FileNotFoundError("A supported Node executable is not installed.")


def saved_edition_status(root, release_date):
    """Reuse the image and translation validators without loading an API client."""
    root = Path(root)
    try:
        path = root / "archive/lessons" / f"{release_date}.json"
        edition = json.loads(path.read_text())
        if edition["release_date"] != release_date:
            return False, "The saved edition has a different release date."
        for level in LEVELS:
            lesson = edition["levels"][level]["lesson"]
            if not all(isinstance(lesson.get(key), str) and lesson[key].strip()
                       for key in ("title", "overview")):
                return False, f"The saved {level} lesson is incomplete."
            if not lesson.get("news_brief_sentences") or not lesson.get("vocabulary"):
                return False, f"The saved {level} lesson is incomplete."
            if not (root / "news" / release_date / f"{level}.html").is_file():
                return False, f"The saved {level} page is missing."
        if not image_for_lesson(edition, root=root):
            return False, "The daily illustration needs recovery."
        if release_date >= FIRST_EDITION:
            verify_edition(root, release_date, edition)
        # Match the scheduled translation pass: the newest three editions.
        paths = sorted((root / "archive/lessons").glob("*.json"), reverse=True)[:3]
        for path in paths:
            recent = json.loads(path.read_text())
            for level in LEVELS:
                source = source_data(recent["levels"][level]["lesson"], level)
                if not read_record(source, root / "data/vocabulary-translations"):
                    return False, f"Reviewed translations need recovery for {path.stem}/{level}."
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return False, "A saved lesson or supporting file is missing or invalid."
    return True, "Saved lessons, illustration, and recent translations are complete."


def check_publication(root, release_date, run=subprocess.run):
    complete, reason = saved_edition_status(root, release_date)
    if not complete:
        return False, reason
    try:
        result = run(
            [node_executable(), "cloudflare/check-daily-publication.cjs", release_date],
            cwd=root, capture_output=True, text=True, timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False, "The live publication check did not complete; recovery remains enabled."
    if result.returncode:
        return False, "The complete saved edition could not be verified live; recovery remains enabled."
    return True, "Today's complete edition is verified live; skip generation, tests, and page rebuilding."


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", default="")
    parser.add_argument("--require-published", action="store_true",
                        help="Fail without doing recovery if the edition is not verified live.")
    parser.add_argument("--completed-only", action="store_true",
                        help="Check the saved completion record only, without network or Git checks.")
    args = parser.parse_args(argv)
    release_date = (date.fromisoformat(args.date).isoformat()
                    if args.date else scheduled_release_date().isoformat())
    if args.completed_only:
        published, reason = completed_publication_status(ROOT, release_date)
        result = {"release_date": release_date, "already_published": published, "reason": reason}
        if published:
            from story_archive_b2 import drain
            result["b2_archive"] = drain(ROOT)
            if release_date >= PUBLIC_ARCHIVE_REQUIRED_FROM:
                result["public_archive"] = {"status": "complete"}
        print(json.dumps(result))
        return int(not published)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    # Save the target date before the network check, including on a failed probe.
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as stream:
            stream.write(f"release_date={release_date}\npublishing_revision={revision}\n")
    published, reason = check_publication(ROOT, release_date)
    if output:
        with open(output, "a") as stream:
            stream.write(f"already_published={str(published).lower()}\n")
    result = {"release_date": release_date, "already_published": published, "reason": reason}
    if published and release_date >= PUBLIC_ARCHIVE_REQUIRED_FROM:
        result["public_archive_pending"] = not completed_publication_status(ROOT, release_date)[0]
    print(json.dumps(result))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as stream:
            stream.write(f"### Daily publication check: {release_date}\n\n{reason}\n")
    return int(args.require_published and not published)


if __name__ == "__main__":
    raise SystemExit(main())
