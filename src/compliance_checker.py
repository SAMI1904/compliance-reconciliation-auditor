"""NLP rule-and-pattern compliance document reviewer."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import List


@dataclass(frozen=True)
class ComplianceAuditFinding:
    """Structured compliance review result for a client onboarding/suitability packet."""

    doc_id: str
    client_id: str
    market: str
    risk_score: int  # 0-100
    audit_passed: bool
    requires_hitl: bool
    findings: List[str]


_PROHIBITED_PHRASES = (
    (r"guaranteed\s+return|risk[-\s]?free\s+yield", "PROHIBITED_GUARANTEED_RETURN_CLAIM", 40),
    (r"bypass\s+kyc|waive\s+ubo|skip\s+edd", "POLICY_BYPASS_LANGUAGE", 45),
    (r"cash\s+courier|unverified\s+third[-\s]?party", "HIGH_RISK_FUNDING_INDICATOR", 30),
)


def review_client_documents(docs_json: Path) -> List[ComplianceAuditFinding]:
    """Scan synthetic client onboarding files for disclosure gaps, expired KYC, and NLP risk phrases."""
    packets = json.loads(docs_json.read_text(encoding="utf-8"))
    results: List[ComplianceAuditFinding] = []

    for pkt in packets:
        findings: List[str] = []
        score = 0

        if not pkt.get("ubo_verified", False):
            findings.append("MISSING_UBO_VERIFICATION")
            score += 30
        if not pkt.get("disclosure_signed", False):
            findings.append("MISSING_MANDATORY_DISCLOSURE")
            score += 25
        if int(pkt.get("kyc_age_days", 0)) > 365:
            findings.append("EXPIRED_KYC_RECORD")
            score += 25

        narrative = str(pkt.get("advisor_notes", "")).lower()
        for pattern, tag, weight in _PROHIBITED_PHRASES:
            if re.search(pattern, narrative):
                findings.append(tag)
                score += weight

        capped_score = min(100, score)
        passed = len(findings) == 0
        requires_hitl = capped_score >= 25

        results.append(
            ComplianceAuditFinding(
                doc_id=str(pkt["doc_id"]),
                client_id=str(pkt["client_id"]),
                market=str(pkt["market"]),
                risk_score=capped_score,
                audit_passed=passed,
                requires_hitl=requires_hitl,
                findings=findings,
            )
        )

    return results
