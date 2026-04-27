-- Q1: Top Inventors
SELECT
    i.inventor_id,
    i.name,
    COUNT(DISTINCT pr.patent_id) AS patent_count
FROM inventors i
JOIN patent_relationships pr ON pr.inventor_id = i.inventor_id
GROUP BY i.inventor_id, i.name
ORDER BY patent_count DESC, i.name ASC;

-- Q2: Top Companies
SELECT
    c.company_id,
    c.name,
    COUNT(DISTINCT pr.patent_id) AS patent_count
FROM companies c
JOIN patent_relationships pr ON pr.company_id = c.company_id
GROUP BY c.company_id, c.name
ORDER BY patent_count DESC, c.name ASC;

-- Q3: Countries
SELECT
    i.country,
    COUNT(DISTINCT pr.patent_id) AS patent_count
FROM inventors i
JOIN patent_relationships pr ON pr.inventor_id = i.inventor_id
GROUP BY i.country
ORDER BY patent_count DESC, i.country ASC;

-- Q4: Trends Over Time
SELECT
    p.year,
    COUNT(*) AS patents_created
FROM patents p
GROUP BY p.year
ORDER BY p.year ASC;

-- Q5: JOIN Query
SELECT
    p.patent_id,
    p.title,
    p.year,
    i.name AS inventor_name,
    i.country,
    c.name AS company_name
FROM patent_relationships pr
JOIN patents p ON p.patent_id = pr.patent_id
JOIN inventors i ON i.inventor_id = pr.inventor_id
JOIN companies c ON c.company_id = pr.company_id
ORDER BY p.year DESC, p.patent_id ASC;

-- Q6: CTE Query
WITH inventor_totals AS (
    SELECT
        i.inventor_id,
        i.name,
        i.country,
        COUNT(DISTINCT pr.patent_id) AS patent_count
    FROM inventors i
    JOIN patent_relationships pr ON pr.inventor_id = i.inventor_id
    GROUP BY i.inventor_id, i.name, i.country
),
country_avg AS (
    SELECT
        country,
        AVG(patent_count) AS avg_count
    FROM inventor_totals
    GROUP BY country
)
SELECT
    it.inventor_id,
    it.name,
    it.country,
    it.patent_count,
    ROUND(ca.avg_count, 2) AS country_average
FROM inventor_totals it
JOIN country_avg ca ON ca.country = it.country
WHERE it.patent_count >= ca.avg_count
ORDER BY it.patent_count DESC, it.name ASC;

-- Q7: Ranking Query
SELECT
    i.inventor_id,
    i.name,
    COUNT(DISTINCT pr.patent_id) AS patent_count,
    RANK() OVER (ORDER BY COUNT(DISTINCT pr.patent_id) DESC) AS inventor_rank
FROM inventors i
JOIN patent_relationships pr ON pr.inventor_id = i.inventor_id
GROUP BY i.inventor_id, i.name
ORDER BY inventor_rank ASC, i.name ASC;
