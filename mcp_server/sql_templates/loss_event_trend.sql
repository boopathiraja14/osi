-- template: loss_event_trend
-- Aggregates internal loss events into a period trend (monthly/quarterly/
-- yearly, controlled by $date_trunc_unit) by event type and business line,
-- for trend charts and MI packs.
SELECT
    DATE_TRUNC($date_trunc_unit, e.occurrence_date) AS period,
    e.event_type_id,
    e.business_line_id,
    COUNT(*)                 AS event_count,
    SUM(e.gross_loss_amount) AS total_gross_loss,
    SUM(e.net_loss_amount)   AS total_net_loss,
    AVG(e.net_loss_amount)   AS avg_net_loss
FROM internal_loss_events e
WHERE e.occurrence_date >= $start_date
  AND e.occurrence_date <  $end_date
  AND ($event_type_id    IS NULL OR e.event_type_id    = $event_type_id)
  AND ($business_line_id IS NULL OR e.business_line_id = $business_line_id)
GROUP BY 1, 2, 3
ORDER BY 1, total_net_loss DESC;
