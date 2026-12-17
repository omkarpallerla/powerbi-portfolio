# US Hospital Quality Scorecard

![Report](../../assets/hosp.png)

Every Medicare-certified hospital in the US, compared by CMS overall star rating.

## What it shows

- 5,435 hospitals, 58.3% of them with an overall star rating. The average is 3.21.
- Non-profit hospitals average 3.32 stars, for-profit 2.79 and government 2.92.
- Utah is highest (4.24) and Mississippi lowest (2.33), among states with at least 20 rated hospitals.
- 48.6% of hospitals that report readmission measures are worse than the national rate on at least one.

## How it's built

- Data: CMS Hospital General Information, current release.
- Cleaning: "Not Available" converted to blanks, ownership types grouped, a rating label added for sorting.
- Model: one table and 10 measures. Unrated hospitals are counted but kept out of averages.
- Report: type and ownership slicers, rating mix, star mix by ownership (100% bar), a scatter of states by readmission problems against rating, and a lookup showing each hospital's gap from the national average.

Source: https://data.cms.gov/provider-data/dataset/xubh-q36u
