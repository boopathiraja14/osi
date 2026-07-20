-- template: scenario_full_profile
-- Single-scenario "360 view": scenario metadata + latest assessment +
-- controls + fitted distribution + register entry, in one row per source
-- table (returned as separate result sets is preferable; this variant joins
-- into one wide row for the *latest* assessment/params/register only).
SELECT
    s.scenario_id,
    s.title,
    s.description,
    s.owner,
    s.status,
    et.level1_name  AS event_type,
    bl.level1_name  AS business_line,
    la.frequency_estimate_per_year,
    la.severity_min,
    la.severity_likely,
    la.severity_max,
    la.inherent_or_residual,
    lp.frequency_distribution,
    lp.severity_distribution,
    rr.residual_risk_rating,
    rr.expected_annual_loss,
    rr.unexpected_loss_var_99_9,
    rr.risk_appetite_status
FROM scenario_inventory s
JOIN event_type_taxonomy et ON et.event_type_id = s.event_type_id
JOIN business_line_taxonomy bl ON bl.business_line_id = s.business_line_id
LEFT JOIN (
    SELECT * FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY scenario_id ORDER BY assessment_date DESC) rn
        FROM scenario_assessment
    ) WHERE rn = 1
) la ON la.scenario_id = s.scenario_id
LEFT JOIN (
    SELECT * FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY scenario_id ORDER BY fit_date DESC) rn
        FROM loss_distribution_parameters
    ) WHERE rn = 1
) lp ON lp.scenario_id = s.scenario_id
LEFT JOIN (
    SELECT * FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY scenario_id ORDER BY last_reviewed DESC) rn
        FROM risk_register
    ) WHERE rn = 1
) rr ON rr.scenario_id = s.scenario_id
WHERE s.scenario_id = $scenario_id;
