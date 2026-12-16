"""End-to-end audit runner loading reconciliation + NLP findings into SQLite and running SQL queries."""

import argparse
from pathlib import Path
import sqlite3
from typing import Any, Dict, List

from src.compliance_checker import review_client_documents
from src.reconciler import reconcile_feeds


ROOT = Path(__file__).resolve().parent.parent


def run_audit_pipeline(
    internal_csv: Path,
    external_csv: Path,
    docs_json: Path,
    sql_path: Path,
) -> Dict[str, Any]:
    """Execute reconciliation + NLP compliance checks and evaluate SQL audit control queries."""
    recon = reconcile_feeds(internal_csv, external_csv)
    comp = review_client_documents(docs_json)

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE reconciliation_results (
            tx_ref TEXT,
            client_id TEXT,
            status TEXT,
            break_type TEXT,
            amount_variance REAL,
            age_hours INTEGER,
            sla_breached INTEGER,
            root_cause_tag TEXT
        )
        """
    )
    cur.executemany(
        "INSERT INTO reconciliation_results VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                r.tx_ref,
                r.client_id,
                r.status,
                r.break_type,
                r.amount_variance,
                r.age_hours,
                1 if r.sla_breached else 0,
                r.root_cause_tag,
            )
            for r in recon
        ],
    )

    cur.execute(
        """
        CREATE TABLE compliance_findings (
            doc_id TEXT,
            client_id TEXT,
            market TEXT,
            risk_score INTEGER,
            audit_passed INTEGER,
            requires_hitl INTEGER,
            findings TEXT
        )
        """
    )
    cur.executemany(
        "INSERT INTO compliance_findings VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (
                c.doc_id,
                c.client_id,
                c.market,
                c.risk_score,
                1 if c.audit_passed else 0,
                1 if c.requires_hitl else 0,
                ",".join(c.findings),
            )
            for c in comp
        ],
    )

    raw_sql = sql_path.read_text(encoding="utf-8")
    select_queries = [
        stmt for stmt in (s.strip() for s in raw_sql.split(";")) if "SELECT" in stmt.upper()
    ]

    query_outputs: List[List[Dict[str, Any]]] = []
    for q in select_queries:
        rows = [dict(row) for row in cur.execute(q).fetchall()]
        query_outputs.append(rows)

    conn.close()
    return {
        "reconciliation_records": recon,
        "compliance_findings": comp,
        "sql_scorecard": {
            "recon_summary": query_outputs[0][0] if len(query_outputs) > 0 and query_outputs[0] else {},
            "break_pareto": query_outputs[1] if len(query_outputs) > 1 else [],
            "compliance_by_market": query_outputs[2] if len(query_outputs) > 2 else [],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Compliance & Reconciliation Audit Scorecard.")
    parser.add_argument("--internal", type=Path, default=ROOT / "data" / "internal_ledger.csv")
    parser.add_argument("--external", type=Path, default=ROOT / "data" / "external_feed.csv")
    parser.add_argument("--docs", type=Path, default=ROOT / "data" / "client_docs.json")
    parser.add_argument("--sql", type=Path, default=ROOT / "sql" / "audit_queries.sql")
    args = parser.parse_args()

    result = run_audit_pipeline(args.internal, args.external, args.docs, args.sql)
    sc = result["sql_scorecard"]
    rs = sc["recon_summary"]

    print("=" * 78)
    print("COMPLIANCE & RECONCILIATION AUDITOR — EXECUTIVE CONTROL SCORECARD")
    print("=" * 78)
    print(
        f"Transactions: {rs.get('total_transactions', 0)} | Matched: {rs.get('matched_count', 0)} | "
        f"Breaks: {rs.get('break_count', 0)} | SLA Adherence: {rs.get('sla_adherence_pct', 0)}%"
    )
    print("\n--- Pareto Reconciliation Breaks ---")
    for row in sc["break_pareto"]:
        print(
            f"  {row['break_type']:<18} | {row['root_cause_tag']:<30} | "
            f"Count: {row['break_count']} | Exposure: ${row['gross_variance_exposure']:,.2f}"
        )

    print("\n--- Compliance Readiness by Market ---")
    for row in sc["compliance_by_market"]:
        print(
            f"  Market {row['market']:<4} | Packets: {row['total_packets']} | "
            f"Passed: {row['passed_packets']} ({row['audit_readiness_pct']}%) | "
            f"HITL Escalations: {row['hitl_escalations']}"
        )

    print("\n--- Flagged High-Risk Client Packets ---")
    for f in result["compliance_findings"]:
        if not f.audit_passed:
            print(
                f"  [{f.doc_id} | {f.client_id} | {f.market}] Risk={f.risk_score} "
                f"HITL={f.requires_hitl} -> {', '.join(f.findings)}"
            )


if __name__ == "__main__":
    main()
