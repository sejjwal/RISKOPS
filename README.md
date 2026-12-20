# RISKOPS — Enterprise GRC & Risk Management Platform

**A working Governance, Risk and Compliance (GRC) platform built with Python, Streamlit and SQLite.**

[🚀 Live Demo](https://riskops-h9kqwsezkdihd4hcaek8ee.streamlit.app/) · [💻 GitHub Repository](https://github.com/sejjwal/RISKOPS)

RISKOPS is a company-style GRC platform developed around a fictional organisation, **Nexora Technologies Pvt. Ltd.**, a 250-employee company preparing for an ISO/IEC 27001:2022 internal audit.

The application connects seven GRC workspaces through a shared SQLite database, implements risk-scoring and approval workflows, demonstrates segregation of duties through four role personas, maintains an audit trail and generates seven PDF deliverables.

> All company names, employees, vendors, evidence and findings are fictional and created for demonstration purposes.

![Executive GRC Dashboard](screenshots/01_dashboard.png)

---

## Project at a glance

| Attribute | Details |
|---|---|
| Project | RISKOPS |
| Category | Governance, Risk & Compliance |
| Frontend | Streamlit |
| Backend | Python |
| Database | SQLite |
| Data analysis | Pandas |
| Visualisation | Plotly |
| PDF generation | ReportLab |
| Testing | Pytest, Streamlit AppTest |
| Framework references | ISO/IEC 27001:2022, NIST CSF 2.0 |
| Automated tests | 76 passed locally |
| Deployment | Streamlit Community Cloud |

## What this project demonstrates

- Enterprise-style risk identification, assessment and treatment.
- Inherent and residual risk scoring using a 5×5 methodology.
- ISO 27001 Annex A control assessment and NIST CSF 2.0 mapping.
- Third-party security assessments and vendor risk classification.
- Internal audit planning, findings and corrective actions.
- Policy review, approval and version management.
- Remediation tracking and accountability.
- Executive-level reporting and audit-trail monitoring.

## The seven GRC modules

### 1. Executive GRC Dashboard

- GRC posture score and KPI cards.
- Residual risk heat map.
- Compliance coverage charts.
- Audit findings and remediation status.
- Priority attention list.
- Recent activity and audit trail.
- Management summary and PDF reports.

### 2. Risk Assessment & Risk Register

- Filterable risk register.
- Inherent and residual risk scoring.
- Risk appetite assessment.
- Risk treatment plans.
- Risk ownership and linked remediation.
- CSV import and export.
- CISO risk acceptance workflow.

### 3. Compliance Management

- 93 ISO/IEC 27001:2022 Annex A controls.
- NIST CSF 2.0 mapping.
- Control implementation status and maturity.
- Gap analysis and evidence references.
- Statement of Applicability.
- Control assessment validation.

### 4. Vendor Risk Management

- Vendor onboarding and register.
- Weighted 16-question security questionnaire.
- Vendor security scoring.
- Residual risk classification.
- Reassessment scheduling.
- Vendor findings and CISO approval workflow.

### 5. Internal Audit

- Audit programme and lifecycle.
- Audit findings register.
- Root-cause analysis.
- Major non-conformity, minor non-conformity and observation classifications.
- Corrective action tracking.
- Independent verification and closure.

### 6. Policy Management

- Central policy library.
- Draft, review and approval lifecycle.
- CISO approval.
- Policy version history.
- Review calendar.
- Overdue policy tracking.

### 7. Remediation Tracking

- Unified corrective-action register.
- Risk, control, vendor, audit and policy-linked actions.
- Ownership and progress tracking.
- Due dates and overdue monitoring.
- Completion evidence.
- Update history.

---

## Risk assessment methodology

RISKOPS uses a 5×5 risk assessment model.

**Risk Score = Likelihood × Impact**

Both likelihood and impact are rated from 1 to 5.

| Score | Risk classification |
|---|---|
| 1–4 | Low |
| 5–9 | Medium |
| 10–14 | High |
| 15–25 | Critical |

Example risks in the demonstration dataset:

| Risk | Likelihood | Impact | Score |
|---|---:|---:|---:|
| Data breach | 5 | 5 | 25 |
| Vendor compromise | 4 | 4 | 16 |
| Weak access controls | 4 | 5 | 20 |
| Backup failure | 3 | 4 | 12 |

The platform also tracks residual risk, treatment decisions and risk acceptance approvals.

## Compliance assessment

The compliance module contains 93 ISO/IEC 27001:2022 Annex A controls mapped to NIST CSF 2.0 functions.

Implemented control statuses include:

- Implemented
- Partially Implemented
- Not Implemented
- Not Applicable

The application applies validation rules for evidence references, maturity levels, gap notes and Statement of Applicability justifications.

## Roles and segregation of duties

The application demonstrates four role personas through an **Act as** selector.

| Persona | Role | Responsibilities |
|---|---|---|
| Aarav Mehta | GRC Analyst | Manage risks, controls, vendors, policies and remediation |
| Priya Raman | CISO | Approvals, risk acceptance and management oversight |
| Neha Kapoor | Risk Owner | Manage assigned risks and remediation actions |
| Rohan Iyer | Internal Auditor | Plan audits, raise findings and verify closure |

Every mutation is recorded in the audit log with actor, action, entity, previous and updated values, and timestamp.

**Important:** Persona switching demonstrates permission rules and segregation of duties. It is not a production authentication system.

---

## PDF deliverables

RISKOPS generates seven PDF reports using ReportLab.

| No. | Report |
|---|---|
| 01 | Risk Assessment Report |
| 02 | Risk Treatment Plan |
| 03 | ISO 27001 Control Assessment |
| 04 | Vendor Security Assessment |
| 05 | Internal Audit Report |
| 06 | Statement of Applicability |
| 07 | Management Summary Report |

Reports are generated from application data and can be downloaded through **Dashboard → Reports & Deliverables**.

---

## Screenshots

| Application workspace | Preview |
|---|---|
| Executive Dashboard | ![Dashboard](screenshots/01_dashboard.png) |
| Risk Assessment | ![Risk Assessment](screenshots/02_risk_assessment.png) |
| Compliance Management | ![Compliance](screenshots/03_compliance.png) |
| Vendor Risk Management | ![Vendor Risk](screenshots/04_vendor_risk.png) |
| Internal Audit | ![Internal Audit](screenshots/05_internal_audit.png) |
| Policy Management | ![Policies](screenshots/06_policies.png) |
| Remediation Tracking | ![Remediation](screenshots/07_remediation.png) |
| Reports & Deliverables | ![Reports](screenshots/08_reports_deliverables.png) |

---

## Technology stack

- **Python** — application logic and business rules.
- **Streamlit** — interactive web interface.
- **SQLite** — relational database.
- **Pandas** — data processing.
- **Plotly** — charts and risk visualisations.
- **ReportLab** — PDF report generation.
- **Pytest** — automated testing.
- **Git and GitHub** — version control and source management.
- **Streamlit Community Cloud** — application hosting.

---

## Live deployment

RISKOPS is deployed using Streamlit Community Cloud.

**Live application:** [Open RISKOPS](https://riskops-h9kqwsezkdihd4hcaek8ee.streamlit.app/)

The application source code is maintained in this GitHub repository.

### Deployment considerations

The hosted demonstration uses local SQLite storage and local filesystem paths. Streamlit Community Cloud does not guarantee persistence of local files across restarts or redeployments.

For production deployment, the application would require:

- A persistent server-side database.
- Durable object storage for evidence files.
- Secure authentication and role-based access control.
- Secrets management.
- Backup and recovery procedures.
- Production monitoring and logging.

---

## Run locally on Kali Linux or Ubuntu

### 1. Install prerequisites

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git
```

### 2. Clone the repository

```bash
git clone https://github.com/sejjwal/RISKOPS.git
cd RISKOPS
```

### 3. Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 4. Install dependencies

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 5. Initialise the demonstration database

```bash
python -m database.seed --reset
```

This loads the fictional Nexora demonstration dataset.

### 6. Launch the application

```bash
python -m streamlit run app.py
```

Open:

```text
http://localhost:8501
```

Press `Ctrl + C` in the terminal to stop the application.

### Optional: One-command launch

```bash
chmod +x run.sh
./run.sh
```

Additional commands:

```bash
./run.sh --reset
PORT=8502 ./run.sh
```

---

## Testing

The project contains **76 automated tests**, covering scoring logic, workflows, permissions, PDF generation and Streamlit application rendering.

**Latest local test result:**

```text
76 passed in 62.35s
```

Tests were executed locally in Kali Linux using Python 3.14.7.

Run the test suite:

```bash
source .venv/bin/activate
python -m pytest -v
```

Test coverage includes:

- `tests/test_scoring.py` — risk scores, classification and date rules.
- `tests/test_workflows.py` — approval workflows, permissions, remediation and audit trails.
- `tests/test_reports.py` — PDF generation and report validation.
- `tests/test_app.py` — Streamlit rendering and UI workflow tests.

The tests use temporary databases so they do not modify the main demonstration database.

---

## Project structure

```text
RISKOPS/
├── app.py
├── core/
│   ├── auth.py
│   ├── scoring.py
│   ├── workflows.py
│   ├── metrics.py
│   ├── charts.py
│   └── ui.py
├── database/
│   ├── schema.sql
│   ├── db.py
│   └── seed.py
├── modules/
│   ├── dashboard.py
│   ├── risk_assessment.py
│   ├── compliance.py
│   ├── vendor_management.py
│   ├── audit_management.py
│   ├── policy_management.py
│   └── remediation.py
├── reports/
│   ├── pdf_reports.py
│   └── generated/
├── data/
├── evidence/
├── screenshots/
├── tests/
├── requirements.txt
├── run.sh
├── .gitignore
└── README.md
```

---

## Demo walkthrough for interviews

A recommended walkthrough:

1. Open the executive dashboard and explain the organisation's risk posture.
2. Inspect a critical risk and demonstrate inherent versus residual scoring.
3. Open Compliance Management and explain control assessment and evidence requirements.
4. Demonstrate a vendor security assessment and risk classification.
5. Open an audit finding and explain corrective-action tracking.
6. Demonstrate policy approval and version history.
7. Switch to the Risk Owner persona and update an assigned remediation action.
8. Switch to the Internal Auditor persona and demonstrate independent finding verification.
9. Generate a PDF report and show the audit trail.

This walkthrough demonstrates how risk, compliance, audit, vendor management and remediation workflows connect.

---

## Notes and limitations

- **Fictional data:** All Nexora company information, employees, vendors, evidence and findings are fictional.
- **Authentication:** Persona switching is a demonstration mechanism, not secure login.
- **Database:** SQLite is used for the portfolio demonstration. A production platform would require persistent server-side database infrastructure.
- **Evidence:** Evidence records are metadata-first; local uploaded files are not a production evidence repository.
- **Deployment:** Local database and filesystem persistence are not guaranteed on Streamlit Community Cloud.
- **Compliance:** ISO 27001 and NIST CSF references are framework mappings for educational demonstration. This project does not establish certification or organisational compliance.
