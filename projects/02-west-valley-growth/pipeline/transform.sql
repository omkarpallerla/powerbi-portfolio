-- Silver and gold layers, in DuckDB SQL only. Run from the project folder by pipeline/transform.py.
-- Relative paths below are relative to the project folder.

-- ============================================================ reference data
CREATE TABLE ref_city AS
SELECT * FROM (VALUES
    (1, 'Goodyear', '28380'), (2, 'Avondale', '04720'), (3, 'Buckeye', '07940'),
    (4, 'Surprise', '71510'), (5, 'Peoria',   '54050'), (6, 'Phoenix',  '55000')
) t(city_key, city, fips);

CREATE TABLE ref_type AS
SELECT * FROM (VALUES
    (1, 'Single family', 'Single family'), (2, 'Duplex',    'Multifamily'),
    (3, '3-4 units',     'Multifamily'),   (4, '5+ units',  'Multifamily')
) t(type_key, housing_type, housing_group);

-- ============================================================ silver
-- Census place files: 3 header lines, then one row per place. Fields are read by position
-- (0-based): 0 period, 1 state, 5 FIPS place, 15 months reported (annual files only),
-- 17-28 buildings, units, value for 1-unit, 2-unit, 3-4 unit and 5+ unit structures.
CREATE TEMP TABLE raw_permits AS
SELECT *, true AS is_annual FROM read_csv('lake/bronze/census_permits/we*a.txt', header = false,
       all_varchar = true, null_padding = true, encoding = 'latin-1', filename = true)
UNION ALL BY NAME
SELECT *, false AS is_annual FROM read_csv('lake/bronze/census_permits/we*c.txt', header = false,
       all_varchar = true, null_padding = true, encoding = 'latin-1', filename = true);

-- One row per place and housing type: the four unit-type column groups are unpivoted.
CREATE TEMP TABLE permit_rows AS
SELECT CASE WHEN is_annual THEN make_date(CAST(left(trim(column00), 4) AS INT), 1, 1)
            ELSE make_date(CAST(left(trim(column00), 4) AS INT), CAST(substr(trim(column00), 5, 2) AS INT), 1)
       END AS period,
       trim(column05) AS fips,
       g.type_key,
       CAST(trim(CASE g.type_key WHEN 1 THEN column17 WHEN 2 THEN column20 WHEN 3 THEN column23 ELSE column26 END) AS BIGINT) AS buildings,
       CAST(trim(CASE g.type_key WHEN 1 THEN column18 WHEN 2 THEN column21 WHEN 3 THEN column24 ELSE column27 END) AS BIGINT) AS units,
       CAST(trim(CASE g.type_key WHEN 1 THEN column19 WHEN 2 THEN column22 WHEN 3 THEN column25 ELSE column28 END) AS BIGINT) AS value,
       CASE WHEN is_annual THEN CAST(trim(column15) AS INT) END AS months_reported,
       regexp_extract(filename, '(we[0-9]+[ac][.]txt)$', 1) AS source_file,
       is_annual
FROM raw_permits, ref_type g
WHERE trim(column01) = '04' AND trim(column05) IN (SELECT fips FROM ref_city);

CREATE TABLE silver_permit_annual AS
SELECT * EXCLUDE (is_annual) FROM permit_rows WHERE is_annual;
CREATE TABLE silver_permit_monthly AS
SELECT * EXCLUDE (is_annual) FROM permit_rows WHERE NOT is_annual;

-- SUMLEV 162 is the whole place, which avoids double counting cities that span counties.
CREATE TABLE silver_population AS
WITH p AS (SELECT * FROM read_csv('lake/bronze/census_population/sub-est2025_4.csv',
                                  all_varchar = true, encoding = 'latin-1') WHERE SUMLEV = '162')
SELECT PLACE AS fips, CAST(right(col, 4) AS INT) AS year, CAST(pop AS BIGINT) AS population
FROM (UNPIVOT p ON COLUMNS('^POPESTIMATE') INTO NAME col VALUE pop)
WHERE PLACE IN (SELECT fips FROM ref_city);

