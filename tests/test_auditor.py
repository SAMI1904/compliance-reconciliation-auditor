"""Unit tests for reconciler, NLP compliance checker, and SQLite audit queries."""

from pathlib import Path
import unittest

from src.compliance_checker import review_client_documents
from src.reconciler import reconcile_feeds
from src.run_audit import run_audit_pipeline


ROOT = Path(__file__).resolve().parent.parent


class TestComplianceReconciliationAuditor(unittest.TestCase):
    def test_reconciler_detects_variance_missing_and_duplicate(self) -> None:
        results = reconcile_feeds(
            ROOT / "data" / "internal_ledger.csv",
            ROOT / "data" / "external_feed.csv",
            sla_hours=24,
        )
        by_ref = {r.tx_ref: r for r in results}
        self.assertEqual(by_ref["TX-9001"].status, "MATCHED")
        self.assertEqual(by_ref["TX-9002"].break_type, "AMOUNT_VARIANCE")
        self.assertEqual(by_ref["TX-9002"].amount_variance, 150.0)
        self.assertEqual(by_ref["TX-9003"].break_type, "MISSING_EXTERNAL")
        self.assertTrue(by_ref["TX-9003"].sla_breached)
        self.assertEqual(by_ref["TX-9006"].break_type, "DUPLICATE_REF")
        self.assertEqual(by_ref["TX-9010"].break_type, "MISSING_INTERNAL")

    def test_nlp_compliance_checker_flags_violations(self) -> None:
        findings = review_client_documents(ROOT / "data" / "client_docs.json")
        by_doc = {f.doc_id: f for f in findings}
        self.assertTrue(by_doc["DOC-CH-01"].audit_passed)
        self.assertFalse(by_doc["DOC-CH-02"].audit_passed)
        self.assertIn("POLICY_BYPASS_LANGUAGE", by_doc["DOC-CH-02"].findings)
        self.assertIn("PROHIBITED_GUARANTEED_RETURN_CLAIM", by_doc["DOC-UK-03"].findings)
        self.assertIn("EXPIRED_KYC_RECORD", by_doc["DOC-UK-03"].findings)
        self.assertTrue(by_doc["DOC-UK-03"].requires_hitl)

    def test_sql_pipeline_returns_scorecard(self) -> None:
        output = run_audit_pipeline(
            ROOT / "data" / "internal_ledger.csv",
            ROOT / "data" / "external_feed.csv",
            ROOT / "data" / "client_docs.json",
            ROOT / "sql" / "audit_queries.sql",
        )
        sc = output["sql_scorecard"]
        self.assertEqual(sc["recon_summary"]["total_transactions"], 10)
        self.assertEqual(sc["recon_summary"]["matched_count"], 5)
        self.assertEqual(sc["recon_summary"]["break_count"], 5)
        self.assertTrue(len(sc["break_pareto"]) >= 3)
        self.assertTrue(len(sc["compliance_by_market"]) >= 2)


if __name__ == "__main__":
    unittest.main()
