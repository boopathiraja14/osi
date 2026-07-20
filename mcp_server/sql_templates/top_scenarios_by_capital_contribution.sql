-- template: top_scenarios_by_capital_contribution
-- Ranks scenarios by their allocated operational risk capital contribution,
-- surfacing residual risk rating and appetite status for committee reporting.
SELECT
    r.scenario_id,
    s.title,
    s.business_line_id,
    r.residual_risk_rating,
    r.expected_annual_loss,
    r.unexpected_loss_var_99_9,
    r.capital_contribution,
    r.risk_appetite_status,
    r.last_reviewed
FROM risk_register r
JOIN scenario_inventory s ON s.scenario_id = r.scenario_id
WHERE ($appetite_status IS NULL OR r.risk_appetite_status = $appetite_status)
ORDER BY r.capital_contribution DESC
LIMIT $limit;
