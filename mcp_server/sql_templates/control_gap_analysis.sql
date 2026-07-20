-- template: control_gap_analysis
-- Finds scenarios whose mitigating controls are rated weak (ineffective or
-- partially_effective on design or operating effectiveness), or that have
-- not been tested since a cutoff date. Useful for prioritizing remediation.
SELECT
    s.scenario_id,
    s.title,
    c.control_id,
    c.control_name,
    c.control_type,
    c.design_effectiveness,
    c.operating_effectiveness,
    c.last_tested_date,
    c.owner
FROM control_assessment c
JOIN scenario_inventory s ON s.scenario_id = c.scenario_id
WHERE (
        c.design_effectiveness IN ('ineffective', 'partially_effective')
     OR c.operating_effectiveness IN ('ineffective', 'partially_effective')
     OR c.last_tested_date < $stale_before_date
  )
  AND ($business_line_id IS NULL OR s.business_line_id = $business_line_id)
ORDER BY c.last_tested_date ASC NULLS FIRST;
