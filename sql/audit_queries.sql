-- SQLite-compatible Audit & Control Tower queries

-- 1. Reconciliation SLA & Break Summary
SELECT
    COUNT(*) AS total_transactions,
    SUM(CASE WHEN status = 'MATCHED' THEN 1 ELSE 0 END) AS matched_count,
    SUM(CASE WHEN status = 'BREAK' THEN 1 ELSE 0 END) AS break_count,
    ROUND(100.0 * SUM(CASE WHEN sla_breached = 0 THEN 1 ELSE 0 END) / COUNT(*), 1) AS sla_adherence_pct
FROM reconciliation_results;

-- 2. Pareto Root-Cause Breakdown for Breaks
SELECT
    break_type,
    root_cause_tag,
    COUNT(*) AS break_count,
    ROUND(SUM(ABS(amount_variance)), 2) AS gross_variance_exposure
FROM reconciliation_results
WHERE status = 'BREAK'
GROUP BY break_type, root_cause_tag
ORDER BY break_count DESC, gross_variance_exposure DESC;

-- 3. Compliance Document Audit Readiness by Market
SELECT
    market,
    COUNT(*) AS total_packets,
    SUM(CASE WHEN audit_passed = 1 THEN 1 ELSE 0 END) AS passed_packets,
    ROUND(100.0 * SUM(CASE WHEN audit_passed = 1 THEN 1 ELSE 0 END) / COUNT(*), 1) AS audit_readiness_pct,
    SUM(CASE WHEN requires_hitl = 1 THEN 1 ELSE 0 END) AS hitl_escalations
FROM compliance_findings
GROUP BY market
ORDER BY audit_readiness_pct ASC;
