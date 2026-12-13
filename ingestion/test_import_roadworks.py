import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from enrich_roadworks import enrich
from import_roadworks import load_enriched_snapshot, parse_driver_details, round_geometry, validate_feature
from roadwork_validity import NS


class RoadworkDetailsTest(unittest.TestCase):
    def test_extracts_public_text_and_reported_restrictions(self):
        source = ElementTree.fromstring(f"""
          <situationRecord xmlns="{NS}">
            <impact><numberOfLanesRestricted>0</numberOfLanesRestricted><originalNumberOfLanes>+2</originalNumberOfLanes></impact>
            <generalPublicComment>
              <comment><values><value lang="en">Road works</value><value lang="de">Fahrbahnsanierung</value></values></comment>
              <commentExtension><commentExtended><commentType2>roadworksName</commentType2></commentExtended></commentExtension>
            </generalPublicComment>
            <generalPublicComment>
              <comment><values><value lang="de">Deckenerneuerung</value></values></comment>
              <commentExtension><commentExtended><commentType2>roadworksType</commentType2></commentExtended></commentExtension>
            </generalPublicComment>
            <operatorActionExtension><operatorActionExtended><mainSpeedLimit>80.5</mainSpeedLimit></operatorActionExtended></operatorActionExtension>
          </situationRecord>
        """)
        self.assertEqual(parse_driver_details(source), {
            "public_name": "Fahrbahnsanierung", "public_name_language": "de",
            "public_type": "Deckenerneuerung", "public_type_language": "de",
            "restricted_lanes": 0, "original_lanes": 2, "main_speed_limit": 80.5,
        })

    def test_missing_and_invalid_fields(self):
        self.assertEqual(parse_driver_details(ElementTree.fromstring(f'<record xmlns="{NS}" />')), {})
        source = ElementTree.fromstring(f'<record xmlns="{NS}"><impact><numberOfLanesRestricted>-1</numberOfLanesRestricted></impact></record>')
        with self.assertRaisesRegex(ValueError, "restricted_lanes"):
            parse_driver_details(source)

    def test_multiple_public_comments_are_preserved(self):
        source = ElementTree.fromstring(f"""
          <record xmlns="{NS}">
            <generalPublicComment><comment><values><value lang="de">Erste</value></values></comment>
              <commentExtension><commentExtended><commentType2>roadworksType</commentType2></commentExtended></commentExtension>
            </generalPublicComment>
            <generalPublicComment><comment><values><value lang="de">Zweite</value></values></comment>
              <commentExtension><commentExtended><commentType2>roadworksType</commentType2></commentExtended></commentExtension>
            </generalPublicComment>
          </record>
        """)
        self.assertEqual(parse_driver_details(source)["public_type"], "Erste\nZweite")


class RoadworkGeometryTest(unittest.TestCase):
    def test_rounds_positions_to_six_decimals(self):
        geometry = {
            "type": "LineString",
            "coordinates": [[7.25060573125, 52.401340837], [7.250607384, 52.401342121]],
        }
        self.assertEqual(round_geometry(geometry)["coordinates"], [[7.250606, 52.401341], [7.250607, 52.401342]])
        self.assertEqual(geometry["coordinates"][0][0], 7.25060573125)

    def test_rejects_line_collapsed_by_rounding(self):
        with self.assertRaisesRegex(ValueError, "collapses"):
            round_geometry({"type": "LineString", "coordinates": [[7.0, 52.0], [7.0000001, 52.0]]})

    def test_rejects_non_finite_or_invalid_positions(self):
        for position in ([float("nan"), 52], [181, 52], [7, 52, 1], [True, 52]):
            with self.subTest(position=position), self.assertRaises(ValueError):
                round_geometry({"type": "LineString", "coordinates": [[7, 52], position]})


class EnrichedRoadworkTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        self.xml = root / "source.xml"
        self.geojson = root / "source.geojson"
        self.output = root / "enriched.geojson"
        self.xml.write_text(f"""
          <payloadPublication xmlns="{NS}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
                              xsi:type="SituationPublication">
            <publicationTime>2026-12-13T12:00:00+01:00</publicationTime>
            <situation id="s1"><situationRecord id="r1">
              <validity><validityStatus>active</validityStatus></validity>
              <impact><numberOfLanesRestricted>1</numberOfLanesRestricted></impact>
            </situationRecord></situation>
          </payloadPublication>
        """, encoding="utf-8")
        self.collection = {
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "properties": {"situation_id": "s1", "record_id": "r1", "validity_status": "active"},
                "geometry": {"type": "LineString", "coordinates": [[7, 52], [7.1, 52.1]]},
            }],
        }
        self.geojson.write_text(json.dumps(self.collection), encoding="utf-8")

    def test_enriched_file_contains_records_and_archived_source(self):
        enrich(self.xml, self.geojson, self.output)
        self.xml.unlink()
        collection = json.loads(self.output.read_text(encoding="utf-8"))
        name, published, records, compressed_xml = load_enriched_snapshot(collection)
        self.assertEqual(name, "source.xml")
        self.assertEqual(published, "2026-12-13T12:00:00+01:00")
        self.assertEqual(records[("s1", "r1")]["details"]["restricted_lanes"], 1)
        self.assertTrue(compressed_xml.startswith(b"\x1f\x8b"))
        validate_feature(collection["features"][0], records, check_validity=True)

    def test_rejects_mismatched_validity_and_tampered_records(self):
        self.collection["features"][0]["properties"]["validity_status"] = "suspended"
        self.geojson.write_text(json.dumps(self.collection), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "validity_status"):
            enrich(self.xml, self.geojson, self.output)
        self.assertFalse(self.output.exists())

        self.collection["features"][0]["properties"]["validity_status"] = "active"
        self.geojson.write_text(json.dumps(self.collection), encoding="utf-8")
        enrich(self.xml, self.geojson, self.output)
        collection = json.loads(self.output.read_text(encoding="utf-8"))
        collection["roadwork_snapshot"]["records"][0]["details"]["restricted_lanes"] = 2
        with self.assertRaisesRegex(ValueError, "do not match"):
            load_enriched_snapshot(collection)

    def test_plain_geojson_is_not_a_standalone_snapshot(self):
        with self.assertRaisesRegex(ValueError, "not an enriched"):
            load_enriched_snapshot(self.collection)


if __name__ == "__main__":
    unittest.main()
