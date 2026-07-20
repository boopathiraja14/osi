-- template: external_benchmark_comparison
-- For a given event type (and optionally business line), compares the
-- internal scenario severity_max estimates against the distribution of
-- externally-scaled loss amounts, to sanity-check whether internal tail
-- estimates are conservative relative to industry experience.
SELECT
    et.level1_name,
    s.scenario_id,
    s.title,
    a.severity_max AS internal_assessed_max,
    ext_stats.p50_external_scaled_loss,
    ext_stats.p90_external_scaled_loss,
    ext_stats.p99_external_scaled_loss,
    ext_stats.external_event_count
FROM scenario_inventory s
JOIN event_type_taxonomy et ON et.event_type_id = s.event_type_id
JOIN scenario_assessment a ON a.scenario_id = s.scenario_id AND a.inherent_or_residual = 'inherent'
JOIN (
    SELECT
        event_type_id,
        business_line_id,
        COUNT(*) AS external_event_count,
        QUANTILE_CONT(loss_amount_usd * COALESCE(scaling_factor, 1), 0.50) AS p50_external_scaled_loss,
        QUANTILE_CONT(loss_amount_usd * COALESCE(scaling_factor, 1), 0.90) AS p90_external_scaled_loss,
        QUANTILE_CONT(loss_amount_usd * COALESCE(scaling_factor, 1), 0.99) AS p99_external_scaled_loss
    FROM external_loss_reference
    GROUP BY 1, 2
) ext_stats
  ON ext_stats.event_type_id = s.event_type_id
 AND (ext_stats.business_line_id = s.business_line_id OR $ignore_business_line = TRUE)
WHERE s.event_type_id = $event_type_id
ORDER BY internal_assessed_max ASC;
