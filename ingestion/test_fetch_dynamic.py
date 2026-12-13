import importlib.util
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, Mock, patch

from lxml import etree


spec = importlib.util.spec_from_file_location(
    "fetch_dynamic_test_target", Path(__file__).with_name("fetch_dynamic.py")
)
fetch_dynamic = importlib.util.module_from_spec(spec)
with patch.dict(os.environ, {"DYNAMIC_ENDPOINT": "https://example.test", "CERT_FILE": "/unused"}):
    with patch.dict(sys.modules, {"db": Mock()}):
        spec.loader.exec_module(fetch_dynamic)


def publication(occupancy):
    return etree.fromstring(f"""
      <root xmlns="{fetch_dynamic.NS}">
        <parkingRecordStatus>
          <parkingRecordReference id="site-1"/>
          {occupancy}
        </parkingRecordStatus>
      </root>
    """)


class DynamicVehicleCountTest(unittest.TestCase):
    def test_vehicle_count_is_distinct_from_occupied_spaces(self):
        rows = fetch_dynamic.parse_records(publication("""
          <parkingOccupancy>
            <parkingNumberOfOccupiedSpaces>12</parkingNumberOfOccupiedSpaces>
            <parkingNumberOfVehicles>15</parkingNumberOfVehicles>
            <parkingOccupancy>110</parkingOccupancy>
          </parkingOccupancy>
        """))
        self.assertEqual(rows[0]["vehicle_count"], 15)
        self.assertEqual(rows[0]["occupied_spaces"], 12)
        self.assertEqual(rows[0]["occupancy_pct"], 110)
        connection = MagicMock()
        with patch.object(fetch_dynamic, "get_connection", return_value=connection):
            with patch.object(fetch_dynamic, "execute_values") as execute:
                fetch_dynamic.insert(rows)
        sql, values = execute.call_args.args[1:]
        columns = [column.strip() for column in sql.split("(", 1)[1].split(")", 1)[0].split(",")]
        inserted = dict(zip(columns, values[0], strict=True))
        self.assertEqual(inserted["vehicle_count"], 15)
        self.assertEqual(inserted["occupied_spaces"], 12)
        connection.close.assert_called_once()

    def test_zero_and_missing_vehicle_counts(self):
        for occupancy, expected in [
            ("<parkingOccupancy><parkingNumberOfVehicles>0</parkingNumberOfVehicles></parkingOccupancy>", 0),
            ("<parkingOccupancy/>", None),
            ("", None),
        ]:
            with self.subTest(occupancy=occupancy):
                result = fetch_dynamic.parse_records(publication(occupancy))
                self.assertEqual(result[0]["vehicle_count"], expected)


if __name__ == "__main__":
    unittest.main()
