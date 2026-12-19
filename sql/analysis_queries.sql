-- Analysis queries on the loaded data. Run them in MySQL Workbench or the mysql CLI.
-- They use window functions, so they need MySQL 8+.
-- Indicator codes used below:
--   FP.CPI.TOTL.ZG     inflation, consumer prices (annual %)
--   NY.GDP.MKTP.KD.ZG  GDP growth (annual %)


-- 1. Average inflation per decade, per country
SELECT c.name,
       o.year - (o.year % 10)  AS decade,
       ROUND(AVG(o.value), 2)  AS avg_inflation
FROM observations o
JOIN countries c ON c.code = o.country_code
WHERE o.indicator_code = 'FP.CPI.TOTL.ZG'
GROUP BY c.name, decade
ORDER BY c.name, decade;


-- 2. Year-over-year change in India's inflation, in percentage points (LAG)
SELECT year,
       value,
       ROUND(value - LAG(value) OVER (ORDER BY year), 2) AS change_in_points
FROM observations
WHERE country_code = 'IND' AND indicator_code = 'FP.CPI.TOTL.ZG'
ORDER BY year;


-- 3. India's inflation with a 5-year moving average (smooths out one-off spikes)
SELECT year,
       value,
       ROUND(AVG(value) OVER (ORDER BY year ROWS BETWEEN 4 PRECEDING AND CURRENT ROW), 2)
         AS moving_avg_5y
FROM observations
WHERE country_code = 'IND' AND indicator_code = 'FP.CPI.TOTL.ZG'
ORDER BY year;


-- 4. Rank countries by average inflation since 2000 (RANK over an aggregate)
SELECT c.name,
       ROUND(AVG(o.value), 2) AS avg_inflation,
       RANK() OVER (ORDER BY AVG(o.value) DESC) AS inflation_rank
FROM observations o
JOIN countries c ON c.code = o.country_code
WHERE o.indicator_code = 'FP.CPI.TOTL.ZG' AND o.year >= 2000
GROUP BY c.name
ORDER BY inflation_rank;


-- 5. Each country's highest-inflation year (ROW_NUMBER per country)
SELECT name, year, value
FROM (
  SELECT c.name, o.year, o.value,
         ROW_NUMBER() OVER (PARTITION BY o.country_code ORDER BY o.value DESC) AS rn
  FROM observations o
  JOIN countries c ON c.code = o.country_code
  WHERE o.indicator_code = 'FP.CPI.TOTL.ZG'
) ranked
WHERE rn = 1
ORDER BY value DESC;


-- 6. Inflation next to GDP growth for India (the same table joined to itself)
SELECT i.year,
       i.value AS inflation,
       g.value AS gdp_growth
FROM observations i
JOIN observations g
  ON  g.country_code   = i.country_code
  AND g.year           = i.year
  AND g.indicator_code = 'NY.GDP.MKTP.KD.ZG'
WHERE i.indicator_code = 'FP.CPI.TOTL.ZG'
  AND i.country_code   = 'IND'
ORDER BY i.year;


-- 7. Years where inflation was high AND growth was weak, for every country
SELECT c.name, i.year, i.value AS inflation, g.value AS gdp_growth
FROM observations i
JOIN observations g
  ON  g.country_code   = i.country_code
  AND g.year           = i.year
  AND g.indicator_code = 'NY.GDP.MKTP.KD.ZG'
JOIN countries c ON c.code = i.country_code
WHERE i.indicator_code = 'FP.CPI.TOTL.ZG'
  AND i.value > 6
  AND g.value < 3
ORDER BY c.name, i.year;
