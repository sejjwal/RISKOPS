# RISKOPS — Enterprise GRC & Risk Management Platform

**RISKOPS** is a working Governance, Risk and Compliance (GRC) platform built around a fictional company, **Nexora Technologies Pvt. Ltd.** (250 employees, cloud-hosted, preparing for an ISO/IEC 27001:2022 internal audit).

It is not a CRUD demo. It connects seven GRC modules through one SQLite database, applies real scoring and approval rules, enforces segregation of duties with four role personas, logs every change to an audit trail, and generates seven professional PDF deliverables from live data.

![Executive GRC dashboard](screenshots/01_dashboard.png)

---

## Table of contents

- [What this project shows](#what-this-project-shows)
- [The seven modules](#the-seven-modules)
- [PDF deliverables](#pdf-deliverables)
- [Roles and segregation of duties](#roles-and-segregation-of-duties)
- [GRC rules built into the platform](#grc-rules-built-into-the-platform)
- [Screenshots](#screenshots)
- [Project structure](#project-structure)
- [Run it on Kali Linux or Ubuntu](#run-it-on-kali-linux-or-ubuntu)
- [Demo walkthrough for interviews](#demo-walkthrough-for-interviews)
- [Tests](#tests)
- [Data and configuration](#data-and-configuration)
- [Notes and limitations](#notes-and-limitations)

---

## What this project shows

| Area | What is implemented |
|---|---|
| Risk management | 5×5 risk register, inherent and residual scoring, risk appetite test, treatment plans, CISO risk acceptance workflow |
| ISO 27001 compliance | 93 Annex A controls, implementation status and maturity, gap notes, evidence register, Statement of Applicability, NIST CSF 2.0 mapping |
| Third-party risk | 11 vendors, weighted 16-question security assessment, residual vendor risk rating, reassessment calendar, CISO conditional approval workflow |
| Internal audit | Audit programme, audit lifecycle, findings with root cause and classification, corrective actions, independent verification and closure |
| Policy management | Policy library, draft → review → CISO approval lifecycle, version history, review calendar, overdue review tracking |
| Remediation | One action register for risks, controls, vendors, policies and audit findings; owner-scoped progress updates; overdue tracking; completion evidence |
| Executive reporting | Live posture score, KPIs, heat map, coverage charts, audit and remediation status, priority attention list, recent activity, audit trail |
| Real deliverables | Seven ReportLab PDFs generated on demand from the live database, plus CSV exports and imports |

All company names, people, vendors, evidence and findings are fictional and were created for this portfolio project.

---

## The seven modules

1. **Executive GRC Dashboard** — Hero header with current persona, six KPI cards, residual risk heat map, GRC posture gauge (54.8/100 in the sample data, "Needs Improvement"), compliance by ISO theme, audit findings by status, open remediation by source, priority attention list, recent audit-trail entries, management summary, reports and deliverables, and the audit trail.
2. **Risk Assessment & Risk Register** — Filterable register, inherent and residual scores, risk appetite flags, risk detail, treatment plan, linked actions, new risk form, CSV import and export, heat map and analytics, and the CISO risk acceptance workflow.
3. **Compliance Management** — Control register, coverage and gap analysis, evidence library, Statement of Applicability, NIST CSF mapping, control detail with gap notes, and an update form that enforces evidence and maturity rules.
4. **Vendor Risk Management** — Vendor register, onboarding assessment, weighted questionnaire, score and rating, reassessment dates, findings, new vendor form, and CISO acceptance for High and Critical residual risk.
5. **Internal Audit** — Audit plan, audit lifecycle, findings register, finding detail, corrective actions, new audit and new finding forms, and auditor verification and closure.
6. **Policy Management** — Policy library, review calendar, policy document view, version history, new policy form, policy owner submission, CISO approval, return to draft, and new major revision.
7. **Remediation Tracking** — Unified action register, overdue and due-soon view, action detail, linked source record, progress and completion-evidence form, owner-scoped updates, and update history.

---

## PDF deliverables

All seven documents are generated from live data by `reports/pdf_reports.py`:

| # | Deliverable | File |
|---|---|---|
| 01 | Risk Assessment Report | `reports/generated/01_Risk_Assessment_Report.pdf` |
| 02 | Risk Treatment Plan | `reports/generated/02_Risk_Treatment_Plan.pdf` |
| 03 | ISO 27001 Control Assessment | `reports/generated/03_ISO_27001_Control_Assessment.pdf` |
| 04 | Vendor Security Assessment | `reports/generated/04_Vendor_Security_Assessment.pdf` |
| 05 | Internal Audit Report | `reports/generated/05_Internal_Audit_Report.pdf` |
| 06 | Statement of Applicability | `reports/generated/06_Statement_of_Applicability.pdf` |
| 07 | Management Summary Report | `reports/generated/07_Management_Summary_Report.pdf` |

You can download each PDF from **Dashboard → Reports & deliverables**. The vendor report can cover all vendors or one vendor. The audit report can cover all audits or one audit (the default is AUD-001). The Statement of Applicability is laid out in landscape.

---

## Roles and segregation of duties

There are no passwords. This is a demo, so the sidebar has an **Act as** selector. Each persona maps to a role with explicit permissions.

| Persona | Role | Can do | Cannot do |
|---|---|---|---|
| Aarav Mehta (default) | GRC Analyst | Manage risks, controls, evidence, vendors, policies and remediation; read-only audit view | Approve risk acceptance, approve vendors, approve policies, edit audits, verify findings |
| Priya Raman | CISO | All management permissions plus approve risk acceptance, approve or reject vendor acceptance, approve policies, manage audits and verify findings | — |
| Neha Kapoor | Risk Owner | Edit risks she owns and update remediation actions she owns | Edit other owners' items; approve anything; manage audits |
| Rohan Iyer | Internal Auditor | Plan and update audits, raise findings, create corrective actions, verify and close findings | Approve risk, vendor or policy decisions; edit non-audit modules |

Every mutation writes a row to `audit_log` with the actor, action, entity, old and new values, and timestamp. The dashboard **Audit trail** tab shows the log and offers a CSV export.

---

## GRC rules built into the platform

### Risk scoring

- Score = **likelihood × impact**, both on a 1–5 scale.
- Bands: **Low 1–4**, **Medium 5–9**, **High 10–14**, **Critical 15–25**.
- Residual score must be less than or equal to inherent score.
- A residual **High** or **Critical** risk is outside appetite.
- An **Accepted** risk needs a CISO-approved acceptance and a treatment summary. Pending acceptance does not close the exposure.
- Sample register starts with 16 risks, including R-001 Data breach (5×5 = 25), R-002 Vendor compromise (4×4 = 16), R-003 Weak access controls (4×5 = 20) and R-004 Backup failure (3×4 = 12).

### Controls and evidence

- 93 ISO/IEC 27001:2022 Annex A controls, mapped to NIST CSF 2.0 functions.
- Statuses: **Implemented**, **Partially Implemented**, **Not Implemented**, **Not Applicable**.
- **Implemented** needs maturity of at least 3 and a primary evidence reference.
- **Partially Implemented** and **Not Implemented** need gap notes.
- **Not Applicable** needs a Statement of Applicability justification and is excluded from coverage.
- Coverage = Implemented ÷ applicable controls (59.3% in the seed data: 51 of 86).
- Evidence records store title, source, collector, date, file name and SHA-256 fingerprint. In the demo the files are metadata-only records; no real client documents are stored.

### Vendors

- Each vendor is scored on 16 weighted due-diligence questions. Yes = 100%, Partial = 50%, No = 0%, N/A is excluded from the denominator.
- **Security score** is earned points ÷ possible points.
- **Residual vendor risk score** = 100 − security score. Rating bands: **Low < 25**, **Medium < 45**, **High < 65**, **Critical ≥ 65**.
- A vendor with **High** or **Critical** residual risk cannot be used until the CISO approves the acceptance; status moves to **Due Diligence → Conditional** after approval.
- Reassessment is due every **180 days** for High/Critical vendors and every **365 days** for Low/Medium vendors.
- Seeded pending acceptances: V-004 Lumen Analytics (High, 50.0%) and V-008 DevForge Tools (High, 56.6%).

### Internal audit

- Audit lifecycle: **Planned → Fieldwork → Reporting → Completed**. Completion needs a conclusion.
- Finding lifecycle: **Open → In Remediation → Ready for Verification → Closed**.
- A finding can be raised only during Fieldwork or Reporting. Major NC, Minor NC and Observation are supported; severity sets the default action priority.
- Findings need a root cause, criterion (for NCs), owner and due date.
- An auditor can raise a finding and create its corrective action in one step.
- An audit action becomes **Done** only at 100% with completion evidence. Done on an audit finding moves the finding to **Ready for Verification**.
- A vendor finding closes when its linked action is marked Done.
- Only an Internal Auditor or CISO can close a finding, and only from **Ready for Verification**.
- Closing a finding closes its Done actions. Reopening a Done action reverts an audit finding from Ready for Verification to In Remediation and a closed vendor finding back to In Remediation.

### Policies

- Lifecycle: **Draft → In Review → Approved** (CISO). The CISO can return a policy to Draft with comments.
- Only an approved policy gets a version snapshot; archived versions are kept in `policy_versions`.
- Starting a new revision creates the next major version in Draft while the approved version stays current until the new one is approved.
- Review state is calculated from the next review date and status: **Current**, **Due soon** (within 30 days) or **Overdue**.
- Seeded states include P-002 v2.0 Approved (v1.0 archived), P-003 Due soon, P-004 Overdue and P-008 In Review (awaiting CISO).

### Remediation

- One action register covers sources: Risk, Control, Audit finding, Vendor finding, Policy and Manual.
- Statuses: **Open, In Progress, Blocked, Done, Closed**.
- **Blocked** needs a progress note. **Done** needs 100% progress and completion evidence.
- **Closed** is reserved for verified findings or seeded history. Use **Done** to submit completion evidence.
- Risk Owners can update only actions they own; GRC Analyst and CISO can update all actions.
- Overdue = due date is in the past and status is not Done or Closed.

---

## Screenshots

| View | Screenshot |
|---|---|
| Executive dashboard | [01_dashboard.png](screenshots/01_dashboard.png) |
| Risk assessment and register | [02_risk_assessment.png](screenshots/02_risk_assessment.png) |
| Compliance management | [03_compliance.png](screenshots/03_compliance.png) |
| Vendor risk management | [04_vendor_risk.png](screenshots/04_vendor_risk.png) |
| Internal audit | [05_internal_audit.png](screenshots/05_internal_audit.png) |
| Policy management | [06_policies.png](screenshots/06_policies.png) |
| Remediation tracking | [07_remediation.png](screenshots/07_remediation.png) |
| Reports and deliverables | [08_reports_deliverables.png](screenshots/08_reports_deliverables.png) |

---

## Project structure

```text
riskops/
├── app.py                          # Streamlit entry point, sidebar, persona switch, page dispatch
├── requirements.txt                # Pinned Python dependencies
├── README.md
├── core/
│   ├── auth.py                     # Personas, roles and permission checks
│   ├── scoring.py                  # Pure scoring, classification and date rules
│   ├── workflows.py                # All mutations, approval rules and audit-trail writes
│   ├── metrics.py                  # Dashboard KPIs and posture score
│   ├── charts.py                   # Plotly heat map, donuts, bars and gauge
│   └── ui.py                       # Theme CSS and reusable HTML components
├── database/
│   ├── schema.sql                  # 15 tables and indexes
│   ├── db.py                       # SQLite helpers, schema init, reference numbers, logging
│   ├── seed.py                     # Loads the Nexora demo scenario
│   └── riskops.db                  # Local database (created by seed; not committed)
├── modules/
│   ├── dashboard.py
│   ├── risk_assessment.py
│   ├── compliance.py
│   ├── vendor_management.py
│   ├── audit_management.py
│   ├── policy_management.py
│   └── remediation.py
├── reports/
│   ├── pdf_reports.py              # Seven ReportLab PDF builders
│   └── generated/                  # Sample PDFs built from the seeded database
├── data/
│   ├── sample_risks.csv            # 16 seeded risks
│   ├── security_controls.csv       # 93 ISO 27001 controls with NIST CSF mapping
│   ├── vendors.csv                 # 11 vendors
│   └── vendor_questionnaire.csv    # 16 weighted due-diligence questions
├── evidence/                       # Local evidence files (git-ignored except .gitkeep)
├── screenshots/                    # Real application screenshots
└── tests/
    ├── conftest.py                 # Temporary seeded database fixture
    ├── test_scoring.py             # Scoring, banding and date rules
    ├── test_workflows.py           # Workflow, permission and segregation-of-duties tests
    ├── test_reports.py             # PDF generation tests
    └── test_app.py                 # Streamlit AppTest smoke tests and one UI approval flow
```

---

## Run it on Kali Linux or Ubuntu

> **Environment note:** This project was built and tested on **Ubuntu 24.04 Linux** with Python 3.12 because that is the workspace that was available. It uses only portable Python packages and SQLite, so it runs on **Kali Linux** with the same commands below. On Kali, install the three apt packages first if they are missing.

### One-command start

If Python tooling is installed, one command does the whole setup and launch:

```bash
chmod +x run.sh
./run.sh
```

The script creates `.venv`, installs `requirements.txt` (only when they change), seeds the demo database if it is missing, and starts the app on port 8501. Open `http://localhost:8501` in your browser. Press `Ctrl+C` to stop the app.

```bash
./run.sh --reset          # drop and reseed the demo database, then start
PORT=8502 ./run.sh        # start on a different port
./run.sh --server.port 8600   # extra arguments go to Streamlit
```

On a remote Kali VM, port 8501 is bound to all interfaces, so you can open `http://<vm-ip>:8501`. The manual steps below do the same tasks, one step at a time.

### 1. Install Python tooling

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip
python3 --version        # Python 3.10 or newer
```

### 2. Get the project and create a virtual environment

```bash
cd ~
git clone <your-github-repo-url> riskops
cd riskops
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Seed the demo database

```bash
python -m database.seed --reset
```

This creates `database/riskops.db` with 250-employee Nexora scenario data: 16 risks, 93 controls, 73 evidence records, 11 vendors, 10 policies, 4 audits, 11 audit findings, 31 actions and a history of audit-trail entries. Seed dates are relative to today, so overdue and due-soon items stay populated.

### 4. Start the app

```bash
streamlit run app.py
```

Open `http://localhost:8501` in your browser. The sidebar switches between the seven workspaces and four personas.

If you run it on a remote Kali VM and want to open it from another machine:

```bash
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

### 5. Generate the sample PDFs from the command line (optional)

```bash
python -m reports.pdf_reports
```

The seven PDFs are written to `reports/generated/`. You can also download them live from the dashboard.

### Reset the demo

```bash
python -m database.seed --reset
```

---

## Demo walkthrough for interviews

1. **Start on the dashboard as Aarav Mehta (GRC Analyst).** Point out the posture score (54.8, "Needs Improvement"), the 4 residual Critical/High risks and 4 risks outside appetite, 59.3% compliance coverage, 10 open audit findings and 6 overdue remediation actions. The heat map and priority attention list are driven by the same live database as every other page.
2. **Open Risk Assessment.** Filter the register, inspect R-001 (5×5 = 25 inherent → 12 residual), and show the risk appetite warning and the "Request CISO risk acceptance" action.
3. **Open Compliance Management.** Show the 93 Annex A controls, NIST CSF mapping, evidence register and Statement of Applicability tab. Open a control and show that **Implemented** needs maturity ≥3 and evidence, while gap notes are mandatory for partial or missing controls.
4. **Open Vendor Risk.** Show V-004 Lumen Analytics (50.0% security score → High residual risk, acceptance pending).
5. **Open Internal Audit.** Show AUD-001 in Reporting with six findings, overdue findings F-101 and F-107, and finding F-108 waiting for auditor verification.
6. **Open Policies.** Show P-002 v2.0 Approved with archived v1.0, P-004 Overdue, P-003 Due soon and P-008 In Review.
7. **Open Remediation Tracking.** Show the unified action register, overdue actions and the progress update form. Explain that Done requires 100% and completion evidence.
8. **Switch "Act as" to Priya Raman (CISO).**
   - Go to **Vendor Risk → Inspect a vendor → V-004**, enter a decision rationale and click **Approve conditional**. The vendor moves to **Approved / Conditional**.
   - Go to **Risk Assessment → Inspect a risk record → R-009**, approve the pending risk acceptance with a rationale.
   - Go to **Policies → Inspect a policy → P-008**, approve the policy. A version snapshot is created.
9. **Switch to Neha Kapoor (Risk Owner).** In **Remediation Tracking**, she can update only her own actions. Open A-013, add a progress note, then submit Done at 100% with completion evidence. Because A-013 is linked to finding F-101, F-101 moves to **Ready for Verification**.
10. **Switch to Rohan Iyer (Internal Auditor).** In **Internal Audit → Findings & corrective actions**, open F-101 and click verify/close. The finding closes.
11. **Switch back to Aarav or Priya and open Dashboard → Reports & deliverables.** Download any of the seven PDFs and note that the numbers now reflect the decisions made in the walkthrough (R-009 accepted, V-004 conditional, P-008 approved, F-101 closed).
12. **Open Dashboard → Audit trail.** Every step above is recorded with actor, before/after values and timestamp.

---

## Tests

The suite has 72 tests. It covers pure scoring rules, workflow rules and permissions, report generation and Streamlit page rendering.

```bash
source .venv/bin/activate
pytest -q
```

- `tests/test_scoring.py` — risk score bands, residual rules, vendor rating, action and finding rules, policy review state, date helpers.
- `tests/test_workflows.py` — risk acceptance, control update rules, evidence, vendor assessment and approval, audit lifecycle, finding verification, policy versioning, remediation validation, reopening sync, audit trail, metric consistency.
- `tests/test_reports.py` — all seven PDFs build with `%PDF-` header and EOF marker, single-vendor and single-audit variants, invalid references, sample output, live-change reflection.
- `tests/test_app.py` — all seven pages render without exceptions under Streamlit `AppTest`; a CISO approves V-004 through the real UI button and the database changes; an analyst does not see the approval buttons.

Tests use temporary databases under pytest's `tmp_path`, so they never change `database/riskops.db`.

---

## Data and configuration

| Environment variable | Default | Purpose |
|---|---|---|
| `RISKOPS_DB` | `database/riskops.db` | SQLite database path |
| `RISKOPS_EVIDENCE_DIR` | `evidence/` | Folder for uploaded evidence metadata files |

- **CSV import:** Risk Assessment and other registers accept CSV uploads using the template columns; rows are validated before insert.
- **CSV export:** Each register has a download button for the filtered view. Dashboard exports six raw registers as CSV data packs.
- **Schema:** 15 tables — `users`, `risks`, `controls`, `evidence`, `vendors`, `questionnaire_questions`, `vendor_questionnaires`, `vendor_findings`, `audits`, `audit_findings`, `policies`, `policy_versions`, `remediation_actions`, `remediation_updates`, `audit_log`.
- **Reference numbers** are generated from the current maximum: `R-###`, `V-###`, `P-###`, `AUD-###`, `F-###`, `V-###` vendor findings, `A-###` actions.

---

## Notes and limitations

- **Fictional data only.** Nexora Technologies, its people, vendors, findings and evidence are invented. Do not reuse the PDFs as real audit evidence.
- **No login or password store.** Persona switching demonstrates role permissions and segregation of duties; it is not production authentication.
- **Evidence is metadata-first.** The demo stores file name, source and SHA-256 fingerprint; uploaded files are saved locally in `evidence/` which is git-ignored.
- **SQLite is local.** The database is a single file, suitable for a portfolio demo. A production GRC tool would need a server database, SSO and backup controls.
- **Posture score is a management heuristic.** It starts at 100 and deducts points for compliance gap, residual risk, overdue findings, overdue actions, overdue policy review, open major NCs and high-risk vendors. It is not a certification result.
- **Built and tested on Ubuntu 24.04, not Kali.** The workspace available for this build was Ubuntu 24.04. The same Python and Streamlit commands work on Kali Linux. Run the test suite after installing there to confirm.
