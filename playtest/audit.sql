-- 데이터베이스는 로컬 실습 폴더의 attempts.db를 읽기 전용으로 엽니다.
-- 먼저 대시보드에서 새로고침하면 만료된 참여 기록이 정리됩니다.
-- 조회 기간은 대시보드와 동일하게 아래 '-6 days'를 14일이면 '-13 days', 30일이면 '-29 days'로 바꿉니다.
WITH recent AS (
    SELECT *
    FROM sk_attempts
    WHERE date(started_at, 'unixepoch', '+9 hours') >= date('now', '+9 hours', '-6 days')
      AND started_at <= CAST(strftime('%s', 'now') AS INTEGER)
)
SELECT stage,
       COUNT(*) AS attempts,
       COUNT(DISTINCT browser) AS browsers,
       COUNT(CASE WHEN outcome = 'clear' THEN 1 END) AS clears,
       COUNT(CASE WHEN outcome = 'restart' THEN 1 END) AS restarts,
       COUNT(CASE WHEN outcome = 'switch' THEN 1 END) AS switches,
       COUNT(CASE WHEN outcome IS NULL THEN 1 END) AS unfinished,
       ROUND(100.0 * COUNT(CASE WHEN outcome = 'clear' THEN 1 END) / COUNT(*), 1) AS clear_rate,
       ROUND(AVG(CASE WHEN outcome = 'clear' THEN seconds END), 1) AS avg_clear_s,
       ROUND(AVG(CASE WHEN outcome = 'clear' THEN hints END), 1) AS avg_hints,
       COUNT(CASE WHEN buffer_uses > 0 THEN 1 END) AS buffer_attempts,
       COUNT(CASE WHEN batch_adds > 0 THEN 1 END) AS batch_attempts,
       COUNT(CASE WHEN batch_clear = 1 THEN 1 END) AS batch_clears,
       COALESCE(SUM(buffer_uses),0) AS buffer_moves,
       COALESCE(SUM(batch_adds),0) AS batch_presses
FROM recent GROUP BY stage ORDER BY stage;

-- 다음 두 쿼리의 기대값은 각각 0행입니다.
SELECT attempt_id, COUNT(*) AS duplicates FROM sk_attempts
GROUP BY attempt_id HAVING COUNT(*) > 1;

SELECT a.stage, COUNT(*) AS orphaned FROM sk_attempts AS a
LEFT JOIN sk_browsers AS b ON a.browser = b.browser
WHERE b.browser IS NULL GROUP BY a.stage;
