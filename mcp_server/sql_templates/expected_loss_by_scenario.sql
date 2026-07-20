-- template: expected_loss_by_scenario
-- Computes expected annual loss (EL) and a simple unexpected-loss proxy per
-- scenario from the fitted loss distribution parameters, joined to scenario
-- metadata. Uses mean-of-lognormal as the severity expectation.
SELECT
    s.scenario_id,
    s.title,
    s.event_type_id,
    s.business_line_id,
    p.frequency_lambda                                            AS annual_frequency,
    EXP(p.severity_mu + (p.severity_sigma * p.severity_sigma) / 2) AS mean_severity,
    p.frequency_lambda
        * EXP(p.severity_mu + (p.severity_sigma * p.severity_sigma) / 2) AS expected_annual_loss,
    p.fit_date
FROM scenario_inventory s
JOIN loss_distribution_parameters p ON p.scenario_id = s.scenario_id
WHERE s.status = 'approved'
  AND ($business_line_id IS NULL OR s.business_line_id = $business_line_id)
  AND ($event_type_id    IS NULL OR s.event_type_id    = $event_type_id)
ORDER BY expected_annual_loss DESC
LIMIT $limit;
