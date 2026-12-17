# Airline Operations Performance

![Operations overview](../../assets/ops_1.png)

Every US domestic flight flown by the 12 reporting airlines from July to September 2026: 1,810,625 flights from 355 airports. A clickable web version of this report is at the top of the portfolio site.

## What it shows

- 73.9% of completed flights arrived less than 15 minutes late. 1.8% were cancelled.
- Late inbound aircraft caused 41% of delay minutes, more than the airlines' own problems (30%) or the air traffic system (22%). Weather caused 6%.
- Flights leaving before 6am arrived on time 91% of the time. By 7pm that was down to 60%, because delays carry through the day.
- Envoy had the best on-time rate (80.5%) and JetBlue the worst (66.4%). Salt Lake City was the best of the 30 busiest airports (80.4%) and San Francisco the worst (67.1%).
- Weather caused 48% of cancellations.

## How it's built

- Data: US DOT Bureau of Transportation Statistics, Reporting Carrier On-Time Performance (monthly files). `scripts/clean.py` reads the three monthly zips and writes the flight table plus airline, airport and date tables.
- Model: a flight fact table with Date, Airline and Airport dimensions. 26 measures in display folders (volume, reliability, disruption, delay, delay causes). On-time rate leaves out cancelled and diverted flights, the way DOT counts it.
- Report: an Operations Overview page (KPIs, daily trend with a 7-day average, airlines, departure hour, delay causes) and a Delay Drivers page (airport scorecard, weekday pattern, cancellations by reason). Month and airline slicers on both.
- Web version: `scripts/web_cube.py` aggregates the flights into a small JSON cube (`data/ops_cube.json` at the repo root) that `ops.js` filters in the browser.

## Opening it

Unzip `data/flights.csv.gz` (about 120 MB unzipped), then open `Airline_Operations.pbip` and click Refresh. If the repo isn't at `C:\powerbi-portfolio`, change the `DataFolder` parameter (Transform data > Edit parameters) first.

Source: https://www.transtats.bts.gov/Fields.asp?gnoyr_VQ=FGJ
