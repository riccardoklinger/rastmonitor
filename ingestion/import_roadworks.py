"""Import an enriched roadworks GeoJSON or a matching XML and GeoJSON snapshot."""

import argparse
import base64
import binascii
import gzip
import hashlib
import io
import json
import logging
import math
import re
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

from psycopg2.extras import Json, execute_values

from db import get_connection
from roadwork_validity import NS, UnsupportedValidity, compile_validity

log = logging.getLogger(__name__)
TAG = f"{{{NS}}}"


def parse_driver_details(element):
    details = {}
    comment_keys = {"roadworksName": "public_name", "roadworksType": "public_type"}
    for comment in element.findall(TAG + "generalPublicComment"):
        kind = comment.findtext(f"{TAG}commentExtension/{TAG}commentExtended/{TAG}commentType2")
        key = comment_keys.get(kind)
        if not key:
            continue
        values = comment.findall(f"{TAG}comment/{TAG}values/{TAG}value")
        values = [value for value in values if value.text and value.text.strip()]
        if not values:
            continue
        value = next((value for value in values if value.get("lang") == "de"), values[0])
        language = value.get("lang")
        if key in details:
            details[key] += "\n" + value.text.strip()
            if details[f"{key}_language"] != language:
                details[f"{key}_language"] = None
        else:
            details[key] = value.text.strip()
            details[f"{key}_language"] = language

    fields = {
        "restricted_lanes": f"{TAG}impact/{TAG}numberOfLanesRestricted",
        "original_lanes": f"{TAG}impact/{TAG}originalNumberOfLanes",
    }
    for key, path in fields.items():
        value = element.findtext(path)
        if value is not None and value.strip():
            value = value.strip()
            if not re.fullmatch(r"[+-]?[0-9]+", value) or not 0 <= int(value) <= 2147483647:
                raise ValueError(f"Invalid {key}: {value}")
            details[key] = int(value)
    speed = element.findtext(f"{TAG}operatorActionExtension/{TAG}operatorActionExtended/{TAG}mainSpeedLimit")
    if speed is not None and speed.strip():
        try:
            speed = float(speed)
        except ValueError as exc:
            raise ValueError(f"Invalid main_speed_limit: {speed}") from exc
        if not math.isfinite(speed) or speed < 0:
            raise ValueError(f"Invalid main_speed_limit: {speed}")
        details["main_speed_limit"] = speed
    return details


def parse_source(path):
    records = {}
    situation = None
    publication_time = None
    publication_type = None
    for event, element in ET.iterparse(path, events=("start", "end")):
        if event == "start" and element.tag == TAG + "payloadPublication":
            publication_type = element.get("{http://www.w3.org/2001/XMLSchema-instance}type", "").split(":")[-1]
        elif event == "start" and element.tag == TAG + "situation":
            situation = element.get("id")
        elif event == "end" and element.tag == TAG + "publicationTime":
            publication_time = element.text
        elif event == "end" and element.tag == TAG + "situationRecord":
            record_id = element.get("id")
            if not situation or not record_id:
                raise ValueError("A situation or record is missing its identifier")
            key = (situation, record_id)
            if key in records:
                raise ValueError(f"Duplicate situation/record identifier: {key}")
            try:
                records[key] = {
                    "validity": compile_validity(element.find(TAG + "validity")),
                    "details": parse_driver_details(element),
                }
            except UnsupportedValidity as exc:
                raise UnsupportedValidity(f"Cannot import {key}: {exc}") from exc
            element.clear()
        elif event == "end" and element.tag == TAG + "situation":
            element.clear()
            situation = None
    if publication_type != "SituationPublication" or not publication_time or not records:
        raise ValueError("Input is not a populated DATEX II SituationPublication")
    return publication_time, records


def file_hash(*paths):
    digest = hashlib.sha256()
    for path in paths:
        digest.update(b"\0")
        with Path(path).open("rb") as source:
            while block := source.read(1024 * 1024):
                digest.update(block)
    return digest.hexdigest()


def round_geometry(geometry):
    """Round WGS 84 coordinates to six decimals without accepting collapsed lines."""
    coordinates = geometry.get("coordinates")
    if geometry.get("type") != "LineString" or not isinstance(coordinates, list) or len(coordinates) < 2:
        raise ValueError("Roadwork geometry must be a LineString with at least two positions")
    rounded = []
    for position in coordinates:
        if not isinstance(position, list) or len(position) != 2 or any(
            isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
            for value in position
        ):
            raise ValueError("Roadwork positions must contain two finite coordinates")
        if not -180 <= position[0] <= 180 or not -90 <= position[1] <= 90:
            raise ValueError("Roadwork position is outside WGS 84 bounds")
        rounded.append([round(value, 6) for value in position])
    if len({tuple(position) for position in rounded}) < 2:
        raise ValueError("Roadwork line collapses at six-decimal precision")
    return {"type": "LineString", "coordinates": rounded}


def load_enriched_snapshot(collection):
    snapshot = collection.get("roadwork_snapshot")
    if not isinstance(snapshot, dict) or snapshot.get("version") != 1:
        raise ValueError("GeoJSON is not an enriched roadworks snapshot; provide matching XML or enrich it first")
    name = snapshot.get("source_name")
    encoded = snapshot.get("source_xml_gzip")
    entries = snapshot.get("records")
    if not isinstance(name, str) or not name or not isinstance(encoded, str) or not isinstance(entries, list):
        raise ValueError("Invalid enriched roadworks snapshot metadata")
    try:
        compressed_xml = base64.b64decode(encoded, validate=True)
        source_xml = gzip.decompress(compressed_xml)
    except (binascii.Error, ValueError, OSError, EOFError, zlib.error) as exc:
        raise ValueError("Invalid compressed XML in enriched roadworks snapshot") from exc
    publication_time, source_records = parse_source(io.BytesIO(source_xml))
    if snapshot.get("source_published_at") != publication_time:
        raise ValueError("Enriched publication time does not match the source XML")
    records = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Invalid enriched roadwork record")
        situation = entry.get("situation_id")
        record = entry.get("record_id")
        if not isinstance(situation, str) or not situation or not isinstance(record, str) or not record:
            raise ValueError("Invalid enriched roadwork record identifier")
        key = (situation, record)
        if key in records:
            raise ValueError(f"Duplicate enriched roadwork record: {key}")
        records[key] = {"validity": entry.get("validity"), "details": entry.get("details")}
    if records != source_records:
        raise ValueError("Enriched roadwork records do not match the source XML")
    return name, publication_time, records, compressed_xml


