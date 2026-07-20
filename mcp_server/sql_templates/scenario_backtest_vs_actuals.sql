-- template: scenario_backtest_vs_actuals
-- Compares each scenario's assessed severity range (min/likely/max) against
-- actual internal loss events linked to that scenario, to test whether
-- expert-judgment estimates are being validated or breached by experience.
SELECT
    a.scenario_id,
    s.title,
    a.severity_min,
    a.severity_likely,
    a.severity_max,
    a.inherent_or_residual,
    COUNT(e.event_id)                AS actual_event_count,
    MIN(e.net_loss_amount)           AS actual_min_loss,
    AVG(e.net_loss_amount)           AS actual_avg_loss,
    MAX(e.net_loss_amount)           AS actual_max_loss,
    MAX(e.net_loss_amount) > a.severity_max AS exceeds_assessed_max
FROM scenario_assessment a
JOIN scenario_inventory s ON s.scenario_id = a.scenario_id
LEFT JOIN internal_loss_events e
       ON e.scenario_id = a.scenario_id
      AND e.occurrence_date >= $lookback_start_date
WHERE a.inherent_or_residual = $risk_lens
GROUP BY 1, 2, 3, 4, 5, 6
ORDER BY exceeds_assessed_max DESC, actual_max_loss DESC;
