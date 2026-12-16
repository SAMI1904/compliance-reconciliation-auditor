# Compliance & Reconciliation Auditor

> **Automated internal-ledger vs external-feed reconciliation, NLP compliance document screening, and SQLite SQL audit control scorecard.**

Combines rapid Python NLP compliance prototyping with quantitative reconciliation & audit-readiness control plans.

---

## Architecture

```mermaid
flowchart LR
    I["Internal Ledger CSV"] --> R["Reconciler Engine<br/>(Variance, Missing, Duplicate, SLA)"]
    E["External Custodian / Rail CSV"] --> R
    D["Client Onboarding Packets JSON"] --> N["NLP Compliance Checker<br/>(KYC Age, UBO, Prohibited Language)"]
    R --> S["In-Memory SQLite + audit_queries.sql"]
    N --> S
    S --> O["Executive Audit & Control Scorecard"]
```

---

## Quickstart

Requires Python 3.10+ (standard library `sqlite3`, `csv`, `json`, `re` only).

```bash
# Run end-to-end reconciliation + NLP compliance audit + SQL scorecard
python -m src.run_audit

# Run unit test suite
python -m unittest discover -s tests -v
```

---

> **Confidentiality & Synthetic Data Notice:** All ledger entries, external rail feeds, and client compliance files are 100% synthetic datasets created from scratch with zero proprietary employer or client data.
