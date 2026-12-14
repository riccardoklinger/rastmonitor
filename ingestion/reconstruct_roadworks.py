"""Reconstruct unverified roadwork carriageway candidates from BISSTRA references."""

import argparse
import csv
import heapq
import json
import logging
import math
import sqlite3
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from pyproj import Transformer
from shapely import transform, wkb
from shapely.geometry import mapping
from shapely.ops import substring

from refresh_bisstra import validate_network

log = logging.getLogger(__name__)
NS = {"d": "http://datex2.eu/schema/2/2_0"}
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
TRANSFORMER = Transformer.from_crs(25832, 4326, always_xy=True)
SECTORS, GRAPH, NODES = {}, {}, {}


def decode_gpkg(blob):
    if not blob or blob[:2] != b"GP":
        raise ValueError("Invalid GeoPackage geometry")
    envelope = (blob[3] >> 1) & 7
    sizes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
    if envelope not in sizes or blob[3] & 16:
        raise ValueError("Unsupported or empty GeoPackage geometry")
    return wkb.loads(blob[8 + sizes[envelope]:])


def road_number(value):
    return "".join((value or "").upper().split())


def get_text(element, path):
    return element.findtext(path, namespaces=NS)


def point(element):
    if element is None or element.get(XSI_TYPE, "").split(":")[-1] != "DistanceFromLinearElementReferent":
        raise ValueError("unsupported_endpoint_type")
    start = get_text(element, "d:fromReferent/d:referentIdentifier")
    end = get_text(element, "d:towardsReferent/d:referentIdentifier")
    if not start or not end:
        raise ValueError("missing_referent")
    try:
        offset = float(get_text(element, "d:distanceAlong"))
    except (TypeError, ValueError):
        raise ValueError("invalid_offset") from None
    if not math.isfinite(offset) or offset < 0:
        raise ValueError("invalid_offset")
    return start, end, offset


def load_network(gpkg):
    groups = defaultdict(lambda: defaultdict(list))
    with sqlite3.connect(f"{gpkg.resolve().as_uri()}?mode=ro", uri=True) as db:
        for road, key, axis, length, geom in db.execute(
            "SELECT Str_Kennung, Sk_Kennung, Sk_Achse, Sk_Laenge_m, geom "
            "FROM BFStr_Netz_SK WHERE Str_Klasse_kurz = 'A'"
        ):
            if road and key and len(key) == 16 and axis and geom:
                groups[(road_number(road), key)][axis].append((length, geom))
        nodes = {
            key: (x, y)
            for key, x, y in db.execute(
                "SELECT NP_Kennung, NP_x_utm32N, NP_y_utm32N "
                "FROM BFStr_Netz_NP WHERE NP_x_utm32N IS NOT NULL AND NP_y_utm32N IS NOT NULL"
            )
        }
    sectors = {}
    graph = defaultdict(lambda: defaultdict(list))
    for (road, key), axes in groups.items():
        base = axes.get("Bestandsachse", [])
        if len(base) != 1 or not base[0][0] or base[0][0] <= 0:
            continue
        length = base[0][0]
        a, b = key[:8], key[8:]
        sectors[(road, key)] = (length, axes)
        graph[road][a].append((b, key, length))
        graph[road][b].append((a, key, length))
    return sectors, graph, nodes


def find_sector(road, ref):
    a, b, offset = ref
    direct, reverse = a + b, b + a
    matches = [key for key in (direct, reverse) if (road, key) in SECTORS]
    if len(matches) != 1:
        raise ValueError("sector_not_found_or_ambiguous")
    key = matches[0]
    length = SECTORS[road, key][0]
    if offset > length:
        raise ValueError("offset_exceeds_sector_book_length")
    return key, offset if key == direct else length - offset


@lru_cache(maxsize=20000)
def shortest_middle(road, start, end, excluded_a, excluded_b):
    if start == end:
        return 0.0, (), False
    queue = [(0.0, start, ())]
    best = {start: 0.0}
    ways = {start: 1}
    while queue:
        distance, node, path = heapq.heappop(queue)
        if distance > best[node]:
            continue
        if node == end:
            return distance, path, ways[node] > 1
        for nxt, key, length in GRAPH[road].get(node, []):
            if key in (excluded_a, excluded_b):
                continue
            new = distance + length
            if new < best.get(nxt, math.inf):
                best[nxt] = new
                ways[nxt] = ways[node]
                heapq.heappush(queue, (new, nxt, path + ((key, node, nxt),)))
            elif new == best.get(nxt):
                ways[nxt] += ways[node]
    return math.inf, (), False


