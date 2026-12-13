import unittest
from xml.etree import ElementTree

from import_roadworks import parse_driver_details, round_geometry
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


if __name__ == "__main__":
    unittest.main()
