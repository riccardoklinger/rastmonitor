"""Download and atomically replace the BISSTRA reference network."""

import logging
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

import requests

log = logging.getLogger(__name__)
URL = "https://www.bast.de/SharedDocs/Daten-TB/Daten-BISStra.zip?__blob=publicationFile&v=8"
MAX_ARCHIVE_BYTES = 500 * 1024 * 1024
MAX_GEOPACKAGE_BYTES = 2 * 1024 * 1024 * 1024
NETWORK_NAME = re.compile(r"BFStr_Netz_v[^/\\]+\.gpkg", re.IGNORECASE)


def validate_network(path):
    with sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True) as db:
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("BISSTRA GeoPackage failed SQLite integrity check")
        for layer in ("BFStr_Netz_SK", "BFStr_Netz_NP"):
            metadata = db.execute(
                "SELECT srs_id FROM gpkg_geometry_columns WHERE table_name = ?", (layer,)
            ).fetchone()
            if metadata != (25832,):
                raise ValueError(f"{layer} is missing or does not use EPSG:25832")
        for table, columns in (
            ("BFStr_Netz_SK", {"geom", "Sk_Kennung", "Str_Kennung", "Str_Klasse_kurz", "Sk_Laenge_m", "Sk_Achse"}),
            ("BFStr_Netz_NP", {"NP_Kennung", "NP_x_utm32N", "NP_y_utm32N"}),
        ):
            actual = {row[1] for row in db.execute(f'PRAGMA table_info("{table}")')}
            if not columns <= actual:
                raise ValueError(f"{table} lacks required columns: {sorted(columns - actual)}")
            if not db.execute(f'SELECT 1 FROM "{table}" LIMIT 1').fetchone():
                raise ValueError(f"{table} is empty")


def refresh(destination, url=URL):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".bisstra-", dir=destination.parent) as temp:
        temp = Path(temp)
        archive = temp / "network.zip"
        size = 0
        with requests.get(url, stream=True, timeout=(15, 120)) as response:
            response.raise_for_status()
            with archive.open("wb") as target:
                for block in response.iter_content(chunk_size=1024 * 1024):
                    size += len(block)
                    if size > MAX_ARCHIVE_BYTES:
                        raise ValueError("BISSTRA archive exceeds the download size limit")
                    target.write(block)
        with zipfile.ZipFile(archive) as source:
            members = [
                member for member in source.infolist()
                if not member.is_dir() and NETWORK_NAME.fullmatch(Path(member.filename).name)
            ]
            if len(members) != 1:
                raise ValueError(f"Expected exactly one BISSTRA GeoPackage, found {len(members)}")
            member = members[0]
            if member.file_size > MAX_GEOPACKAGE_BYTES:
                raise ValueError("BISSTRA GeoPackage exceeds the extracted size limit")
            candidate = temp / "network.gpkg"
            with source.open(member) as compressed, candidate.open("wb") as output:
                shutil.copyfileobj(compressed, output)
        validate_network(candidate)
        os.replace(candidate, destination)
    log.info("BISSTRA network updated: %s", destination)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [refresh_bisstra] %(levelname)s %(message)s")
    destination = os.environ.get("BISSTRA_GPKG")
    if not destination:
        raise ValueError("BISSTRA_GPKG is not configured")
    refresh(destination)


if __name__ == "__main__":
    try:
        main()
    except (OSError, sqlite3.Error, requests.RequestException, ValueError, zipfile.BadZipFile):
        log.exception("BISSTRA refresh failed; the existing network was not replaced")
        sys.exit(1)
