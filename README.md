# Weather & Air-Quality ETL

Independent personal portfolio project with synthetic station observations. A paginated API-style fixture feeds validation, anomaly detection, warehouse loading, and a city air-quality mart.

## Industry problem

Environmental alerting is only trustworthy when bad sensor readings are rejected and unusual pollution spikes are flagged with context. This project validates observations before they reach an air-quality mart.

## Architecture

```mermaid
flowchart LR
    A[Paginated API-style fixture] --> B[Extract observations]
    B --> C[Range / duplicate / timestamp checks]
    C --> D[PM2.5 z-score anomaly flags]
    D --> E[(SQLite fact table)]
    E --> F[City air-quality mart]
    C --> G[Reject reasons report]
    D --> G
```

## Demonstrates

- API pagination contract
- Data-quality gates with explicit reject reasons
- Duplicate station/timestamp detection
- Transparent statistical anomaly flagging
- City-level environmental mart

## Run

```bash
python3 src/pipeline.py
python3 -m unittest discover -s tests -v
```

Outputs: `output/environment.sqlite`, `output/quality_anomaly_report.json`, and `output/city_air_quality.csv`.

Modern portfolio layer: a versioned data contract in `contracts/`, GitHub Actions CI, and a Dockerfile. The local core runs with Python + SQLite.
