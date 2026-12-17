# Weather and air-quality API-style ETL with quality and anomaly checks.
# Synthetic observations only; the local fixture mimics paginated API pages.

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import statistics
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


class FixtureApiClient:
    def __init__(self, fixture_path: Path):
        self.pages = json.loads(fixture_path.read_text(encoding="utf-8"))["pages"]

    def fetch_observations(self) -> list[dict]:
        records, page = [], 1
        while str(page) in self.pages:
            payload = self.pages[str(page)]
            records.extend(payload["data"])
            if not payload.get("next_page"):
                break
            page = int(payload["next_page"])
        return records


def validate(records: list[dict], now: datetime) -> tuple[list[dict], list[dict]]:
    valid, rejects = [], []
    seen = set()
    for record in records:
        reasons = []
        key = (record.get("station_id"), record.get("observed_at"))
        if key in seen:
            reasons.append("duplicate_station_timestamp")
        seen.add(key)
        try:
            observed = datetime.fromisoformat(record["observed_at"].replace("Z", "+00:00"))
            if observed > now:
                reasons.append("future_timestamp")
        except (KeyError, ValueError):
            reasons.append("invalid_timestamp")
        ranges = {
            "temperature_c": (-60, 60),
            "humidity_pct": (0, 100),
            "pm25_ug_m3": (0, 1000),
            "aqi": (0, 500),
        }
        for field, (low, high) in ranges.items():
            value = record.get(field)
            if value is None:
                reasons.append(f"missing_{field}")
            elif not low <= float(value) <= high:
                reasons.append(f"out_of_range_{field}")
        if reasons:
            rejects.append({"record": record, "reasons": reasons})
        else:
            valid.append(record)
    return valid, rejects


def flag_anomalies(records: list[dict], z_threshold: float = 1.5) -> list[dict]:
    """Flag station-level PM2.5 outliers using a transparent z-score rule."""
    by_station: dict[str, list[float]] = {}
    for record in records:
        by_station.setdefault(record["station_id"], []).append(float(record["pm25_ug_m3"]))

    stats = {}
    for station, values in by_station.items():
        stats[station] = (
            statistics.mean(values),
            statistics.pstdev(values) if len(values) > 1 else 0.0,
        )

    enriched = []
    for record in records:
        mean, stdev = stats[record["station_id"]]
        z_score = 0.0 if stdev == 0 else (float(record["pm25_ug_m3"]) - mean) / stdev
        enriched.append(
            {
                **record,
                "pm25_z_score": round(z_score, 2),
                "is_anomaly": int(abs(z_score) >= z_threshold),
            }
        )
    return enriched


def load(db_path: Path, records: list[dict]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE fact_environment_observation (
                station_id TEXT,
                city TEXT,
                observed_at TEXT,
                temperature_c REAL,
                humidity_pct REAL,
                pm25_ug_m3 REAL,
                aqi INTEGER,
                pm25_z_score REAL,
                is_anomaly INTEGER,
                PRIMARY KEY (station_id, observed_at)
            );
            CREATE VIEW mart_city_air_quality AS
            SELECT city,
                   COUNT(*) AS observations,
                   ROUND(AVG(temperature_c), 2) AS avg_temperature_c,
                   ROUND(AVG(pm25_ug_m3), 2) AS avg_pm25,
                   MAX(aqi) AS max_aqi,
                   SUM(is_anomaly) AS anomaly_count
            FROM fact_environment_observation
            GROUP BY city;
            """
        )
        conn.executemany(
            "INSERT INTO fact_environment_observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    r["station_id"], r["city"], r["observed_at"], r["temperature_c"],
                    r["humidity_pct"], r["pm25_ug_m3"], r["aqi"],
                    r["pm25_z_score"], r["is_anomaly"],
                )
                for r in records
            ],
        )


def run(root: Path, now: datetime | None = None) -> dict:
    now = now or datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc)
    raw = FixtureApiClient(root / "data/api_pages.json").fetch_observations()
    valid, rejects = validate(raw, now)
    enriched = flag_anomalies(valid)
    db_path = root / "output/environment.sqlite"
    load(db_path, enriched)
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        city_mart = [dict(row) for row in conn.execute("SELECT * FROM mart_city_air_quality ORDER BY city")]

    report = {
        "input_records": len(raw),
        "valid_records": len(valid),
        "rejected_records": len(rejects),
        "reject_reasons": dict(Counter(reason for item in rejects for reason in item["reasons"])),
        "anomalies": [r for r in enriched if r["is_anomaly"]],
        "city_air_quality": city_mart,
    }
    (root / "output/quality_anomaly_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    with (root / "output/city_air_quality.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(city_mart[0]))
        writer.writeheader()
        writer.writerows(city_mart)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    print(json.dumps(run(args.root), indent=2))


if __name__ == "__main__":
    main()