-- GHCN-Daily stores temperature in tenths of a degree C and rain in tenths of a mm.
CREATE TABLE silver_weather AS
SELECT CAST("DATE" AS DATE) AS day,
       TRY_CAST(trim(TMAX) AS DOUBLE) / 10 * 9 / 5 + 32 AS max_f,
       TRY_CAST(trim(TMIN) AS DOUBLE) / 10 * 9 / 5 + 32 AS min_f,
       TRY_CAST(trim(PRCP) AS DOUBLE) / 254 AS rain_in
FROM read_csv('lake/bronze/noaa_weather/USW00023183.csv', all_varchar = true)
WHERE CAST("DATE" AS DATE) >= DATE '1991-01-01';

-- ============================================================ gold
CREATE TABLE DimDate AS
SELECT CAST(d AS DATE) AS "Date", CAST(year(d) AS INT) AS "Year",
       CAST(date_trunc('month', d) AS DATE) AS "MonthStart", CAST(month(d) AS INT) AS "MonthNo",
       strftime(d, '%b') AS "Month"
FROM generate_series(DATE '2019-01-01', (SELECT max(day) FROM silver_weather), INTERVAL 1 DAY) t(d);

CREATE TABLE DimCity AS SELECT city_key AS CityKey, city AS City, fips AS FIPS FROM ref_city;
CREATE TABLE DimHousingType AS
SELECT type_key AS TypeKey, housing_type AS HousingType, housing_group AS HousingGroup FROM ref_type;

CREATE TABLE FactPermitAnnual AS
SELECT period AS "Period", city_key AS CityKey, type_key AS "TypeKey",
       buildings AS "Buildings", units AS "Units", value AS "Value"
FROM silver_permit_annual s JOIN ref_city c ON c.fips = s.fips ORDER BY ALL;

CREATE TABLE FactPermitMonthly AS
SELECT period AS "Period", city_key AS CityKey, type_key AS "TypeKey",
       buildings AS "Buildings", units AS "Units", value AS "Value"
FROM silver_permit_monthly s JOIN ref_city c ON c.fips = s.fips ORDER BY ALL;

CREATE TABLE FactPopulation AS
SELECT make_date(year, 1, 1) AS "Period", city_key AS CityKey, population AS "Estimate"
FROM silver_population s JOIN ref_city c ON c.fips = s.fips ORDER BY ALL;

-- "Normal" high = 1991-2020 average within 7 days of the same calendar day (wrapping the year end).
CREATE TABLE normals AS
WITH base AS (SELECT dayofyear(day) AS doy, max_f FROM silver_weather
              WHERE year(day) BETWEEN 1991 AND 2020 AND max_f IS NOT NULL),
     days AS (SELECT range AS doy FROM range(1, 367))
SELECT days.doy, avg(max_f) AS normal_f, stddev_samp(max_f) AS sd_f
FROM days JOIN base ON least(abs(base.doy - days.doy), 366 - abs(base.doy - days.doy)) <= 7
GROUP BY days.doy;

CREATE TABLE FactWeather AS
SELECT day AS "Date", round(max_f, 1) AS "MaxF", round(min_f, 1) AS "MinF",
       round(rain_in, 3) AS "RainIn", round(normal_f, 1) AS "NormalMaxF",
       round(max_f - normal_f, 1) AS "DepartureF",
       CAST(coalesce(max_f >= 109.9, false) AS INT) AS "IsExtremeHeat",
       CASE WHEN (max_f - normal_f) / sd_f >= 2 THEN 'Unusually hot'
            WHEN (max_f - normal_f) / sd_f <= -2 THEN 'Unusually cool'
            ELSE 'Typical' END AS "DayType"
FROM silver_weather JOIN normals ON normals.doy = dayofyear(day)
WHERE day >= DATE '2019-01-01' ORDER BY day;

