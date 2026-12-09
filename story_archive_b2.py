"""Deliver verified local preservation ZIPs to an explicitly private Backblaze B2 bucket."""
from base64 import b64encode
import fcntl
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request

from story_archive import encoded, open_archive_request, verify_private

CONFIG = Path.home() / ".config" / "english-ladder" / "b2-archive.json"
BUCKET = "english-ladder-preservation-philstilwell"


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.replace(stream.name, path)
        finally:
            Path(stream.name).unlink(missing_ok=True)


def configured():
    if CONFIG.is_file():
        if CONFIG.stat().st_mode & 0o077:
            raise ValueError("B2 configuration must be readable only by the Mac account owner")
        return json.loads(CONFIG.read_text())
    if sys.platform == "darwin":
        try:
            result = subprocess.run(
                ["/usr/bin/security", "find-generic-password", "-s", "English Ladder B2 preservation",
                 "-a", "nightly-producer", "-w"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20, check=False)
        except subprocess.TimeoutExpired:
            raise ValueError("The Mac login keychain did not release the archive credential in time") from None
        if result.returncode == 0:
            try:
                return json.loads(result.stdout)
            except ValueError:
                raise ValueError("The Mac archive credential has an invalid format") from None
    raise ValueError("B2 access is pending. Authorize the archive keychain item or run story_archive_b2.py --configure.")


def send(url, *, headers=None, body=None, binary=False, upload=False):
    host = urlsplit(url)
    name = host.hostname or ""
    is_b2_host = name.endswith(".backblazeb2.com")
    is_upload_pod = upload and re.fullmatch(r"pod-[a-z0-9-]+\.backblaze\.com", name)
    if host.scheme != "https" or not (is_b2_host or is_upload_pod):
        raise ValueError("Unexpected B2 destination")
    request = Request(url, data=body, headers=headers or {})
    with open_archive_request(request, timeout=75) as response:
        return response.read() if binary else json.load(response)


class PrivateBucket:
    def __init__(self, config):
        token = b64encode((config["id"] + ":" + config["key"]).encode()).decode()
        auth = send("https://api.backblazeb2.com/b2api/v4/b2_authorize_account",
                    headers={"Authorization": "Basic " + token})
        storage = auth["apiInfo"]["storageApi"]
        self.api = storage["apiUrl"]
        self.download = storage["downloadUrl"]
        self.token = auth["authorizationToken"]
        self.name = config["bucket"]
        buckets = self.call("b2_list_buckets", {"accountId": auth["accountId"], "bucketName": self.name})["buckets"]
        if len(buckets) != 1 or buckets[0]["bucketName"] != self.name or buckets[0]["bucketType"] != "allPrivate":
            raise ValueError("B2 must confirm the named preservation bucket is private before any upload")
        self.bucket_id = buckets[0]["bucketId"]

    def call(self, method, payload):
        return send(f"{self.api}/b2api/v4/{method}", headers={
            "Authorization": self.token, "Content-Type": "application/json"}, body=encoded(payload))

    def preserve(self, path):
        expected = verify_private(path)
        key = f"editions/{path.parent.name}/{path.name}"
        return self.store_and_restore(key, path.read_bytes(), "application/zip", expected)

    def store_and_restore(self, key, data, content_type, expected):
        found = self.call("b2_list_file_names", {"bucketId": self.bucket_id,
                          "startFileName": key, "maxFileCount": 1})["files"]
        if found and found[0]["fileName"] == key:
            file_id = found[0]["fileId"]
        else:
            upload = self.call("b2_get_upload_url", {"bucketId": self.bucket_id})
            saved = send(upload["uploadUrl"], headers={
                "Authorization": upload["authorizationToken"], "X-Bz-File-Name": quote(key, safe="/"),
                "X-Bz-Content-Sha1": hashlib.sha1(data).hexdigest(), "Content-Type": content_type},
                body=data, upload=True)
            file_id = saved["fileId"]
        route = "/b2api/v4/b2_download_file_by_id?" + urlencode({"fileId": file_id})
        auth = {"Authorization": self.token}
        # Both endpoints come from B2 for this account. Keep the same immutable
        # file ID if either hostname is unavailable on the producer's network.
        try:
            restored = send(self.api + route, headers=auth, binary=True)
        except HTTPError as error:
            if error.code not in (404, 405, 408, 429, 500, 502, 503, 504):
                raise
            restored = send(self.download + route, headers=auth, binary=True)
        except (URLError, TimeoutError):
            restored = send(self.download + route, headers=auth, binary=True)
        if hashlib.sha256(restored).hexdigest() != expected:
            raise ValueError(f"B2 restored bytes differ for {key}")
        return {"bucket": self.name, "key": key, "file_id": file_id, "sha256": expected}


def drain(root):
    queue = root / ".daily-agent" / "archive-queue"
    if not queue.is_dir():
        return {"status": "empty"}
    with (queue / ".delivery.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "delivery_in_progress"}
        pending = [p for p in sorted(queue.glob("????-??-??/*.zip")) if not p.with_suffix(".b2.json").is_file()]
        if not pending:
            return {"status": "complete", "pending": 0}
        try:
            remote = PrivateBucket(configured())
            for path in pending:
                atomic(path.with_suffix(".b2.json"), encoded(remote.preserve(path)))
        except (KeyError, ValueError, OSError) as error:
            # Avoid logging response headers, signed URLs or authentication material.
            detail = str(error) if isinstance(error, ValueError) else type(error).__name__
            return {"status": "pending", "pending": sum(not p.with_suffix(".b2.json").is_file() for p in pending),
                    "detail": detail}
        return {"status": "complete", "verified": len(pending)}


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configure", action="store_true")
    parser.add_argument("--check", action="store_true", help="Write and restore a small preservation format record")
    args = parser.parse_args()
    if args.configure:
        name = input(f"Private bucket [{BUCKET}]: ").strip() or BUCKET
        if not re.fullmatch(r"[A-Za-z0-9-]{6,63}", name):
            parser.error("Invalid Backblaze bucket name")
        cfg = {"bucket": name, "id": input("Bucket-scoped application key ID: ").strip(),
               "key": getpass.getpass("Application key (hidden): ").strip()}
        PrivateBucket(cfg)
        atomic(CONFIG, encoded(cfg))
        print("Verified private bucket and saved credentials with owner-only access.")
    if args.check:
        remote = PrivateBucket(configured())
        data = encoded({"project": "English Ladder", "format": 1, "checksum": "SHA-256"})
        receipt = remote.store_and_restore("checks/preservation-format-v1.json", data, "application/json",
                                           hashlib.sha256(data).hexdigest())
        print(f"Verified B2 upload and restore in {receipt['bucket']}. SHA-256: {receipt['sha256']}")
    result = drain(Path(__file__).resolve().parent)
    print(json.dumps(result))
    return 1 if result["status"] == "pending" else 0


if __name__ == "__main__":
    raise SystemExit(main())
