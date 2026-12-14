"""Fetch and import a complete Mobilithek roadwork publication."""

import csv
import logging
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import psycopg2
import requests
from requests_pkcs12 import get

from db import get_connection
from import_roadworks import parse_source

log = logging.getLogger(__name__)
MAX_XML_BYTES = 500 * 1024 * 1024
SCRIPTS = Path(__file__).resolve().parent


def fetch_xml(endpoint, certificate, password, destination):
    with get(
        endpoint,
        pkcs12_filename=certificate,
        pkcs12_password=password,
        timeout=(15, 120),
        stream=True,
        allow_redirects=False,
    ) as response:
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError(f"Unexpected roadwork subscription HTTP status: {response.status_code}")
        size = 0
        with Path(destination).open("xb") as target:
            for block in response.iter_content(chunk_size=1024 * 1024):
                size += len(block)
                if size > MAX_XML_BYTES:
                    raise ValueError("Roadwork publication exceeds the download size limit")
                target.write(block)
    if not size:
        raise ValueError("Roadwork subscription returned an empty publication")
    log.info("Downloaded roadwork publication (%d bytes)", size)


def _report_unresolved(report):
    with Path(report).open(encoding="utf-8", newline="") as source:
        rows = csv.DictReader(source)
        count = 0
        for row in rows:
            count += 1
            if count <= 10:
                log.warning("Unresolved roadwork %s / %s: %s", row["situation_id"], row["record_id"], row["reason"])
        if count > 10:
            log.warning("%d further unresolved roadwork locations", count - 10)


def run(endpoint, certificate, password, network, conn):
    network = Path(network)
    if not network.is_file():
        raise ValueError(f"BISSTRA network does not exist: {network}")
    conn.autocommit = True
    with conn.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(hashtext('roadworks-subscription-job'))")
        if not cursor.fetchone()[0]:
            log.warning("Another roadwork subscription job is already running")
            return False
    try:
        with tempfile.TemporaryDirectory(prefix="roadworks-") as directory:
            root = Path(directory)
            xml = root / "publication.xml"
            geojson = root / "candidates.geojson"
            enriched = root / "enriched.geojson"
            report = root / "unresolved.csv"
            fetch_xml(endpoint, certificate, password, xml)
            publication_time, records = parse_source(xml)
            published = datetime.fromisoformat(publication_time.replace("Z", "+00:00"))
            if published.utcoffset() is None:
                raise ValueError("Source publication time has no timezone")
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT source_published_at FROM roadwork_snapshots
                    ORDER BY imported_at DESC, id DESC LIMIT 1
                """)
                latest = cursor.fetchone()
            if latest and published < latest[0]:
                raise ValueError("Roadwork subscription returned an older publication")
            log.info("Processing publication %s with %d records", publication_time, len(records))
            del records
            subprocess.run([
                sys.executable, str(SCRIPTS / "reconstruct_roadworks.py"),
                "--xml", str(xml), "--gpkg", str(network), "--output", str(geojson),
                "--report", str(report),
            ], check=True)
            _report_unresolved(report)
            subprocess.run([
                sys.executable, str(SCRIPTS / "enrich_roadworks.py"),
                "--xml", str(xml), "--geojson", str(geojson), "--output", str(enriched),
            ], check=True)
            subprocess.run([
                sys.executable, str(SCRIPTS / "import_roadworks.py"),
                "--geojson", str(enriched),
            ], check=True)
            log.info("Roadwork subscription update completed")
            return True
    finally:
        with conn.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(hashtext('roadworks-subscription-job'))")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [fetch_roadworks] %(levelname)s %(message)s")
    endpoint = os.environ.get("ROADWORKS_ENDPOINT")
    if not endpoint:
        raise ValueError("ROADWORKS_ENDPOINT is not configured")
    certificate = os.environ["CERT_FILE"]
    password = os.environ.get("P12_PASSWORD", "")
    network = os.environ["BISSTRA_GPKG"]
    conn = get_connection()
    try:
        run(endpoint, certificate, password, network, conn)
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        main()
    except (OSError, psycopg2.Error, requests.RequestException, subprocess.CalledProcessError, ValueError, ET.ParseError):
        log.exception("Roadwork subscription update failed; the previous snapshot was not replaced")
        sys.exit(1)
