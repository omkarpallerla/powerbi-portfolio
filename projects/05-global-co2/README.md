# Global CO2 Emissions

![Report](../../assets/co2.png)

Fossil and industry CO2 for 223 countries, 1990 to 2025 (the latest year is preliminary).

## What it shows

- Emissions from all countries combined are up 70% since 1990.
- China went from 2,488 to 12,417 Mt and is now about a third of the total. India is up 448%.
- The UK is down 47% and Germany 46%. The US is roughly flat (-2%).
- Coal is still the largest source at 41.6%.

## How it's built

- Data: Our World in Data CO2 dataset, countries only (regions and income groups removed so nothing is counted twice).
- Model: one country-year table, 12 measures. "Latest year" follows the filter context, and per-capita values are calculated from totals rather than averaged.
- Report: country slicer, stacked area of coal, oil and gas, ranked emitters and a comparison table.

Source: https://github.com/owid/co2-data
