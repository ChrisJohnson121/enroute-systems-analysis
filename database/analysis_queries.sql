-- EnRoute analysis queries
-- Load schema.sql, sample_data.sql and analytics_data.sql first

USE enroute;

-- 1. When is demand highest?

SELECT DAYNAME(Requested_At) AS ride_day, COUNT(*) AS rides
FROM Ride
GROUP BY DAYNAME(Requested_At)
ORDER BY rides DESC;

SELECT HOUR(Requested_At) AS ride_hour, COUNT(*) AS rides
FROM Ride
GROUP BY HOUR(Requested_At)
ORDER BY rides DESC;

-- Saturday is the busiest day (2,294 rides) and 6 PM is the busiest hour (768).
-- Evenings and Saturdays need the most drivers.


-- 2. How much is revenue growing each month?
-- December isn't included because the data stops on the 6th

SELECT MONTH(Requested_At) AS ride_month, SUM(Amount) AS revenue
FROM Ride AS r
JOIN Payment AS p ON p.Ride_ID = r.Ride_ID
WHERE Payment_Status = 'Completed'
AND Requested_At < '2026-12-01'
GROUP BY ride_month
ORDER BY ride_month;

-- Revenue went up every month, from $20,193 in June to $29,270 in November (45%).


-- 3. How much money is lost to canceled rides?

SELECT COUNT(*) AS canceled_rides, SUM(Fare) AS lost_fares
FROM Ride
WHERE Ride_Status = 'Canceled';

-- 864 canceled rides worth $17,129.82. Some of those customers may have
-- booked again, so the real loss is probably lower.


-- 4. Which drivers have low ratings but a lot of rides?
-- LEFT JOIN because not every ride gets rated

SELECT e.Emp_ID, Emp_FName, Emp_LName, COUNT(*) AS rides, ROUND(AVG(Score), 2) AS avg_rating
FROM Employee AS e
JOIN Ride AS r ON r.Emp_ID = e.Emp_ID
LEFT JOIN Rating AS rt ON rt.Ride_ID = r.Ride_ID
WHERE Ride_Status = 'Completed'
GROUP BY e.Emp_ID, Emp_FName, Emp_LName
HAVING rides >= 100 AND avg_rating < 4
ORDER BY avg_rating;

-- average rating across all rated rides, for comparison
SELECT ROUND(AVG(Score), 2) AS avg_rating_all_rides
FROM Rating;

-- 5 drivers are between 3.62 and 3.72. The average for all rides is 4.25.


-- 5. How much revenue comes from the top 10% of customers?
-- 365 customers have a completed payment, so the top 10% is 37 (rounded up)

-- total revenue
SELECT SUM(Amount) AS total_revenue
FROM Payment
WHERE Payment_Status = 'Completed';

-- revenue from the top 37 customers
SELECT SUM(total_spent) AS top_revenue
FROM (
    SELECT Cust_ID, SUM(Amount) AS total_spent
    FROM Ride AS r
    JOIN Payment AS p ON p.Ride_ID = r.Ride_ID
    WHERE Payment_Status = 'Completed'
    GROUP BY Cust_ID
    ORDER BY total_spent DESC
    LIMIT 37
) AS top_customers;

-- $80,207.93 out of $153,238.33, so 37 customers bring in about 52% of the revenue.


-- 6. Do game and concert days get more rides?
-- Only comparing Saturdays, since weekends are already busier
-- Event dates are from generate_data.py

SELECT
    CASE WHEN DATE(Requested_At) IN (
        '2026-06-13', '2026-06-20', '2026-07-04', '2026-07-18',
        '2026-08-08', '2026-08-22', '2026-09-19', '2026-10-24',
        '2026-11-07', '2026-11-14', '2026-11-21', '2026-12-05'
    ) THEN 'Event' ELSE 'Normal' END AS saturday_type,
    COUNT(*) / COUNT(DISTINCT DATE(Requested_At)) AS rides_per_day
FROM Ride
WHERE DAYNAME(Requested_At) = 'Saturday'
GROUP BY saturday_type;

-- About 126 rides on event Saturdays and 52 on normal ones, so more than double.
