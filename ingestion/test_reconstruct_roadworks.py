import json
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import reconstruct_roadworks as reconstruction


class RoadworkReconstructionTest(unittest.TestCase):
    def test_connected_sectors_and_reverse_stationing(self):
        a, b, c, d = "A" * 8, "B" * 8, "C" * 8, "D" * 8
        ab, bc, cd = a + b, b + c, c + d
        sectors = {("A9", key): (100, {}) for key in (ab, bc, cd)}
        graph = defaultdict(lambda: defaultdict(list))
        for key in (ab, bc, cd):
            start, end = key[:8], key[8:]
            graph["A9"][start].append((end, key, 100))
            graph["A9"][end].append((start, key, 100))
        with patch.object(reconstruction, "SECTORS", sectors), patch.object(reconstruction, "GRAPH", graph):
            reconstruction.shortest_middle.cache_clear()
            parts, length = reconstruction.locate("A9", (a, b, 20), (d, c, 70), 210)
            self.assertEqual(parts, [(ab, 20, 100), (bc, 0, 100), (cd, 0, 30)])
            self.assertEqual(length, 210)
            with self.assertRaisesRegex(ValueError, "reported_length_mismatch"):
                reconstruction.locate("A9", (a, b, 20), (d, c, 70), 999)
        reconstruction.shortest_middle.cache_clear()

    def test_missing_supported_location_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            xml = root / "source.xml"
            xml.write_text(
                '<root xmlns="http://datex2.eu/schema/2/2_0">'
                '<situation id="s1"><situationRecord id="r1">'
                '<groupOfLocations/></situationRecord></situation></root>',
                encoding="utf-8",
            )
            output, report = root / "candidate.geojson", root / "unresolved.csv"
            with patch.object(reconstruction, "validate_network"), patch.object(
                reconstruction, "load_network", return_value=({}, {}, {})
            ):
                stats = reconstruction.generate(xml, root / "network.gpkg", output, report)
            self.assertEqual(stats["unresolved"], 1)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["features"], [])
            self.assertIn("missing_supported_linear_location", report.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
