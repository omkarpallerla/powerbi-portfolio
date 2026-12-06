"""Bronze layer: download public source files exactly as published, and log each one."""
import csv
import hashlib
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRONZE = ROOT / "lake" / "bronze"
CENSUS = "https://www2.census.gov/econ/bps/Place/West%20Region/"

SOURCES = [("census_permits", f"we{y}a.txt", CENSUS + f"we{y}a.txt") for y in range(2019, 2026)]
SOURCES += [("census_permits", f"we25{m:02d}c.txt", CENSUS + f"we25{m:02d}c.txt") for m in range(1, 13)]
SOURCES += [("census_permits", f"we26{m:02d}c.txt", CENSUS + f"we26{m:02d}c.txt") for m in range(1, 11)]
SOURCES += [
    ("census_population", "sub-est2025_4.csv",
     "https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/cities/totals/sub-est2025_4.csv"),
    ("noaa_weather", "USW00023183.csv",
     "https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/USW00023183.csv"),
]


def main(force=False):
    log, failed = [], 0
    for source, name, url in SOURCES:
        path = BRONZE / source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        status = "cached"
        if force or not path.exists():
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "lakehouse-demo/1.0"})
                with urllib.request.urlopen(req, timeout=180) as r:
                    data = r.read()
                path.write_bytes(data)
                status = "downloaded"
            except Exception as e:  # keep going, report at the end
                status, failed = f"FAILED: {e}", failed + 1
        data = path.read_bytes() if path.exists() else b""
        log.append({"source": source, "file": name, "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest()[:16] if data else "",
                    "retrieved_utc": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds") if data else "",
                    "status": status, "url": url})
        print(f"{status:12.60} {len(data):>10,}  {name}")
    with open(BRONZE / "_ingest_log.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(log[0]))
        w.writeheader()
        w.writerows(log)
    print("total bytes:", f"{sum(r['bytes'] for r in log):,}", "| failed:", failed)
    return failed


if __name__ == "__main__":
    sys.exit(1 if main("--force" in sys.argv) else 0)
