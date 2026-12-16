"""Automated internal-ledger vs external-custodian/payment-rail reconciler."""

from collections import Counter
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List


@dataclass(frozen=True)
class LedgerEntry:
    """Single transaction record from internal ledger or external feed."""

    tx_ref: str
    client_id: str
    currency: str
    amount: float
    age_hours: int


@dataclass(frozen=True)
class ReconciliationResult:
    """Reconciliation status and break classification for one transaction reference."""

    tx_ref: str
    client_id: str
    status: str  # MATCHED | BREAK
    break_type: str  # NONE | AMOUNT_VARIANCE | MISSING_EXTERNAL | MISSING_INTERNAL | DUPLICATE_REF
    amount_variance: float
    age_hours: int
    sla_breached: bool
    root_cause_tag: str


def _load_entries(csv_path: Path) -> List[LedgerEntry]:
    entries: List[LedgerEntry] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            entries.append(
                LedgerEntry(
                    tx_ref=row["tx_ref"].strip(),
                    client_id=row["client_id"].strip(),
                    currency=row["currency"].strip(),
                    amount=float(row["amount"]),
                    age_hours=int(row["age_hours"]),
                )
            )
    return entries


def reconcile_feeds(
    internal_csv: Path,
    external_csv: Path,
    sla_hours: int = 24,
    tolerance: float = 0.01,
) -> List[ReconciliationResult]:
    """Match internal ledger against external feed and tag root-cause breaks."""
    internal_rows = _load_entries(internal_csv)
    external_rows = _load_entries(external_csv)

    int_counts = Counter(r.tx_ref for r in internal_rows)
    ext_counts = Counter(r.tx_ref for r in external_rows)

    int_map: Dict[str, LedgerEntry] = {r.tx_ref: r for r in internal_rows}
    ext_map: Dict[str, LedgerEntry] = {r.tx_ref: r for r in external_rows}
    all_refs = sorted(set(int_map.keys()) | set(ext_map.keys()))

    results: List[ReconciliationResult] = []
    for ref in all_refs:
        i_row = int_map.get(ref)
        e_row = ext_map.get(ref)

        if int_counts[ref] > 1 or ext_counts[ref] > 1:
            base = i_row or e_row
            assert base is not None
            results.append(
                ReconciliationResult(
                    tx_ref=ref,
                    client_id=base.client_id,
                    status="BREAK",
                    break_type="DUPLICATE_REF",
                    amount_variance=0.0,
                    age_hours=base.age_hours,
                    sla_breached=base.age_hours > sla_hours,
                    root_cause_tag="IDEMPOTENCY_DUPLICATE",
                )
            )
            continue

        if i_row is not None and e_row is None:
            results.append(
                ReconciliationResult(
                    tx_ref=ref,
                    client_id=i_row.client_id,
                    status="BREAK",
                    break_type="MISSING_EXTERNAL",
                    amount_variance=round(i_row.amount, 2),
                    age_hours=i_row.age_hours,
                    sla_breached=i_row.age_hours > sla_hours,
                    root_cause_tag="UNSETTLED_OUTBOUND_INSTRUCTION",
                )
            )
            continue

        if e_row is not None and i_row is None:
            results.append(
                ReconciliationResult(
                    tx_ref=ref,
                    client_id=e_row.client_id,
                    status="BREAK",
                    break_type="MISSING_INTERNAL",
                    amount_variance=round(-e_row.amount, 2),
                    age_hours=e_row.age_hours,
                    sla_breached=e_row.age_hours > sla_hours,
                    root_cause_tag="UNBOOKED_EXTERNAL_CREDIT",
                )
            )
            continue

        assert i_row is not None and e_row is not None
        diff = round(i_row.amount - e_row.amount, 2)
        age = max(i_row.age_hours, e_row.age_hours)
        if abs(diff) > tolerance:
            results.append(
                ReconciliationResult(
                    tx_ref=ref,
                    client_id=i_row.client_id,
                    status="BREAK",
                    break_type="AMOUNT_VARIANCE",
                    amount_variance=diff,
                    age_hours=age,
                    sla_breached=age > sla_hours,
                    root_cause_tag="FX_OR_FEE_POSTING_MISMATCH",
                )
            )
        else:
            results.append(
                ReconciliationResult(
                    tx_ref=ref,
                    client_id=i_row.client_id,
                    status="MATCHED",
                    break_type="NONE",
                    amount_variance=0.0,
                    age_hours=age,
                    sla_breached=False,
                    root_cause_tag="MATCHED",
                )
            )

    return results
