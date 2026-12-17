# Retail Sales Performance

![Report](../../assets/retail1.png)

Two years of real invoice lines from a UK online gift retailer (Dec 2009 to Dec 2011).

## What it shows

- 44.5% of 2010 revenue came in September to December. November was the top month in both years.
- Revenue grew 2.0% over the last 12 months against the 12 before. A simple year-over-year comparison said +91%, because the first "prior year" only had December 2009 in it, so I replaced it.
- 72.3% of registered customers ordered more than once.
- The UK is 85% of revenue. Ireland, the Netherlands and Germany are next.

## How it's built

- Data: UCI Online Retail II, 1,018,112 rows after cleaning. `scripts/clean.py` rebuilds the CSVs from the original Excel file.
- Cleaning: removed duplicates, postage and fee lines, split cancellations out as returns, removed 1,571 orders that were cancelled in full on the day they were placed (£366K, including two orders of £168K and £77K), fixed product codes that only differed by letter case.
- Model: star schema with a sales fact and Date, Product and Customer dimensions. 17 measures in display folders.
- Report: Executive Overview and Customer Insights pages with year and country slicers. A waterfall breaks the 2010 to 2011 change down by country, and a ribbon chart shows how the top five markets outside the UK swap rank month to month.

Source: https://archive.ics.uci.edu/dataset/502/online+retail+ii