-- ============================================================ data quality checks
-- Status is Pass, Review (a gap in published data, shown rather than blocking the load) or Fail.
CREATE TABLE DataQuality AS
WITH c AS (
    SELECT 1 AS n, 'Silver' AS layer, 'Annual permit rows = annual files x 6 cities x 4 types' AS "check",
           (SELECT count(*) FROM silver_permit_annual) AS result,
           (SELECT count(DISTINCT source_file) FROM silver_permit_annual) * 24 AS expected, false AS review_only
    UNION ALL SELECT 2, 'Silver', 'Monthly permit rows = monthly files x 6 cities x 4 types',
           (SELECT count(*) FROM silver_permit_monthly),
           (SELECT count(DISTINCT source_file) FROM silver_permit_monthly) * 24, false
    UNION ALL SELECT 3, 'Silver', 'Population rows = 6 years x 6 cities',
           (SELECT count(*) FROM silver_population), 36, false
    UNION ALL SELECT 4, 'Gold', 'Duplicate permit keys',
           (SELECT count(*) FROM (SELECT Period, CityKey, TypeKey FROM FactPermitMonthly
                                  GROUP BY ALL HAVING count(*) > 1)), 0, false
    UNION ALL SELECT 5, 'Gold', 'Negative units or values',
           (SELECT count(*) FROM FactPermitAnnual WHERE Units < 0 OR Value < 0), 0, false
    UNION ALL SELECT 6, 'Gold', 'City-years reported for fewer than 12 months',
           (SELECT count(DISTINCT (period, fips)) FROM silver_permit_annual WHERE months_reported < 12), 0, true
    UNION ALL SELECT 7, 'Gold', '2025 units: sum of monthly files minus annual file (all six cities)',
           (SELECT sum(Units) FROM FactPermitMonthly WHERE year(Period) = 2025)
         - (SELECT sum(Units) FROM FactPermitAnnual WHERE year(Period) = 2025), 0, true
    UNION ALL SELECT 8, 'Gold', 'Weather days missing a high temperature since 2019',
           (SELECT count(*) FROM FactWeather WHERE MaxF IS NULL), 0, true
    UNION ALL SELECT 9, 'Gold', 'Calendar days with no weather record since 2019',
           (SELECT count(*) FROM DimDate d LEFT JOIN FactWeather w USING ("Date") WHERE w."Date" IS NULL), 0, true
)
SELECT layer AS "Layer", "check" AS "Check", CAST(result AS VARCHAR) AS "Result",
       CASE WHEN result = expected THEN 'Pass' WHEN review_only THEN 'Review' ELSE 'Fail' END AS "Status"
FROM c ORDER BY n;

CREATE TABLE IngestLog AS
SELECT source AS "Source", count(*) AS "Files", CAST(sum(CAST(bytes AS BIGINT)) AS BIGINT) AS "Bytes",
       max(left(retrieved_utc, 10)) AS "Retrieved"
FROM read_csv('lake/bronze/_ingest_log.csv', all_varchar = true)
WHERE CAST(bytes AS BIGINT) > 0 GROUP BY source ORDER BY source;

-- ============================================================ export Parquet
COPY silver_permit_annual  TO 'lake/silver/permit_annual.parquet'  (FORMAT parquet);
COPY silver_permit_monthly TO 'lake/silver/permit_monthly.parquet' (FORMAT parquet);
COPY silver_population     TO 'lake/silver/population.parquet'     (FORMAT parquet);
COPY silver_weather        TO 'lake/silver/weather.parquet'        (FORMAT parquet);
COPY DimDate           TO 'lake/gold/DimDate.parquet'           (FORMAT parquet);
COPY DimCity           TO 'lake/gold/DimCity.parquet'           (FORMAT parquet);
COPY DimHousingType    TO 'lake/gold/DimHousingType.parquet'    (FORMAT parquet);
COPY FactPermitAnnual  TO 'lake/gold/FactPermitAnnual.parquet'  (FORMAT parquet);
COPY FactPermitMonthly TO 'lake/gold/FactPermitMonthly.parquet' (FORMAT parquet);
COPY FactPopulation    TO 'lake/gold/FactPopulation.parquet'    (FORMAT parquet);
COPY FactWeather       TO 'lake/gold/FactWeather.parquet'       (FORMAT parquet);
COPY DataQuality       TO 'lake/gold/DataQuality.parquet'       (FORMAT parquet);
COPY IngestLog         TO 'lake/gold/IngestLog.parquet'         (FORMAT parquet);
