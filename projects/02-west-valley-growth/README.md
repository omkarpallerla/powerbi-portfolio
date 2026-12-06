# West Valley Growth Lakehouse

How fast Goodyear, Arizona is growing compared with its West Valley neighbours, built on a small local data lake. This is an independent analysis of public data, not a City of Goodyear product.

![Overview](../../assets/wv_1_overview.png)

## What it shows

- Goodyear's population went from about 97,800 in 2020 to 125,400 in 2025, up 28%. Only Buckeye grew faster.
- In 2025 Goodyear permitted 2,209 housing units, 31% fewer than in 2024.
- Per 1,000 residents that's 17.6 units, second to Surprise (19.1). Phoenix was 6.2.
- About 36% of Goodyear's units from 2019 to 2025 were multifamily.
- Through October 2026: 1,185 units against 1,289 a year earlier, down 8%.
- The 2025 monthly Census files add up to 415 more units than the annual file, all in Buckeye (227) and Phoenix (188). The report shows the gap instead of hiding it.

## Pipeline

```
Census permits (29 txt) --+
Census population (1 csv) -+--> bronze --> silver --> gold (star schema) --> Power BI
NOAA daily weather (1 csv) +    raw files   typed      Parquet + quality checks
                                + hash log  Parquet
```

- `pipeline/ingest.py` downloads the 31 files exactly as published and logs size, hash and time (`lake/_ingest_log.csv`).
- `pipeline/transform.py` runs `transform.sql` in DuckDB to build silver and gold, then runs the quality checks.
- `run_pipeline.ps1` runs both. `lake/gold` is committed so the report works without rerunning anything. Bronze and the DuckDB file are left out because the pipeline rebuilds them.

## Model and report

Date, city and housing-type dimensions with four fact tables: annual permits, monthly permits, population and weather. 26 measures, including per-capita permits, year to date against prior year to date, multifamily share and latest-period values. Six pages: overview, comparison, housing mix, 2026 pace, heat watch and data lake health.

## Limits

It runs on one laptop. It isn't a cloud platform, though the same layers would map to Microsoft Fabric lakehouse files and tables. The weather comes from Phoenix Sky Harbor, the nearest long-record station, not from Goodyear itself.
