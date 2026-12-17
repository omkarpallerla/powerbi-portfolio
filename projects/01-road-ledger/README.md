# The Road Ledger

Four years (2019 to 2022) of UK road accidents told as a five-chapter data story: Cover, When, Where, Why and Takeaways.

![Cover page](../../assets/acc_1_cover.png)

## What it shows

- Saturday is the busiest day and November the worst month. 29% of accidents happen at weekends.
- Birmingham has the most accidents of any district, but a rural crash is 3.2 times as likely to be fatal as an urban one (2.34% vs 0.73%).
- After dark an accident is 1.6 times as likely to be fatal as the overall average.
- Single carriageways carry about 74% of all accidents.
- Records thin out sharply after 2022, so I treat the latest years as incomplete instead of reading them as an improvement.

## How it's built

- Data: `data/accident_data.csv.gz`, 670,678 rows, one per accident. The model keeps the 660,679 from 2019 to 2022, because later years have only about 3,000 rows each (severity, date, district, coordinates, light, weather, road surface, road type, vehicle type). Downloaded from Kaggle as a public UK road accident dataset.
- Power Query: typed columns, an error-rows query for checking bad values, and a Calendar table.
- Model: accident table plus Calendar, with all 121 measures in a separate `_Measures` table, grouped into severity, KSI (killed or seriously injured), time intelligence (YTD, PYTD, MoM, rolling 12 months, 30-day moving average), conditions and urban/rural.
- Report: custom theme, chapter navigation buttons, page-level slicers.

## Pages

| | |
|---|---|
| ![When](../../assets/acc_2_when.png) | ![Where](../../assets/acc_3_where.png) |
| ![Why](../../assets/acc_4_why.png) | ![Takeaways](../../assets/acc_5_takeaways.png) |
