"""Verify the permanent public archive and recover it through its GitHub workflow."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic, sleep
from urllib.request import Request

from bs4 import BeautifulSoup

from story_archive import ARCHIVE, digest, encoded, open_archive_request, public_files
from story_archive_r2 import verify_url


WORKFLOW = "story-archive.yml"
POLL_SECONDS = 30
RECOVERY_TIMEOUT = 75 * 60
MAX_RETRIES = 2


def verify_public_archive(root, release):
    """Check the exact archived bytes, permanent URLs, and catalog entry."""
    files, edition = public_files(Path(root), release)
    manifest = encoded({**edition, "files": {key: digest(body) for key, body in files.items()}})
    manifest_key = f"editions/{release}.json"
    for key, body in {manifest_key: manifest, **files}.items():
        try:
            verify_url(ARCHIVE, key, body)
            if not key.startswith("shared/"):
                verify_url(ARCHIVE, key, body, canonical=True)
        except (OSError, ValueError) as error:
            raise RuntimeError(f"Permanent archive verification failed for {key}: {error}") from error

    try:
        with open_archive_request(Request(f"{ARCHIVE}/index.html", headers={"Cache-Control": "no-cache"})) as response:
            catalog = BeautifulSoup(response.read(), "html.parser")
        row = next((item for item in catalog.select("li")
                    if item.time and item.time.get_text(strip=True) == release), None)
        expected_links = sorted([*edition["levels"].values(), edition["plans"]])
        if row is None or sorted(link.get("href") for link in row.select("a[href]")) != expected_links:
            raise ValueError(f"The {release} catalog entry or its lesson links are missing or incorrect.")
        if row.h2 is None or row.h2.get_text(strip=True) != edition["title"]:
            raise ValueError(f"The {release} catalog title differs from the saved edition.")
    except (OSError, ValueError) as error:
        raise RuntimeError(f"Permanent archive verification failed for index.html: {error}") from error

    return {"status": "complete", "release_date": release, "verified_at": datetime.now(timezone.utc).isoformat(),
            "manifest_sha256": digest(manifest), "files": len(files)}


def github(root, *arguments):
    try:
        command = subprocess.run(["gh", *arguments], cwd=root, capture_output=True, text=True, timeout=45)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"GitHub archive workflow check could not finish: {error}") from error
    if command.returncode:
        raise RuntimeError(f"GitHub could not complete archive workflow command: gh {' '.join(arguments)}")
    return command.stdout.strip()


def archive_runs(root):
    return json.loads(github(root, "run", "list", "--workflow", WORKFLOW, "--branch", "main",
                             "--limit", "30", "--json", "databaseId,status,conclusion,url"))


def wait_for_run(root, run_id, deadline):
    print(f"Waiting for public archive workflow {run_id}.", file=sys.stderr, flush=True)
    while monotonic() < deadline:
        run = json.loads(github(root, "run", "view", str(run_id), "--json", "status,conclusion,url"))
        if run["status"] == "completed":
            print(f"Public archive workflow {run['conclusion']}: {run['url']}", file=sys.stderr, flush=True)
            if run["conclusion"] == "failure":
                try:
                    log = github(root, "run", "view", str(run_id), "--log-failed")
                    details = [line for line in log.splitlines() if any(token in line for token in
                               ("Checking archived object:", "Uploading archived object:", "Error:", "ClientError:"))]
                    for line in details[-5:]:
                        print(line[:400], file=sys.stderr, flush=True)
                except RuntimeError:
                    pass
            return run
        sleep(min(POLL_SECONDS, max(0, deadline - monotonic())))
    raise RuntimeError(f"Public archive workflow {run_id} is still running after the recovery window.")


def recover_public_archive(root, release):
    """Await existing work, then dispatch up to two date-specific archive retries."""
    deadline = monotonic() + RECOVERY_TIMEOUT
    last_error = None
    last_run = None

    def check():
        nonlocal last_error
        try:
            return verify_public_archive(root, release)
        except (RuntimeError, OSError, ValueError) as error:
            last_error = str(error)
            return None

    verified = check()
    if verified:
        return verified
    print(f"Public archive pending: {last_error}", file=sys.stderr, flush=True)

    # Active push/dispatch runs already serialize in GitHub's archive concurrency group.
    observed = set()
    while monotonic() < deadline:
        runs = archive_runs(root)
        active = [run for run in runs if run["status"] != "completed" and run["databaseId"] not in observed]
        if not active:
            break
        run_id = active[-1]["databaseId"]
        last_run = wait_for_run(root, run_id, deadline)
        observed.add(run_id)
        verified = check()
        if verified:
            return verified

    for _ in range(MAX_RETRIES):
        if monotonic() >= deadline:
            break
        output = github(root, "workflow", "run", WORKFLOW, "--ref", "main", "-f", f"edition={release}")
        match = re.search(r"/actions/runs/(\d+)\b", output)
        if not match:
            raise RuntimeError("The archive workflow was dispatched, but GitHub did not identify its run; check the workflow queue before retrying.")
        last_run = wait_for_run(root, match.group(1), deadline)
        # Allow a successful workflow's permanent catalog and file URLs to become visible.
        checks = 3 if last_run["conclusion"] == "success" else 1
        for retry in range(checks):
            verified = check()
            if verified:
                return verified
            if retry + 1 < checks and monotonic() < deadline:
                sleep(min(POLL_SECONDS, max(0, deadline - monotonic())))

    link = last_run["url"] if last_run else WORKFLOW
    raise RuntimeError(f"Permanent public archive remains pending after recovery: {last_error}. Last workflow: {link}")