def locate(road, from_point, to_point, expected):
    first, first_pos = find_sector(road, from_point)
    last, last_pos = find_sector(road, to_point)
    first_length = SECTORS[road, first][0]
    last_length = SECTORS[road, last][0]
    if first == last:
        if first_pos == last_pos:
            raise ValueError("zero_length")
        parts = [(first, first_pos, last_pos)]
    else:
        options = []
        for first_node, first_end in ((first[:8], 0), (first[8:], first_length)):
            for last_node, last_start in ((last[:8], 0), (last[8:], last_length)):
                mid_length, mid, ambiguous = shortest_middle(road, first_node, last_node, first, last)
                total = abs(first_pos - first_end) + mid_length + abs(last_pos - last_start)
                if math.isfinite(total):
                    options.append((total, first_end, last_start, mid, ambiguous))
        if not options:
            raise ValueError("no_connected_route")
        options.sort(key=lambda x: x[0])
        total, first_end, last_start, middle, ambiguous = options[0]
        if ambiguous or (len(options) > 1 and options[1][0] - total < max(20, total * 0.01)):
            raise ValueError("ambiguous_route")
        parts = [(first, first_pos, first_end)]
        for key, node, _ in middle:
            length = SECTORS[road, key][0]
            parts.append((key, 0 if node == key[:8] else length, length if node == key[:8] else 0))
        parts.append((last, last_start, last_pos))
        parts = [part for part in parts if abs(part[1] - part[2]) > 1e-8]
    length = sum(abs(end - start) for _, start, end in parts)
    if not parts or length == 0:
        raise ValueError("zero_length")
    if expected is not None and abs(length - expected) > max(100, expected * 0.05):
        raise ValueError("reported_length_mismatch")
    return parts, length


def axis_geometry(road, key, axis):
    length, axes = SECTORS[road, key]
    matches = axes.get(axis, [])
    if len(matches) != 1:
        raise ValueError("axis_geometry_missing_or_ambiguous")
    geometry = decode_gpkg(matches[0][1])
    if geometry.geom_type != "LineString" or geometry.is_empty or geometry.length == 0:
        raise ValueError("invalid_axis_geometry")
    first, last = NODES.get(key[:8]), NODES.get(key[8:])
    if first is None or last is None:
        raise ValueError("missing_node_coordinates")
    x1, y1 = geometry.coords[0][:2]
    x2, y2 = geometry.coords[-1][:2]
    forward = math.hypot(x1-first[0], y1-first[1]) + math.hypot(x2-last[0], y2-last[1])
    reverse = math.hypot(x2-first[0], y2-first[1]) + math.hypot(x1-last[0], y1-last[1])
    if abs(forward - reverse) < 1:
        raise ValueError("axis_orientation_ambiguous")
    return geometry, forward < reverse, length


def clipped_geometry(road, key, axis, start, end):
    geom, forward, length = axis_geometry(road, key, axis)
    a, b = start / length, end / length
    if not forward:
        a, b = 1 - a, 1 - b
    clipped = substring(geom, a, b, normalized=True)
    if clipped.geom_type != "LineString" or clipped.is_empty or clipped.length == 0:
        raise ValueError("invalid_clipped_geometry")
    result = transform(clipped, TRANSFORMER.transform, interleaved=False)
    return mapping(result)


def expected_length(group):
    values = set()
    for elem in group.findall(".//d:lengthAffected", NS):
        try:
            value = float(elem.text)
        except (ValueError, TypeError):
            continue
        if math.isfinite(value) and value > 0:
            values.add(value)
    return next(iter(values)) if len(values) == 1 else None


