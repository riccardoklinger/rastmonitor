import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from fetch_roadworks import fetch_xml, run


class Response:
    def __init__(self, chunks, status=200):
        self.chunks = chunks
        self.status_code = status

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size):
        yield from self.chunks


class RoadworkFetchTest(unittest.TestCase):
    def test_fetch_streams_and_rejects_unexpected_responses(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "publication.xml"
            with patch("fetch_roadworks.get", return_value=Response([b"abc", b"def"])) as request:
                fetch_xml("https://example.test", "client.p12", "password", target)
            self.assertEqual(target.read_bytes(), b"abcdef")
            self.assertFalse(request.call_args.kwargs["allow_redirects"])
            with patch("fetch_roadworks.get", return_value=Response([], status=302)):
                with self.assertRaisesRegex(ValueError, "302"):
                    fetch_xml("https://example.test", "client.p12", "password", Path(directory) / "redirect")
            with patch("fetch_roadworks.get", return_value=Response([b"12345"])), patch("fetch_roadworks.MAX_XML_BYTES", 4):
                with self.assertRaisesRegex(ValueError, "size limit"):
                    fetch_xml("https://example.test", "client.p12", "password", Path(directory) / "large")

    def test_processes_full_snapshot_and_rejects_older_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            network = Path(directory) / "network.gpkg"
            network.touch()
            conn = MagicMock()
            cursor = conn.cursor.return_value.__enter__.return_value
            cursor.fetchone.side_effect = [(True,), (datetime(2026, 12, 13, tzinfo=timezone.utc),)]
            with patch("fetch_roadworks.fetch_xml"), patch(
                "fetch_roadworks.parse_source", return_value=("2026-12-14T12:00:00+00:00", {"r": {}})
            ), patch("fetch_roadworks._report_unresolved"), patch("fetch_roadworks.subprocess.run") as process:
                self.assertTrue(run("https://example.test", "client.p12", "password", network, conn))
            self.assertEqual(process.call_count, 3)
            self.assertEqual(
                [Path(call.args[0][1]).name for call in process.call_args_list],
                ["reconstruct_roadworks.py", "enrich_roadworks.py", "import_roadworks.py"],
            )
            self.assertTrue(all(call.kwargs["check"] for call in process.call_args_list))
            self.assertIn("pg_advisory_unlock", cursor.execute.call_args.args[0])

            cursor.fetchone.side_effect = [(True,), (datetime(2026, 12, 15, tzinfo=timezone.utc),)]
            with patch("fetch_roadworks.fetch_xml"), patch(
                "fetch_roadworks.parse_source", return_value=("2026-12-14T12:00:00+00:00", {"r": {}})
            ), patch("fetch_roadworks.subprocess.run") as process:
                with self.assertRaisesRegex(ValueError, "older publication"):
                    run("https://example.test", "client.p12", "password", network, conn)
            process.assert_not_called()
            self.assertIn("pg_advisory_unlock", cursor.execute.call_args.args[0])

    def test_overlapping_run_does_not_fetch(self):
        with tempfile.TemporaryDirectory() as directory:
            network = Path(directory) / "network.gpkg"
            network.touch()
            conn = MagicMock()
            conn.cursor.return_value.__enter__.return_value.fetchone.return_value = (False,)
            with patch("fetch_roadworks.fetch_xml") as fetch:
                self.assertFalse(run("https://example.test", "client.p12", "password", network, conn))
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
