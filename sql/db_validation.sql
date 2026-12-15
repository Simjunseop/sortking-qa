-- SortKing DB Integrity Verification
-- Expected result: 0 violations

-- DB-001: Duplicate usernames
SELECT username, COUNT(*) AS cnt
FROM users
GROUP BY username
HAVING COUNT(*) > 1;

-- DB-002: Duplicate stage progress
SELECT user_id, stage, COUNT(*) AS cnt
FROM progress
GROUP BY user_id, stage
HAVING COUNT(*) > 1;

-- DB-003: Records without progress
SELECT r.user_id, r.stage
FROM records r
LEFT JOIN progress p
    ON r.user_id = p.user_id
    AND r.stage = p.stage
WHERE p.user_id IS NULL;

-- DB-004: Invalid record values
SELECT *
FROM records
WHERE stage NOT BETWEEN 1 AND 60
   OR score NOT BETWEEN 0 AND 1000000
   OR moves NOT BETWEEN 0 AND 1000000
   OR elapsed NOT BETWEEN 0 AND 86400;

-- DB-005: Orphan records
SELECT r.user_id, r.stage
FROM records r
LEFT JOIN users u ON r.user_id = u.id
WHERE u.id IS NULL;

-- DB-006: Ranking limit fixture
-- Expected result in the original test DB: stage 58, 101 records
SELECT r.stage, COUNT(*) AS total_records
FROM records r
JOIN users u ON r.user_id = u.id
WHERE u.username GLOB 'lim_*'
GROUP BY r.stage;
