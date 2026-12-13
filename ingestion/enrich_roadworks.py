"""Combine matching roadwork XML and reconstructed geometries into one GeoJSON."""

import argparse
import base64
import gzip
import json
import logging
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from import_roadworks import parse_source, validate_feature

log = logging.getLogger(__name__)


def enrich(xml_path, geojson_path, output_path):
    publication_time, records = parse_source(xml_path)
    with Path(geojson_path).open(encoding="utf-8") as source:
        collection = json.load(source)
    if not isinstance(collection, dict) or collection.get("type") != "FeatureCollection" or not isinstance(collection.get("features"), list) or not collection["features"]:
        raise ValueError("GeoJSON must be a non-empty FeatureCollection")
    if "roadwork_snapshot" in collection:
        raise ValueError("GeoJSON is already enriched")
    for feature in collection["features"]:
        validate_feature(feature, records, check_validity=True)
    with Path(xml_path).open("rb") as source:
        compressed_xml = gzip.compress(source.read(), mtime=0)
    collection["roadwork_snapshot"] = {
        "version": 1,
        "source_name": Path(xml_path).name,
        "source_published_at": publication_time,
        "source_xml_gzip": base64.b64encode(compressed_xml).decode("ascii"),
        "records": [
            {"situation_id": situation, "record_id": record, **data}
            for (situation, record), data in records.items()
        ],
    }
    output_path = Path(output_path)
    created = False
    try:
        with output_path.open("x", encoding="utf-8") as output:
            created = True
            json.dump(collection, output, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (OSError, ValueError, TypeError):
        if created:
            output_path.unlink()
        raise
    log.info("Created enriched GeoJSON with %d records and %d features: %s", len(records), len(collection["features"]), output_path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", required=True, help="DATEX II SituationPublication XML")
    parser.add_argument("--geojson", required=True, help="GeoJSON reconstructed from the same XML")
    parser.add_argument("--output", required=True, help="New enriched GeoJSON file")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [enrich_roadworks] %(levelname)s %(message)s")
    enrich(args.xml, args.geojson, args.output)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ET.ParseError):
        log.exception("Roadwork enrichment failed")
        sys.exit(1)
