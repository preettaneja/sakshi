# Proposed ward-level pilot: Indore, Madhya Pradesh

**Goal:** show in one or two wards that inspection records for municipal assets can be trusted by citizens, engineers
and auditors without trusting any single office or server.

## Scope (90 days, 1 to 2 wards)

| Asset class | What is inspected | Deadline rule enforced by the ledger |
|---|---|---|
| **Storm drains** | Silt and blockage checks before and during the monsoon | Score 1 (blocked) opens a critical defect: 48 h to repair |
| **Streetlights** | Dark clusters and lamp failures | Score 2 opens a major defect: 7 days |
| **Road repair** | Potholes and carriageway condition | Same SLA. A signed repair record by an engineer closes it |

Each asset gets a printed QR label (`/api/qr/<asset>.svg`). A citizen who scans it lands on the public verify page
and sees, in Hindi and English, whether the latest inspection is genuine and when a defect is due.

## Roles

- **Ward inspectors** (5 to 10 phones): sign inspections offline in the field.
- **Engineers**: sign repair records that close defects.
- **Ward officer (admin)**: enrols phones, revokes lost ones, holds the admin token.
- **Independent witness** (an auditor, a university or a civil-society group): runs `tools/witness.py` or the scheduled workflow so checkpoint hashes are kept outside the municipality.
- **Citizens**: scan labels, verify records, file unsigned reports.

## Plan

| Weeks | Work |
|---|---|
| 0 to 2 | Deploy one server. Register assets with coordinates. Print QR labels. Train inspectors (30 minutes). |
| 3 to 10 | Normal operation. Weekly review of risk flags. Daily automatic sealing. |
| 11 to 13 | Audit with `verifier.py` by the independent witness. Publish results. |

## Success measures

- Share of records synced within 24 h of inspection.
- Share of defects closed inside their deadline, and number overdue in public view.
- Risk flags reviewed by a supervisor, and how many led to a re-inspection.
- QR verifications and citizen reports per ward.
- Independent audits that pass with no unexplained problem.

## Needs from the municipality

A named admin, a list of assets with coordinates, phones for inspectors, permission to display QR labels, and a
public commitment to the deadline rules. Not yet in scope: integration with existing grievance or ERP systems.