def generate(xml_path, gpkg_path, output_path, report_path):
    global SECTORS, GRAPH, NODES

    gpkg_path = Path(gpkg_path)
    validate_network(gpkg_path)
    SECTORS, GRAPH, NODES = load_network(gpkg_path)
    shortest_middle.cache_clear()
    stats = Counter()
    with open(output_path, "x", encoding="utf-8") as out, open(report_path, "x", newline="", encoding="utf-8") as report:
        writer = csv.writer(report)
        writer.writerow(["situation_id", "record_id", "road", "reason"])
        metadata = {
            "description": "Reconstructed BISSTRA axis candidates; affected carriageway is unverified.",
            "network_source": "Bundesanstalt fuer Strassenwesen (BASt), BISSTRA",
            "network_license": "CC BY 4.0, https://creativecommons.org/licenses/by/4.0/",
            "network_crs": "EPSG:25832 transformed to GeoJSON WGS84",
            "method": "BISSTRA node references; shortest connected same-road sectors; proportional book-length interpolation.",
            "warning": "Candidate axes do not establish which carriageway is affected. Stationing is approximate. Times include future and past events and do not capture all recurrence rules.",
        }
        out.write('{"type":"FeatureCollection","metadata":')
        json.dump(metadata, out, ensure_ascii=False)
        out.write(',"features":[')
        first_feature = True
        situation_id = None
        for event, elem in ET.iterparse(xml_path, events=("start", "end")):
            name = elem.tag.rsplit("}", 1)[-1]
            if event == "start" and name == "situation":
                situation_id = elem.get("id")
            if event != "end":
                continue
            if name == "situationRecord":
                stats["records"] += 1
                record_id = elem.get("id")
                groups = elem.findall("d:groupOfLocations", NS)
                if not groups:
                    writer.writerow([situation_id, record_id, "", "missing_group_of_locations"])
                    stats["unresolved"] += 1
                for group in groups:
                    locations = group.findall(".//d:linearWithinLinearElement", NS)
                    if not locations:
                        writer.writerow([situation_id, record_id, "", "missing_supported_linear_location"])
                        stats["unresolved"] += 1
                    for location in locations:
                        road = road_number(get_text(location, "d:linearElement/d:roadNumber"))
                        try:
                            if not road.startswith("A"):
                                raise ValueError("not_autobahn")
                            from_point = point(location.find("d:fromPoint", NS))
                            to_point = point(location.find("d:toPoint", NS))
                            expected = expected_length(group)
                            parts, estimated = locate(road, from_point, to_point, expected)
                            generated = []
                            for index, (key, start, end) in enumerate(parts):
                                axes = SECTORS[road, key][1]
                                available = [axis for axis in ("Hauptachse", "Nebenachse") if len(axes.get(axis, [])) == 1]
                                if len(available) != 2:
                                    available = ["Bestandsachse"]
                                for axis in available:
                                    geometry = clipped_geometry(road, key, axis, start, end)
                                    generated.append((index, key, axis, geometry))
                            if not generated:
                                raise ValueError("no_geometry")
                        except ValueError as exc:
                            reason = str(exc)
                            stats["unresolved"] += 1
                            stats[f"unresolved:{reason}"] += 1
                            writer.writerow([situation_id, record_id, road, reason])
                            continue
                        stats["resolved"] += 1
                        for index, key, axis, geometry in generated:
                            properties = {
                                "situation_id": situation_id,
                                "record_id": record_id,
                                "record_type": (elem.get(XSI_TYPE) or "").split(":")[-1],
                                "road": road,
                                "road_name": get_text(location, "d:linearElement/d:roadName/d:values/d:value"),
                                "start_time": get_text(elem, "d:validity/d:validityTimeSpecification/d:overallStartTime"),
                                "end_time": get_text(elem, "d:validity/d:validityTimeSpecification/d:overallEndTime"),
                                "validity_status": get_text(elem, "d:validity/d:validityStatus"),
                                "roadworks_id": get_text(elem, "d:roadworksExtension/d:roadworksExtended/d:roadworksIdentifier"),
                                "reported_length_m": expected,
                                "estimated_length_m": round(estimated, 2),
                                "length_check": "matches_reported_length" if expected is not None else "reported_length_unavailable",
                                "sector": key,
                                "part": index + 1,
                                "parts": len(parts),
                                "axis": axis,
                                "carriageway_status": "unverified_candidate" if axis != "Bestandsachse" else "centreline_fallback",
                            }
                            feature = {"type": "Feature", "properties": properties, "geometry": geometry}
                            if not first_feature:
                                out.write(",")
                            json.dump(feature, out, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                            first_feature = False
                            stats["features"] += 1
                            stats[f"axis:{axis}"] += 1
                elem.clear()
            elif name == "situation":
                elem.clear()
                situation_id = None
        out.write("]}\n")
    if stats["unresolved"]:
        log.warning("Could not reconstruct %d locations; details: %s", stats["unresolved"], report_path)
    log.info("Reconstruction statistics: %s", json.dumps(stats, sort_keys=True))
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", required=True)
    parser.add_argument("--gpkg", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [reconstruct_roadworks] %(levelname)s %(message)s")
    try:
        generate(args.xml, args.gpkg, args.output, args.report)
    except (OSError, sqlite3.Error, ValueError, ET.ParseError):
        log.exception("Roadwork geometry reconstruction failed")
        sys.exit(1)
