import hashlib
import json
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from zipfile import ZipFile

import story_archive as archive
import story_archive_b2 as b2


class StoryArchiveTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.day = archive.START
        self.state = self.root / ".daily-agent" / self.day
        self.state.mkdir(parents=True)
        (self.root / "edition.json").write_text("private evidence")
        (self.state / "image.png").write_bytes(b"original")
        (self.state / "publication-pending.json").write_text("{}")
        public = {"news/lesson.html": b"public"}
        self.info = {"date": self.day, "title": "Test"}
        self.addCleanup(patch.stopall)
        patch.object(archive, "public_files", return_value=(public, self.info)).start()
        patch.object(archive, "edition_fingerprint",
                     return_value={"edition.json": archive.digest(b"private evidence")}).start()

    def stage(self):
        return archive.stage_private(self.root, self.day, self.state)

    def test_revision_is_repeatable_and_corrected_source_retains_original(self):
        first = self.stage()
        self.assertEqual(self.stage(), first)
        with ZipFile(first) as zipped:
            self.assertIn("production/image.png", zipped.namelist())
            self.assertNotIn("production/publication-pending.json", zipped.namelist())
            self.assertEqual(zipped.read("public/news/lesson.html"), b"public")
        (self.state / "image.png").write_bytes(b"new original")
        second = self.stage()
        self.assertNotEqual(second, first)
        self.assertTrue(first.is_file())
        self.assertNotEqual(archive.verify_private(first), archive.verify_private(second))

    def test_failed_restore_leaves_queue_and_success_writes_receipt_once(self):
        item = self.stage()
        with patch.object(b2, "configured", return_value={}), patch.object(b2, "PrivateBucket") as bucket:
            upload = bucket.return_value.preserve
            upload.side_effect = ValueError("restore mismatch")
            self.assertEqual(b2.drain(self.root)["status"], "pending")
            self.assertFalse(item.with_suffix(".b2.json").exists())
            upload.side_effect = None
            upload.return_value = {"sha256": archive.verify_private(item), "key": "saved"}
            self.assertEqual(b2.drain(self.root)["verified"], 1)
            self.assertEqual(b2.drain(self.root)["pending"], 0)
            self.assertEqual(upload.call_count, 2)

    def test_public_b2_bucket_rejected_before_upload(self):
        auth = {"accountId": "id", "authorizationToken": "dummy", "apiInfo": {"storageApi": {
            "apiUrl": "https://api.example.backblazeb2.com", "downloadUrl": "https://read.example.backblazeb2.com"}}}
        with patch.object(b2, "send", side_effect=[auth, {"buckets": [{"bucketName": "archive",
                "bucketType": "allPublic", "bucketId": "bucket"}]}]) as send:
            with self.assertRaisesRegex(ValueError, "private"):
                b2.PrivateBucket({"bucket": "archive", "id": "id", "key": "example"})
            self.assertEqual(send.call_count, 2)

    def test_download_must_match_and_retry_reuses_existing_b2_file(self):
        path = self.stage()
        remote = object.__new__(b2.PrivateBucket)
        remote.bucket_id, remote.name, remote.download, remote.token = "id", "private", "https://f.backblazeb2.com", "token"
        remote.api = "https://api.example.backblazeb2.com"
        key = f"editions/{self.day}/{path.name}"
        with patch.object(remote, "call", return_value={"files": [{"fileName": key, "fileId": "one"}]}) as call:
            with patch.object(b2, "send", return_value=b"wrong"):
                with self.assertRaisesRegex(ValueError, "differ"):
                    remote.preserve(path)
            with patch.object(b2, "send", return_value=path.read_bytes()):
                self.assertEqual(remote.preserve(path)["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
            with patch.object(b2, "send", side_effect=[TimeoutError(), path.read_bytes()]) as fetch:
                self.assertEqual(remote.preserve(path)["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
                self.assertEqual([c.args[0] for c in fetch.call_args_list],
                                 [base + "/b2api/v4/b2_download_file_by_id?fileId=one"
                                  for base in (remote.api, remote.download)])
            self.assertEqual([c.args[0] for c in call.call_args_list], ["b2_list_file_names"] * 3)

    def test_capture_failure_preserves_live_publication_handoff(self):
        import plan_daily_runner as runner
        mark = self.state / "publication-pending.json"
        with patch.object(runner, "check_publication", return_value=(True, "live")), \
                patch.object(archive, "stage_private", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                runner.finish_publication(self.day, self.state)
        self.assertTrue(mark.exists())
        self.assertFalse((self.state / "publication-complete.json").exists())

    def test_public_archive_failure_preserves_publication_handoff(self):
        import plan_daily_runner as runner
        mark = self.state / "publication-pending.json"
        mark.write_text("{}")
        with patch.object(runner, "check_publication", return_value=(True, "live")), \
                patch.object(archive, "stage_private", return_value=Path("preservation.zip")), \
                patch("public_archive_recovery.recover_public_archive", side_effect=RuntimeError("archive pending")):
            with self.assertRaisesRegex(RuntimeError, "archive pending"):
                runner.finish_publication(self.day, self.state)
        self.assertTrue(mark.exists())
        self.assertFalse((self.state / "publication-complete.json").exists())

    def test_public_archive_receipt_is_saved_before_handoff_is_cleared(self):
        import plan_daily_runner as runner
        mark = self.state / "publication-pending.json"
        mark.write_text("{}")
        result = {"status": "complete", "files": 20}
        with patch.object(runner, "check_publication", return_value=(True, "live")), \
                patch.object(archive, "stage_private", return_value=Path("preservation.zip")), \
                patch("public_archive_recovery.recover_public_archive", return_value=result), \
                patch.object(runner, "completion_record", return_value={"public_archive": result}) as receipt:
            self.assertEqual(result, runner.finish_publication(self.day, self.state))
        receipt.assert_called_once_with(runner.ROOT, self.day, result)
        self.assertEqual({"public_archive": result}, json.loads((self.state / "publication-complete.json").read_text()))
        self.assertFalse(mark.exists())


class PublicArchiveTests(unittest.TestCase):
    def test_recovery_waits_for_existing_job_then_retries_saved_edition(self):
        import public_archive_recovery as recovery
        pending = RuntimeError("manifest missing")
        receipt = {"status": "complete", "files": 20}
        active = {"databaseId": 10, "status": "in_progress"}
        failed = {"conclusion": "failure", "url": "https://example.test/actions/runs/10"}
        successful = {"conclusion": "success", "url": "https://example.test/actions/runs/11"}
        with patch.object(recovery, "verify_public_archive", side_effect=[pending, pending, receipt]), \
                patch.object(recovery, "archive_runs", side_effect=[[active], []]), \
                patch.object(recovery, "wait_for_run", side_effect=[failed, successful]) as wait, \
                patch.object(recovery, "github", return_value=successful["url"]) as dispatch:
            self.assertEqual(receipt, recovery.recover_public_archive(Path("."), "2026-12-23"))
        self.assertEqual([call.args[1] for call in wait.call_args_list], [10, "11"])
        dispatch.assert_called_once_with(Path("."), "workflow", "run", recovery.WORKFLOW,
                                         "--ref", "main", "-f", "edition=2026-12-23")

    def test_recovery_stops_after_bounded_failures_without_claiming_completion(self):
        import public_archive_recovery as recovery
        failed = {"conclusion": "failure", "url": "https://example.test/actions/runs/11"}
        with patch.object(recovery, "verify_public_archive", side_effect=RuntimeError("catalog missing")), \
                patch.object(recovery, "archive_runs", return_value=[]), \
                patch.object(recovery, "wait_for_run", return_value=failed), \
                patch.object(recovery, "github", return_value=failed["url"]) as dispatch:
            with self.assertRaisesRegex(RuntimeError, "catalog missing.*actions/runs/11"):
                recovery.recover_public_archive(Path("."), "2026-12-23")
        self.assertEqual(dispatch.call_count, recovery.MAX_RETRIES)

    def test_retry_reuses_verified_public_object(self):
        import story_archive_r2 as r2
        client = Mock()
        with patch.object(r2, "verify_url") as verify:
            r2.put(client, "shared/example/style.css", b"abc")
        verify.assert_called_once_with(r2.ARCHIVE, "shared/example/style.css", b"abc")
        client.put_object.assert_not_called()

    def test_retry_uploads_and_verifies_missing_or_changed_object(self):
        import story_archive_r2 as r2
        for error in (HTTPError("https://example.test", 404, "Not found", {}, None),
                      ValueError("Incorrect bytes")):
            with self.subTest(error=error):
                client = Mock()
                with patch.object(r2, "verify_url", side_effect=[error, None]) as verify:
                    r2.put(client, "index.html", b"abc")
                client.put_object.assert_called_once()
                self.assertEqual(client.put_object.call_args.kwargs["Body"], b"abc")
                self.assertEqual(verify.call_count, 2)

    def test_partial_response_must_cover_the_entire_archived_object(self):
        import story_archive_r2 as r2
        response = BytesIO(b"abc")
        response.status = 206
        response.headers = {"Content-Range": "bytes 0-2/6"}
        with patch.object(r2, "open_archive_request", return_value=response) as fetch:
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                r2.verify_url(r2.ARCHIVE, "index.html", b"abc")
            self.assertEqual(fetch.call_args.args[0].get_header("Range"), "bytes=0-2")

    def test_archive_verification_does_not_reuse_cached_missing_response(self):
        import story_archive_r2 as r2
        responses = [BytesIO(b"abc"), BytesIO(b"abc")]
        for response in responses:
            response.status = 200
        with patch.object(r2, "open_archive_request", side_effect=responses) as fetch:
            r2.verify_url(r2.ARCHIVE, "index.html", b"abc")
            r2.verify_url(r2.ARCHIVE, "index.html", b"abc")
        first, second = [call.args[0].full_url for call in fetch.call_args_list]
        self.assertNotEqual(first, second)
        self.assertIn(archive.digest(b"abc"), first)
        self.assertIn(archive.digest(b"abc"), second)

    def test_catalog_uses_shared_footer_and_links_back_to_main_site(self):
        from bs4 import BeautifulSoup
        import editorial
        import story_archive_r2 as r2
        client = Mock()
        client.get_paginator.return_value.paginate.return_value = []
        with patch.object(r2, 'put') as upload:
            r2.catalog(client)
        files = {call.args[1]: call.args[2] for call in upload.call_args_list}
        page = BeautifulSoup(files['index.html'], 'html.parser')
        expected = BeautifulSoup(editorial.footer(r2.ORIGIN + '/'), 'html.parser')
        self.assertEqual(page.footer, expected.footer)
        styles = [link['href'].lstrip('/') for link in page.select('link[rel="stylesheet"]')]
        self.assertTrue(any(key.endswith('/site.css') for key in styles))
        for key in styles:
            self.assertIn(key, files)

    def test_source_retries_missing_page_with_fresh_url(self):
        import story_archive_r2 as r2
        response = BytesIO(b"abc")
        response.status = 200
        missing = HTTPError("url", 404, "missing", {}, None)
        with patch.object(r2, "sleep") as wait, patch.object(
                r2, "open_archive_request", side_effect=[missing, response]) as fetch:
            r2.verify_source("news/page.html", b"abc")
        wait.assert_called_once_with(10)
        first, second = [call.args[0].full_url for call in fetch.call_args_list]
        self.assertTrue(second.startswith(r2.PRODUCTION_WORKER + "/news/page.html?"))
        self.assertNotEqual(first, second)

    def test_source_stops_on_persistent_missing_file_or_wrong_bytes(self):
        import story_archive_r2 as r2
        with patch.object(r2, "sleep") as wait, patch.object(r2, "verify_url") as verify:
            verify.side_effect = HTTPError("url", 404, "missing", {}, None)
            with self.assertRaisesRegex(RuntimeError, "missing.pdf"):
                r2.verify_source("missing.pdf", b"abc")
            self.assertEqual(wait.call_count, 5)
            verify.side_effect = ValueError("Incorrect bytes")
            with self.assertRaises(ValueError):
                r2.verify_source("file.pdf", b"abc")
            self.assertEqual(wait.call_count, 5)

    def test_verifier_failure_keeps_edition_out_of_catalog(self):
        import story_archive_r2 as r2
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            day = archive.START
            page = root / f"news/{day}/beginner.html"
            page.parent.mkdir(parents=True)
            page.write_text("verified lesson")
            key = page.relative_to(root).as_posix()
            files = {key: b"public"}
            manifest = BytesIO(archive.encoded({"files": {key: archive.digest(page.read_bytes())}}))
            with patch.object(r2, "open_archive_request", return_value=manifest), \
                    patch.object(r2, "public_files", return_value=(files, {"date": day})), \
                    patch.object(r2, "verify_url"), patch.object(r2, "put", side_effect=OSError("offline")) as put:
                with self.assertRaises(OSError):
                    r2.publish(root, day, None)
                self.assertEqual([call.args[1] for call in put.call_args_list], [key])

    def test_no_expiry_of_an_edition_without_verified_private_restore(self):
        from datetime import date, timedelta
        from lesson_retention import RETENTION_DAYS
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            day = archive.START
            record = root / "archive" / "lessons" / f"{day}.json"
            record.parent.mkdir(parents=True)
            record.write_text("{}")
            later = (date.fromisoformat(day) + timedelta(days=RETENTION_DAYS)).isoformat()
            with patch.object(archive, "stage_private", return_value=root / "sample.zip"), \
                    patch.object(b2, "drain", return_value={"status": "pending"}):
                with self.assertRaisesRegex(ValueError, "B2 restore"):
                    archive.protect_expiring(root, later)
            self.assertTrue(record.exists())
