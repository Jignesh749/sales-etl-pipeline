-- name: monthly_revenue_by_category
SELECT d.year, d.month, p.category,
       ROUND(SUM(f.net_amount), 2)              AS revenue,
       COUNT(DISTINCT f.order_id)               AS orders
FROM fact_sales f
JOIN dim_date d    ON d.date_key = f.date_key
JOIN dim_product p ON p.product_key = f.product_key
GROUP BY d.year, d.month, p.category
ORDER BY d.year, d.month, revenue DESC;

-- name: province_summary
SELECT c.province,
       ROUND(SUM(f.net_amount), 2)                          AS revenue,
       COUNT(DISTINCT f.order_id)                           AS orders,
       ROUND(SUM(f.net_amount) / COUNT(DISTINCT f.order_id), 2) AS avg_order_value
FROM fact_sales f
JOIN dim_customer c ON c.customer_key = f.customer_key
GROUP BY c.province
ORDER BY revenue DESC;

-- name: weekend_vs_weekday
SELECT CASE d.is_weekend WHEN 1 THEN 'weekend' ELSE 'weekday' END AS day_type,
       COUNT(DISTINCT d.date_key)                                        AS days,
       ROUND(SUM(f.net_amount) / COUNT(DISTINCT d.date_key), 2)          AS revenue_per_day
FROM fact_sales f
JOIN dim_date d ON d.date_key = f.date_key
GROUP BY day_type;

-- name: return_rate_by_category
SELECT p.category,
       ROUND(100.0 * SUM(CASE WHEN f.is_return = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS return_line_pct
FROM fact_sales f
JOIN dim_product p ON p.product_key = f.product_key
GROUP BY p.category
ORDER BY return_line_pct DESC;

-- name: top_customers_running_total
WITH spend AS (
    SELECT c.customer_id, ROUND(SUM(f.net_amount), 2) AS revenue
    FROM fact_sales f JOIN dim_customer c ON c.customer_key = f.customer_key
    GROUP BY c.customer_id
)
SELECT customer_id, revenue,
       RANK() OVER (ORDER BY revenue DESC)                                   AS rnk,
       ROUND(100.0 * SUM(revenue) OVER (ORDER BY revenue DESC) / SUM(revenue) OVER (), 2) AS cumulative_pct
FROM spend
ORDER BY revenue DESC
LIMIT 10;
