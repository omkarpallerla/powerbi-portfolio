# Power BI portfolio

Six Power BI reports built on public data, by Omkar Pallerla. The site (`index.html`, served with GitHub Pages at https://omkarpallerla.github.io/powerbi-portfolio/) leads with a clickable airline operations dashboard, then has screenshots, findings and DAX for every report.

| Project | Topic | Data | Pages | Measures |
|---|---|---|---|---|
| [Airline Operations Performance](projects/06-airline-operations) | On-time rate, cancellations and delay causes for 1.8M US flights | US DOT Bureau of Transportation Statistics | 2 | 26 |
| [The Road Ledger](projects/01-road-ledger) | UK road accidents, told as a story | Public UK road accident dataset (Kaggle) | 5 | 121 |
| [West Valley Growth Lakehouse](projects/02-west-valley-growth) | City growth in Arizona's West Valley, plus a small data lake | US Census Bureau, NOAA | 6 | 26 |
| [Retail Sales Performance](projects/03-retail-sales) | Online gift retailer, 2009-2011 | UCI Online Retail II | 2 | 17 |
| [US Hospital Quality Scorecard](projects/04-hospital-quality) | Medicare hospital star ratings | CMS Provider Data Catalog | 1 | 10 |
| [Global CO2 Emissions](projects/05-global-co2) | Country emissions since 1990 | Our World in Data | 1 | 12 |

## Opening the reports

Every project is saved as a Power BI Project (`.pbip`), so the model (TMDL) and report definition are plain text you can read on GitHub.

1. Clone or download this repo anywhere. Each model reads its files through one `DataFolder` parameter, set to `C:\powerbi-portfolio\projects\<project>\data` by default (West Valley uses `lake\gold`). If your copy is somewhere else, change that one value under Transform data > Edit parameters.
2. Unzip the large files first: `projects/01-road-ledger/data/accident_data.csv.gz`, `projects/03-retail-sales/data/retail_sales.csv.gz` and `projects/06-airline-operations/data/flights.csv.gz` (7-Zip or `gzip -d`).
3. Open the `.pbip` file in Power BI Desktop and click Refresh.

The data cache (`cache.abf`) isn't committed, so reports show blanks until the first refresh.

## Tools

Power BI Desktop, Power Query, DAX, Python (pandas) and DuckDB SQL for heavier preparation, Git for version control.
