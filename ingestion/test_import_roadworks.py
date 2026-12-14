import json
import os
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

import psycopg2

from enrich_roadworks import enrich
from import_roadworks import build_versions, import_snapshot, load_enriched_snapshot, parse_driver_details, round_geometry, validate_feature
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

    def test_record_version_changes_only_for_changed_content(self):
        records = {("s1", "r1"): {"validity": {"status": "active"}, "details": {}}}
        first = self.collection["features"][0]
        second = json.loads(json.dumps(first))
        second["geometry"]["coordinates"] = [[7.1, 52.1], [7.2, 52.2]]
        collection = {"features": [first, second]}
        original = build_versions(collection, records, check_validity=True)[0][0]
        collection["features"].reverse()
        self.assertEqual(original, build_versions(collection, records, check_validity=True)[0][0])
        records[("s1", "r1")]["details"]["restricted_lanes"] = 1
        self.assertNotEqual(original, build_versions(collection, records, check_validity=True)[0][0])
        records[("s1", "r1")]["details"].clear()
        second["geometry"]["coordinates"][1][0] = 7.3
        self.assertNotEqual(original, build_versions(collection, records, check_validity=True)[0][0])


@unittest.skipUnless(os.environ.get("ROADWORKS_TEST_DSN"), "ROADWORKS_TEST_DSN is not configured")
class RoadworkVersionDatabaseTest(unittest.TestCase):
    def setUp(self):
        self.conn = psycopg2.connect(os.environ["ROADWORKS_TEST_DSN"])
        self.addCleanup(self.conn.close)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        with self.conn.cursor() as cursor:
            cursor.execute("""CREATE TEMP TABLE roadwork_snapshots (
                id bigserial PRIMARY KEY, source_name text, source_published_at timestamptz,
                imported_at timestamptz DEFAULT now(), source_sha256 text UNIQUE, source_xml_gzip bytea)""")
            cursor.execute("""CREATE TEMP TABLE roadwork_records (
                snapshot_id bigint, situation_id text, record_id text, validity jsonb, details jsonb)""")
            cursor.execute("""CREATE TEMP TABLE roadwork_features (
                id bigserial PRIMARY KEY, snapshot_id bigint, situation_id text, record_id text,
                properties jsonb, geom geometry(LineString,4326))""")
            cursor.execute("""CREATE TEMP TABLE roadwork_record_versions (
                id bigserial PRIMARY KEY, content_sha256 text UNIQUE, situation_id text, record_id text,
                validity jsonb, details jsonb)""")
            cursor.execute("""CREATE TEMP TABLE roadwork_feature_versions (
                id bigserial PRIMARY KEY, record_version_id bigint REFERENCES roadwork_record_versions(id) ON DELETE CASCADE,
                properties jsonb, geom geometry(LineString,4326))""")
            cursor.execute("""CREATE TEMP TABLE roadwork_snapshot_versions (
                snapshot_id bigint REFERENCES roadwork_snapshots(id) ON DELETE CASCADE,
                record_version_id bigint REFERENCES roadwork_record_versions(id),
                PRIMARY KEY(snapshot_id,record_version_id))""")
            migration = (Path(__file__).parent.parent / "db/migrate_add_roadworks.sql").read_text(encoding="utf-8")
            views = migration.split("CREATE OR REPLACE VIEW v_roadworks_latest AS", 1)[1]
            cursor.execute("CREATE TEMP VIEW v_roadworks_latest AS" + views.replace(
                "CREATE OR REPLACE VIEW v_roadworks_current AS",
                "CREATE TEMP VIEW v_roadworks_current AS",
            ))

    def snapshot(self, name, publication, records):
        root = Path(self.directory.name)
        xml = root / f"{name}.xml"
        geojson = root / f"{name}.geojson"
        elements = "".join(
            f'<situation id="{record}"><situationRecord id="{record}">'
            f'<validity><validityStatus>active</validityStatus></validity>'
            f'<operatorActionExtension><operatorActionExtended><mainSpeedLimit>{speed}</mainSpeedLimit>'
            f'</operatorActionExtended></operatorActionExtension></situationRecord></situation>'
            for record, speed in records.items()
        )
        xml.write_text(
            f'<payloadPublication xmlns="{NS}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            f'xsi:type="SituationPublication"><publicationTime>{publication}</publicationTime>{elements}</payloadPublication>',
            encoding="utf-8",
        )
        features = [{
            "type": "Feature",
            "properties": {"situation_id": record, "record_id": record, "validity_status": "active"},
            "geometry": {"type": "LineString", "coordinates": [[7, 52], [7.1, 52.1]]},
        } for record in records]
        geojson.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
        return xml, geojson

    def test_versions_preserve_history_and_reuse_unchanged_records(self):
        first = self.snapshot("first", "2026-12-13T12:00:00+00:00", {"r1": 70, "r2": 60, "r4": 50})
        second = self.snapshot("second", "2026-12-14T12:00:00+00:00", {"r1": 70, "r2": 80, "r3": 50})
        self.assertTrue(import_snapshot(self.conn, *first))
        self.assertTrue(import_snapshot(self.conn, *second))
        self.assertFalse(import_snapshot(self.conn, *second))
        with self.conn.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM roadwork_snapshots")
            self.assertEqual(cursor.fetchone()[0], 2)
            cursor.execute("SELECT count(*) FROM roadwork_record_versions")
            self.assertEqual(cursor.fetchone()[0], 5)
            cursor.execute("SELECT count(*) FROM roadwork_feature_versions")
            self.assertEqual(cursor.fetchone()[0], 5)
            cursor.execute("SELECT record_id FROM v_roadworks_current ORDER BY record_id")
            self.assertEqual([row[0] for row in cursor.fetchall()], ["r1", "r2", "r3"])
            cursor.execute("SELECT count(*) FROM roadwork_snapshot_versions WHERE snapshot_id = 1")
            self.assertEqual(cursor.fetchone()[0], 3)
        older = self.snapshot("older", "2026-12-12T12:00:00+00:00", {"r1": 70})
        with self.assertRaisesRegex(ValueError, "older publication"):
            import_snapshot(self.conn, *older)
        with self.conn.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM roadwork_snapshots")
            self.assertEqual(cursor.fetchone()[0], 2)
            cursor.execute("DELETE FROM roadwork_snapshots WHERE id = 1")
            cursor.execute("""
                DELETE FROM roadwork_record_versions v WHERE NOT EXISTS (
                    SELECT 1 FROM roadwork_snapshot_versions sv WHERE sv.record_version_id = v.id)
            """)
            self.assertEqual(cursor.rowcount, 2)
            cursor.execute("SELECT count(*) FROM roadwork_feature_versions")
            self.assertEqual(cursor.fetchone()[0], 3)

    def test_failed_feature_insert_rolls_back_snapshot_and_versions(self):
        first = self.snapshot("first", "2026-12-13T12:00:00+00:00", {"r1": 70})
        second = self.snapshot("second", "2026-12-14T12:00:00+00:00", {"r1": 80})
        self.assertTrue(import_snapshot(self.conn, *first))
        with self.conn.cursor() as cursor:
            cursor.execute("""
                CREATE FUNCTION pg_temp.reject_roadwork_feature() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN RAISE EXCEPTION 'injected feature failure'; END; $$
            """)
            cursor.execute("""
                CREATE TRIGGER reject_roadwork_feature BEFORE INSERT ON roadwork_feature_versions
                FOR EACH ROW EXECUTE FUNCTION pg_temp.reject_roadwork_feature()
            """)
        self.conn.commit()
        with self.assertRaisesRegex(psycopg2.Error, "injected feature failure"):
            import_snapshot(self.conn, *second)
        with self.conn.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM roadwork_snapshots")
            self.assertEqual(cursor.fetchone()[0], 1)
            cursor.execute("SELECT count(*) FROM roadwork_record_versions")
            self.assertEqual(cursor.fetchone()[0], 1)
            cursor.execute("SELECT main_speed_limit FROM v_roadworks_current")
            self.assertEqual(cursor.fetchone()[0], 70)


if __name__ == "__main__":
    unittest.main()
