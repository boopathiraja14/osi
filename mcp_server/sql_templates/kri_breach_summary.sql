-- template: kri_breach_summary
-- Latest reading per KRI, classified against its red/amber/green thresholds,
-- filtered to a status (e.g. only 'red') and optionally by scenario.
WITH latest AS (
    SELECT k.*,
           ROW_NUMBER() OVER (
               PARTITION BY k.kri_id ORDER BY k.measurement_date DESC
           ) AS rn
    FROM key_risk_indicators k
    WHERE ($scenario_id IS NULL OR k.scenario_id = $scenario_id)
)
SELECT
    kri_id,
    scenario_id,
    kri_name,
    current_value,
    threshold_green,
    threshold_amber,
    threshold_red,
    trend,
    measurement_date,
    CASE
        WHEN threshold_red   IS NOT NULL AND current_value >= threshold_red   THEN 'red'
        WHEN threshold_amber IS NOT NULL AND current_value >= threshold_amber THEN 'amber'
        ELSE 'green'
    END AS breach_status
FROM latest
WHERE rn = 1
  AND ($status_filter IS NULL OR (
        CASE
            WHEN threshold_red   IS NOT NULL AND current_value >= threshold_red   THEN 'red'
            WHEN threshold_amber IS NOT NULL AND current_value >= threshold_amber THEN 'amber'
            ELSE 'green'
        END
      ) = $status_filter)
ORDER BY breach_status, measurement_date DESC;
