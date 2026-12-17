import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pipeline import FixtureApiClient, flag_anomalies, validate  # noqa: E402


class WeatherTests(unittest.TestCase):
    def test_pagination_validation_and_rejects(self):
        raw = FixtureApiClient(ROOT / "data/api_pages.json").fetch_observations()
        valid, rejects = validate(raw, datetime(2026, 12, 17, 18, tzinfo=timezone.utc))
        self.assertEqual(len(raw), 9)
        self.assertEqual(len(valid), 6)
        self.assertEqual(len(rejects), 3)

    def test_pm25_anomaly_flag(self):
        raw = FixtureApiClient(ROOT / "data/api_pages.json").fetch_observations()
        valid, _ = validate(raw, datetime(2026, 12, 17, 18, tzinfo=timezone.utc))
        enriched = flag_anomalies(valid, z_threshold=1.5)
        anomalies = [row for row in enriched if row["is_anomaly"]]
        self.assertEqual(len(anomalies), 1)
        self.assertEqual(anomalies[0]["pm25_ug_m3"], 95)


if __name__ == "__main__":
    unittest.main()
