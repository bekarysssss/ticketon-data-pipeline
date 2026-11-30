-- Demo queries for the defence. Run: sqlite3 data/output.db < sql/analytical_queries.sql

-- 1. Total number of events
SELECT COUNT(*) AS total_events FROM events;

-- 2. Events grouped by city
SELECT city, COUNT(*) AS events FROM events GROUP BY city ORDER BY events DESC;

-- 3. Events grouped by category
SELECT category, COUNT(*) AS events FROM events GROUP BY category ORDER BY events DESC;

-- 4. Average known ticket price (NULL prices are ignored by AVG)
SELECT ROUND(AVG(price), 2) AS avg_price_kzt, COUNT(price) AS events_with_price FROM events;

-- 5. Minimum and maximum known ticket price
SELECT MIN(price) AS min_price, MAX(price) AS max_price FROM events;

-- 6. Ten events with the highest known price
SELECT title, city, start_date, price, currency FROM events
WHERE price IS NOT NULL ORDER BY price DESC LIMIT 10;

-- 7. Duplicate check (must return zero rows)
SELECT event_id, COUNT(*) AS c FROM events GROUP BY event_id HAVING c > 1;
SELECT event_url, COUNT(*) AS c FROM events GROUP BY event_url HAVING c > 1;

-- 8. Events with unknown price
SELECT COUNT(*) AS unknown_price FROM events WHERE price IS NULL;
