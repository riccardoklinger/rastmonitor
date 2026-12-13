import io
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from refresh_bisstra import refresh


class Response:
    def __init__(self, content):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        pass

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size):
        yield self.content


def geopackage(path, srs=25832):
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE gpkg_geometry_columns (table_name TEXT, srs_id INTEGER);
            CREATE TABLE BFStr_Netz_SK (
                geom BLOB, Sk_Kennung TEXT, Str_Kennung TEXT, Str_Klasse_kurz TEXT,
                Sk_Laenge_m INTEGER, Sk_Achse TEXT
            );
            CREATE TABLE BFStr_Netz_NP (NP_Kennung TEXT, NP_x_utm32N REAL, NP_y_utm32N REAL);
            INSERT INTO BFStr_Netz_SK VALUES (X'01', 'a', 'A1', 'A', 1, 'Bestandsachse');
            INSERT INTO BFStr_Netz_NP VALUES ('a', 1, 2);
        """)
        db.executemany("INSERT INTO gpkg_geometry_columns VALUES (?, ?)", [
            ("BFStr_Netz_SK", srs), ("BFStr_Netz_NP", srs),
        ])
    return Path(path).read_bytes()


def archive(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zipped:
        for name, content in entries:
            zipped.writestr(name, content)
    return buffer.getvalue()


class BisstraRefreshTest(unittest.TestCase):
    def test_valid_archive_replaces_network(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            content = geopackage(root / "source.gpkg")
            destination = root / "network.gpkg"
            destination.write_bytes(b"old")
            with patch("refresh_bisstra.requests.get", return_value=Response(archive([
                ("Daten-BISStra/BFStr_Netz_v2026q2.gpkg", content),
            ]))):
                refresh(destination)
            self.assertEqual(destination.read_bytes(), content)

    def test_invalid_archive_preserves_existing_network(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old = root / "network.gpkg"
            old.write_bytes(b"original")
            invalid = geopackage(root / "source.gpkg", srs=4326)
            cases = [
                archive([("BFStr_Netz_v2026q2.gpkg", invalid)]),
                archive([("BFStr_Netz_v1.gpkg", invalid), ("BFStr_Netz_v2.gpkg", invalid)]),
                b"not a zip",
            ]
            for content in cases:
                with self.subTest(content=content[:20]), patch("refresh_bisstra.requests.get", return_value=Response(content)):
                    with self.assertRaises((ValueError, zipfile.BadZipFile)):
                        refresh(old)
                    self.assertEqual(old.read_bytes(), b"original")


if __name__ == "__main__":
    unittest.main()
