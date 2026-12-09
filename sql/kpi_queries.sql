-- name: store_pnl_2025
-- Q1. Which stores are losing money? Full P&L per store for 2025.
WITH sales AS (
    SELECT store_id,
           SUM(revenue)    AS revenue,
           SUM(cogs)       AS cogs,
           SUM(labor_cost) AS labor_cost,
           SUM(transactions) AS transactions
    FROM daily_store_sales
    WHERE date BETWEEN '2025-01-01' AND '2025-12-31'
    GROUP BY store_id
)
SELECT s.store_id, s.store_name, s.format, s.region,
       ROUND(sa.revenue, 0)                                         AS revenue,
       ROUND(sa.revenue - sa.cogs, 0)                               AS gross_profit,
       ROUND(sa.labor_cost, 0)                                      AS labor_cost,
       ROUND(12 * (s.monthly_rent + s.monthly_utilities), 0)        AS occupancy_cost,
       ROUND(12 * s.monthly_other_opex, 0)                          AS other_opex,
       ROUND(sa.revenue - sa.cogs - sa.labor_cost
             - 12 * (s.monthly_rent + s.monthly_utilities + s.monthly_other_opex), 0) AS net_profit,
       ROUND(100.0 * (sa.revenue - sa.cogs - sa.labor_cost
             - 12 * (s.monthly_rent + s.monthly_utilities + s.monthly_other_opex)) / sa.revenue, 1) AS net_margin_pct
FROM sales sa JOIN stores s USING (store_id)
ORDER BY net_profit;

-- name: top_products_2025
-- Q2. Which products sell the most (and make the most money)?
SELECT p.product_name, p.category, p.format,
       SUM(m.units)                                   AS units,
       ROUND(SUM(m.revenue), 0)                       AS revenue,
       ROUND(SUM(m.units * (p.unit_price - p.unit_cost)), 0) AS gross_profit,
       RANK() OVER (PARTITION BY p.format ORDER BY SUM(m.revenue) DESC) AS rank_in_format
FROM monthly_product_sales m JOIN products p USING (product_id)
WHERE m.month BETWEEN '2025-01' AND '2025-12'
GROUP BY p.product_id
ORDER BY p.format, rank_in_format;

-- name: product_yoy_growth
-- Q2b. Which products are growing or shrinking year over year?
SELECT p.product_name, p.format,
       SUM(CASE WHEN m.month LIKE '2024-%' THEN m.revenue END) AS revenue_2024,
       SUM(CASE WHEN m.month LIKE '2025-%' THEN m.revenue END) AS revenue_2025,
       ROUND(100.0 * (SUM(CASE WHEN m.month LIKE '2025-%' THEN m.revenue END)
                    / SUM(CASE WHEN m.month LIKE '2024-%' THEN m.revenue END) - 1), 1) AS yoy_growth_pct
FROM monthly_product_sales m JOIN products p USING (product_id)
GROUP BY p.product_id
ORDER BY yoy_growth_pct DESC;

-- name: monthly_demand_by_format
-- Q3. When does demand rise? Monthly transactions per store, by format.
SELECT strftime('%Y-%m', d.date) AS month, s.format,
       ROUND(1.0 * SUM(d.transactions) / COUNT(DISTINCT d.store_id), 0) AS tx_per_store,
       ROUND(SUM(d.revenue), 0) AS revenue
FROM daily_store_sales d JOIN stores s USING (store_id)
GROUP BY month, s.format
ORDER BY month, s.format;

-- name: weekday_demand
-- Q3b. Busiest days of the week (average daily transactions per store, 2025).
SELECT s.format,
       CASE strftime('%w', d.date) WHEN '0' THEN '7-Sun' WHEN '1' THEN '1-Mon' WHEN '2' THEN '2-Tue'
            WHEN '3' THEN '3-Wed' WHEN '4' THEN '4-Thu' WHEN '5' THEN '5-Fri' ELSE '6-Sat' END AS weekday,
       ROUND(AVG(d.transactions), 0) AS avg_transactions
FROM daily_store_sales d JOIN stores s USING (store_id)
WHERE d.date >= '2025-01-01'
GROUP BY s.format, weekday
ORDER BY s.format, weekday;

-- name: staffing_coverage_2025
-- Q4. How well does scheduled staff match demand? coverage = scheduled hours / hours needed.
WITH d AS (
    SELECT d.*, s.format, s.store_name, s.hourly_wage,
           MAX(d.transactions / l.tx_per_labor_hour, l.open_hours * l.min_staff) AS needed_hours
    FROM daily_store_sales d
    JOIN stores s USING (store_id)
    JOIN labor_standards l ON l.format = s.format
    WHERE d.date >= '2025-01-01'
)
SELECT store_id, store_name, format,
       ROUND(AVG(staff_hours / needed_hours), 2)                          AS avg_coverage,
       ROUND(100.0 * AVG(staff_hours < 0.9 * needed_hours), 1)            AS pct_days_understaffed,
       ROUND(100.0 * AVG(staff_hours > 1.15 * needed_hours), 1)           AS pct_days_overstaffed,
       ROUND(SUM(MAX(staff_hours - 1.15 * needed_hours, 0) * hourly_wage), 0) AS excess_labor_cost,
       ROUND(AVG(avg_wait_minutes), 1)                                    AS avg_wait_minutes
FROM d
GROUP BY store_id
ORDER BY excess_labor_cost DESC;

-- name: ops_metrics_2025
-- Q5. Operational KPIs per store for the scorecard.
SELECT s.store_id, s.store_name, s.format, s.region,
       ROUND(AVG(d.customer_satisfaction), 2)              AS avg_csat,
       ROUND(AVG(d.avg_wait_minutes), 1)                   AS avg_wait_minutes,
       ROUND(AVG(d.waste_pct), 2)                          AS avg_waste_pct,
       ROUND(SUM(d.revenue) / SUM(d.staff_hours), 0)       AS sales_per_labor_hour,
       ROUND(SUM(d.revenue) / s.size_sqft, 0)              AS sales_per_sqft
FROM daily_store_sales d JOIN stores s USING (store_id)
WHERE d.date >= '2025-01-01'
GROUP BY s.store_id
ORDER BY s.store_id;