def validate_feature(feature, records, check_validity=False):
    if not isinstance(feature, dict) or feature.get("type") != "Feature":
        raise ValueError("Invalid roadwork feature")
    properties = feature.get("properties")
    geometry = feature.get("geometry")
    if not isinstance(properties, dict) or not isinstance(geometry, dict):
        raise ValueError("Invalid roadwork feature properties or geometry")
    key = (properties.get("situation_id"), properties.get("record_id"))
    if not all(isinstance(value, str) and value for value in key) or key not in records:
        raise ValueError(f"GeoJSON record is missing from source XML: {key}")
    if check_validity:
        validity = records[key]["validity"]
        for field, source_field in (("validity_status", "status"), ("start_time", "start"), ("end_time", "end")):
            if field in properties and properties[field] != validity.get(source_field):
                raise ValueError(f"GeoJSON {field} does not match source XML for {key}")
    try:
        geometry = round_geometry(geometry)
    except ValueError as exc:
        raise ValueError(f"Invalid roadwork feature geometry for {key}: {exc}") from exc
    return key, properties, geometry


def import_snapshot(conn, xml_path, geojson_path):
    with Path(geojson_path).open(encoding="utf-8") as source:
        collection = json.load(source)
    if not isinstance(collection, dict) or collection.get("type") != "FeatureCollection" or not isinstance(collection.get("features"), list) or not collection["features"]:
        raise ValueError("GeoJSON must be a non-empty FeatureCollection")
    if xml_path is None:
        source_name, publication_time, records, compressed_xml = load_enriched_snapshot(collection)
        fingerprint = file_hash(geojson_path)
    else:
        publication_time, records = parse_source(xml_path)
        source_name = Path(xml_path).name
        fingerprint = file_hash(xml_path, geojson_path)
        with Path(xml_path).open("rb") as source:
            compressed_xml = gzip.compress(source.read())

    with conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                INSERT INTO roadwork_snapshots
                    (source_name, source_published_at, source_sha256, source_xml_gzip)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (source_sha256) DO NOTHING RETURNING id
            """, (source_name, publication_time, fingerprint, compressed_xml))
            result = cursor.fetchone()
            if result is None:
                cursor.execute("SELECT id FROM roadwork_snapshots WHERE source_sha256 = %s", (fingerprint,))
                snapshot_id = cursor.fetchone()[0]
                updated = execute_values(cursor, """
                    UPDATE roadwork_records AS r SET details = v.details
                    FROM (VALUES %s) AS v(snapshot_id, situation_id, record_id, details)
                    WHERE r.snapshot_id = v.snapshot_id AND r.situation_id = v.situation_id AND r.record_id = v.record_id
                    RETURNING r.record_id
                """, [(snapshot_id, situation, record, Json(data["details"]))
                      for (situation, record), data in records.items()],
                    template="(%s,%s,%s,%s::jsonb)", page_size=500, fetch=True)
                if len(updated) != len(records):
                    raise ValueError("Existing snapshot records do not match the source XML")
                log.info("The XML and GeoJSON have already been imported; refreshed %d records", len(updated))
                return False
            snapshot_id = result[0]
            execute_values(
                cursor,
                "INSERT INTO roadwork_records (snapshot_id, situation_id, record_id, validity, details) VALUES %s",
                [(snapshot_id, situation, record, Json(data["validity"]), Json(data["details"]))
                 for (situation, record), data in records.items()],
                page_size=500,
            )
            batch = []
            count = 0
            for feature in collection["features"]:
                key, properties, geometry = validate_feature(feature, records, check_validity=xml_path is None)
                batch.append((snapshot_id, *key, Json(properties), json.dumps(geometry, allow_nan=False)))
                if len(batch) == 500:
                    _insert_features(cursor, batch)
                    count += len(batch)
                    batch.clear()
            if batch:
                _insert_features(cursor, batch)
                count += len(batch)
            log.info("Imported %d source records and %d roadwork line features", len(records), count)
    return True


def _insert_features(cursor, batch):
    execute_values(cursor, """
        INSERT INTO roadwork_features (snapshot_id, situation_id, record_id, properties, geom)
        SELECT v.snapshot_id, v.situation_id, v.record_id, v.properties,
               ST_SetSRID(ST_GeomFromGeoJSON(v.geometry), 4326)
        FROM (VALUES %s) AS v(snapshot_id, situation_id, record_id, properties, geometry)
    """, batch, template="(%s,%s,%s,%s::jsonb,%s::text)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", help="DATEX II XML matching an unenriched GeoJSON")
    parser.add_argument("--geojson", required=True, help="Enriched GeoJSON, or GeoJSON reconstructed from --xml")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [import_roadworks] %(levelname)s %(message)s")
    conn = get_connection()
    try:
        import_snapshot(conn, args.xml, args.geojson)
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ET.ParseError):
        log.exception("Roadwork import failed; the previous snapshot was not replaced")
        sys.exit(1)
