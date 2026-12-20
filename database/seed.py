"""Seed the Nexora Technologies GRC baseline.

Run automatically by database.db.init_db() when the database is empty.
Run manually with:  python -m database.seed --reset
"""
from __future__ import annotations

import csv
import hashlib
from datetime import date, datetime, timedelta
from pathlib import Path

from core.scoring import (
    inherent_vendor_risk,
    now_ts,
    rate_risk,
    score_questionnaire,
    severity_from_classification,
    validate_residual,
)
from database import db

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _d(offset: int) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


def _ts(offset_days: int = 0, hour: int = 10, minute: int = 0) -> str:
    stamp = datetime.now() + timedelta(days=offset_days)
    return stamp.replace(hour=hour, minute=minute, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:%S")


def _read_csv(name: str) -> list[dict]:
    with (DATA_DIR / name).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
USERS = [
    ("Priya Raman", "priya.raman@nexora.test", "CISO", "Chief Information Security Officer", "Security", 1),
    ("Aarav Mehta", "aarav.mehta@nexora.test", "GRC Analyst", "GRC Analyst", "Governance, Risk & Compliance", 1),
    ("Neha Kapoor", "neha.kapoor@nexora.test", "Risk Owner", "Head of IT Infrastructure", "IT Operations", 1),
    ("Rohan Iyer", "rohan.iyer@nexora.test", "Internal Auditor", "Internal Audit Manager", "Internal Audit", 1),
    ("Vikram Desai", "vikram.desai@nexora.test", "Control Owner", "Head of Cloud Operations", "Cloud Operations", 0),
    ("Sana Qureshi", "sana.qureshi@nexora.test", "Control Owner", "Head of People", "People & Culture", 0),
    ("Ishaan Verma", "ishaan.verma@nexora.test", "Control Owner", "Head of Legal & Privacy", "Legal & Privacy", 0),
    ("Meera Shah", "meera.shah@nexora.test", "Control Owner", "Head of Finance & Facilities", "Finance & Facilities", 0),
    ("Zoya Khan", "zoya.khan@nexora.test", "Control Owner", "Head of Procurement", "Procurement", 0),
    ("Arjun Rao", "arjun.rao@nexora.test", "Control Owner", "Head of Engineering", "Engineering", 0),
]

# ---------------------------------------------------------------------------
# Risk calendar (offsets from the seed date keep demo views dynamic)
# ---------------------------------------------------------------------------
RISK_DATE_OFFSETS = {
    "R-001": (18, 30), "R-002": (58, 45), "R-003": (27, 20), "R-004": (42, 15),
    "R-005": (53, 40), "R-006": (-4, 90), "R-007": (17, 25), "R-008": (43, 45),
    "R-009": (32, 7), "R-010": (21, 14), "R-011": (71, 30), "R-012": (37, 60),
    "R-013": (43, 75), "R-014": (24, 18), "R-015": (71, 120), "R-016": (-19, 133),
}

# ---------------------------------------------------------------------------
# Vendors: assessment dates and questionnaire answers
# ---------------------------------------------------------------------------
VENDOR_DATE_OFFSETS = {
    "V-001": (-150, 215), "V-002": (-200, 165), "V-003": (-340, 25), "V-004": (-20, 345),
    "V-005": (-90, 275), "V-006": (None, None), "V-007": (-60, 305), "V-008": (-35, 330),
    "V-009": (-337, 28), "V-010": (-420, None), "V-011": (None, None),
}
ALL_YES = {f"Q{i:02d}": "Yes" for i in range(1, 17)}
VENDOR_ANSWERS: dict[str, dict[str, str]] = {
    "V-001": {**ALL_YES, "Q06": "Partial"},
    "V-002": {**ALL_YES, "Q01": "Partial", "Q02": "Partial", "Q05": "Partial", "Q06": "Partial",
              "Q09": "Partial", "Q10": "No", "Q12": "Partial", "Q14": "Partial"},
    "V-003": {**ALL_YES, "Q02": "Partial", "Q06": "Partial", "Q10": "No", "Q13": "Partial", "Q14": "Partial"},
    "V-004": {**ALL_YES, "Q01": "No", "Q02": "Partial", "Q06": "Partial", "Q07": "No", "Q09": "No",
              "Q10": "Partial", "Q11": "Partial", "Q12": "No", "Q13": "Partial", "Q14": "No"},
    "V-005": {**ALL_YES, "Q02": "Partial", "Q05": "Partial", "Q06": "Partial", "Q10": "No",
              "Q12": "Partial", "Q13": "Partial", "Q14": "No"},
    "V-007": {**ALL_YES, "Q01": "Partial", "Q05": "Partial", "Q06": "Partial", "Q09": "No",
              "Q10": "No", "Q13": "Partial", "Q14": "Partial"},
    "V-008": {**ALL_YES, "Q01": "Partial", "Q02": "No", "Q05": "No", "Q07": "No", "Q08": "No",
              "Q09": "Partial", "Q10": "No", "Q11": "Partial", "Q12": "No", "Q13": "No",
              "Q14": "Partial", "Q16": "Partial"},
    "V-009": {**ALL_YES, "Q01": "Partial", "Q03": "Partial", "Q07": "Partial", "Q14": "Partial"},
    "V-010": {q: "No" for q in ALL_YES} | {"Q04": "Partial", "Q15": "Partial"},
}

# ---------------------------------------------------------------------------
# Policies
# ---------------------------------------------------------------------------
def _policy_text(purpose: str, scope: str, statements: list[str], roles: str, related: str) -> str:
    numbered = "\n".join(f"{i}. {item}" for i, item in enumerate(statements, start=1))
    return f"""## 1. Purpose
{purpose}

## 2. Scope
{scope}

## 3. Policy statements
{numbered}

## 4. Roles and responsibilities
{roles}

## 5. Related documents
{related}

## 6. Review and exceptions
This policy is reviewed at least annually by the policy owner and approved by the CISO. Any exception must be requested in writing, risk-assessed and time-bound. The CISO records approval or rejection in the GRC platform.
"""


POLICIES = [
    {
        "policy_ref": "P-001", "title": "Information Security Policy", "category": "Governance",
        "owner": "Priya Raman", "version": "1.0", "status": "Approved",
        "change_summary": "Annual baseline release.", "effective": -200, "review": 165, "created": -220,
        "content": _policy_text(
            "Set management direction for information security at Nexora Technologies and establish the principles of the Information Security Management System (ISMS).",
            "All employees, contractors, interns and third parties who access Nexora information, systems or facilities. The ISMS covers the cloud-hosted customer platform, corporate IT and the Bengaluru office.",
            [
                "Protect the confidentiality, integrity and availability of customer, employee and company information.",
                "Identify and treat information security risks through the Risk Management Policy and the enterprise risk register.",
                "Comply with applicable legal, regulatory, contractual and ISO/IEC 27001:2022 obligations.",
                "Apply the principle of least privilege and enforce multi-factor authentication for all workforce accounts.",
                "Report suspected security events immediately to the Security team through the approved channel.",
                "Maintain an inventory of assets, a Statement of Applicability and evidence of control operation.",
                "Review the ISMS at least annually through management review and independent internal audit.",
                "Apply the disciplinary process to confirmed policy breaches, proportionate to the impact.",
            ],
            "The CISO is accountable for the ISMS. Control owners implement and evidence their controls. Managers ensure their teams complete training and follow this policy. All staff must report incidents and policy exceptions.",
            "Risk Management Policy (P-004), Acceptable Use Policy (P-002), Access Control Policy (P-003), Incident Response Policy (P-005).",
        ),
    },
    {
        "policy_ref": "P-002", "title": "Acceptable Use Policy", "category": "Governance",
        "owner": "Priya Raman", "version": "2.0", "status": "Approved",
        "change_summary": "Added generative AI tool rules and clarified remote working expectations.",
        "effective": -100, "review": 265, "created": -120,
        "content": _policy_text(
            "Define acceptable use of Nexora information, devices, accounts and approved external services, including generative AI tools.",
            "All workforce members, contractors and third parties who use Nexora assets or connect their own devices to Nexora services.",
            [
                "Use Nexora information only for legitimate business purposes and in line with its classification.",
                "Use only approved generative AI tools. Do not enter Confidential, Restricted or customer personal data into unapproved AI services.",
                "Use unique accounts with multi-factor authentication. Never share passwords or accounts.",
                "Lock devices when unattended and encrypt all laptops through the corporate mobile device management profile.",
                "Do not install unapproved software or browser extensions on corporate devices.",
                "Store customer data only in approved locations. Personal cloud storage and personal email are prohibited for customer data.",
                "Report lost or stolen devices and suspected phishing messages immediately.",
                "AI-generated content must be reviewed by a competent person before it is used in customer communications or decisions.",
            ],
            "The CISO owns this policy. People & Culture communicates it at onboarding. Managers enforce it locally. All staff must report lost devices and security events without delay.",
            "Information Security Policy (P-001), Data Classification and Handling Policy (P-006), Generative AI Acceptable Use Standard (P-010).",
        ),
    },
    {
        "policy_ref": "P-003", "title": "Access Control Policy", "category": "Security",
        "owner": "Neha Kapoor", "version": "1.0", "status": "Approved",
        "change_summary": "Annual baseline release.", "effective": -353, "review": 12, "created": -370,
        "content": _policy_text(
            "Ensure that access to Nexora systems and data is granted on a need-to-know basis and reviewed throughout its lifecycle.",
            "All production, corporate and SaaS systems that store, process or transmit Nexora or customer information.",
            [
                "Access must be requested through the service desk, approved by the line manager and the system owner, and recorded in a ticket.",
                "Single sign-on and multi-factor authentication are mandatory for all workforce accounts. Shared accounts are prohibited.",
                "Privileged access is limited to a named administrator group and reviewed every quarter by the system owner.",
                "Access for leavers must be removed within 24 hours of the termination effective time. Mover access is adjusted on the same day.",
                "User access reviews are performed at least every six months for business applications and quarterly for privileged access.",
                "Remote access is allowed only from managed devices through the corporate VPN or approved zero-trust access service.",
                "Break-glass accounts are locked in normal operation, monitored and tested at least annually.",
            ],
            "The Head of IT Infrastructure is the policy owner. System owners approve access and perform reviews. The Information Security team monitors compliance and tests samples.",
            "Information Security Policy (P-001), Acceptable Use Policy (P-002), Vendor Security Policy (P-008).",
        ),
    },
    {
        "policy_ref": "P-004", "title": "Risk Management Policy", "category": "Governance",
        "owner": "Aarav Mehta", "version": "1.0", "status": "Approved",
        "change_summary": "Annual baseline release.", "effective": -373, "review": -8, "created": -390,
        "content": _policy_text(
            "Define how Nexora identifies, assesses, treats, accepts, monitors and reports information security and enterprise technology risks.",
            "All organisational risks that could affect the confidentiality, integrity or availability of Nexora or customer information, or the delivery of the customer platform.",
            [
                "Risks are scored using likelihood and impact on a 1-5 scale. Inherent score is likelihood x impact before controls; residual score is after current controls.",
                "Risk bands are Low (1-4), Medium (5-9), High (10-14) and Critical (15-25).",
                "Risk appetite: residual High or Critical risk is outside appetite and requires a documented treatment plan and CISO approval. Residual risk must never be accepted without a time limit and justification.",
                "Every risk has a named owner who is accountable for the assessment, treatment plan and review date.",
                "Treatment options are Mitigate, Transfer, Avoid or Accept. Each treatment action has an owner, due date and progress tracked in the remediation register.",
                "The risk register is reviewed by the GRC function monthly and by management at least quarterly. Risks older than their review date are escalated.",
                "Risk acceptance is requested in the GRC platform and approved or rejected by the CISO. Accepted risks are re-reviewed before the acceptance expiry.",
            ],
            "The GRC Analyst maintains the methodology and register. Risk owners assess and treat their risks. The CISO approves risk acceptance and reports the risk profile to management.",
            "Information Security Policy (P-001), Internal Audit Charter, Statement of Applicability.",
        ),
    },
    {
        "policy_ref": "P-005", "title": "Incident Response Policy", "category": "Security",
        "owner": "Priya Raman", "version": "1.0", "status": "Approved",
        "change_summary": "Annual baseline release.", "effective": -307, "review": 58, "created": -320,
        "content": _policy_text(
            "Define how Nexora detects, assesses, responds to, communicates and learns from information security incidents.",
            "All security events affecting Nexora systems, data, workforce members or critical third-party services, including suspected events reported by customers.",
            [
                "All workforce members must report suspected security events to the Security team immediately through the incident channel or security@nexora.test.",
                "The Security team triages every event within 24 hours and classifies it as Low, Medium, High or Critical using the incident severity matrix.",
                "The CISO appoints an incident commander for High and Critical incidents. The commander coordinates response, evidence and communications.",
                "Evidence must be preserved in line with the evidence collection procedure before systems are rebuilt or wiped.",
                "Legal & Privacy assesses notification duties to regulators, customers and data subjects. Contractual notification timelines in vendor agreements must be met.",
                "A post-incident review must be completed within five working days of closure for High and Critical incidents. Lessons learned become tracked actions.",
                "The incident response plan and contact list are tested at least twice a year through a tabletop exercise.",
            ],
            "The CISO owns this policy and acts as incident executive for Critical incidents. The incident commander leads response. All staff report events. Legal & Privacy advises on notifications.",
            "Information Security Policy (P-001), Backup and Business Continuity Policy (P-007), Vendor Security Policy (P-008).",
        ),
    },
    {
        "policy_ref": "P-006", "title": "Data Classification and Handling Policy", "category": "Data",
        "owner": "Ishaan Verma", "version": "1.0", "status": "Draft",
        "change_summary": "New policy drafted to close the classification and labelling gap from internal audit finding F-104.",
        "effective": None, "review": None, "created": -12,
        "content": _policy_text(
            "Define how Nexora classifies, labels, handles, retains and disposes of information so that protection matches sensitivity.",
            "All information created, received, stored or shared by Nexora, in any format, including documents, databases, email, chat, backups and third-party services.",
            [
                "Information is classified as Public, Internal, Confidential or Restricted using the definitions in Appendix A.",
                "Every document and shared folder must carry the correct classification label. Default labels are applied in Google Drive and Microsoft 365.",
                "Restricted information may only be stored in approved production systems and shared with named individuals under a documented business need.",
                "Confidential and Restricted information must be encrypted in transit and at rest.",
                "Retention periods are defined by the record retention schedule. Records past retention must be deleted securely and the disposal recorded.",
                "Information shared with suppliers must be covered by a data processing agreement and the vendor security assessment.",
                "A data classification and handling awareness module is mandatory for all staff each year.",
            ],
            "The Head of Legal & Privacy owns this policy. Information owners classify their information assets. All staff label documents and follow handling rules. IT Operations configures default labels and retention.",
            "Information Security Policy (P-001), Acceptable Use Policy (P-002), Vendor Security Policy (P-008).",
        ),
    },
    {
        "policy_ref": "P-007", "title": "Backup and Business Continuity Policy", "category": "Resilience",
        "owner": "Neha Kapoor", "version": "1.0", "status": "Approved",
        "change_summary": "Annual baseline release.", "effective": -270, "review": 95, "created": -285,
        "content": _policy_text(
            "Ensure that critical systems and data can be recovered within agreed timeframes after disruption, corruption or ransomware.",
            "The Nexora customer platform, customer databases, source code, corporate email and identity services. The plan covers the Bengaluru office and remote workforce.",
            [
                "Recovery objectives for the customer platform are RTO of 4 hours and RPO of 1 hour.",
                "Production data is backed up daily, encrypted, copied to a second AWS region and protected from deletion by immutability controls.",
                "Restoration tests for the customer database are performed at least quarterly and documented in the GRC platform.",
                "A failover test of the customer platform is performed at least annually. Results and required improvements are recorded.",
                "The business impact analysis is reviewed annually and whenever a critical service changes.",
                "Business continuity plans include manual workarounds for critical customer support and payment processes.",
                "Critical vendors must provide tested continuity plans and notify Nexora of material outages.",
            ],
            "The Head of IT Infrastructure owns this policy and the recovery plans. Cloud Operations operates backups and runs restoration tests. Business process owners maintain workarounds.",
            "Information Security Policy (P-001), Incident Response Policy (P-005), Vendor Security Policy (P-008).",
        ),
    },
    {
        "policy_ref": "P-008", "title": "Vendor Security Policy", "category": "Third Party",
        "owner": "Zoya Khan", "version": "1.0", "status": "In Review",
        "change_summary": "Initial release. Submitted for CISO approval after the vendor management audit.",
        "effective": None, "review": None, "created": -20,
        "content": _policy_text(
            "Define how Nexora selects, assesses, approves, monitors and offboards third-party vendors that could affect the security of Nexora or customer information.",
            "All suppliers, SaaS providers, contractors, consultancies and sub-processors that access, store, process or could affect Nexora information or systems.",
            [
                "Every vendor is recorded in the vendor register and tiered using business criticality and data access sensitivity.",
                "Due diligence is completed before contract signature. It includes a security questionnaire scored in the GRC platform and a current ISO 27001 certificate or SOC 2 Type II report for High and Critical vendors.",
                "Contracts must include confidentiality, 24-hour security incident notification, audit rights, sub-processor approval, data return and secure deletion clauses.",
                "Residual vendor risk is rated Low, Medium, High or Critical. High or Critical residual risk requires documented CISO risk acceptance before the vendor can be used.",
                "Approved vendors are reassessed at least annually. Critical vendors are reassessed every six months or after a material change.",
                "Open vendor findings are tracked as remediation actions with an owner, due date and closure evidence. Critical findings must be escalated to the CISO.",
                "Offboarding must include access removal, return of data and a secure deletion certificate before final payment.",
            ],
            "The Head of Procurement owns this policy. Business owners sponsor vendors and confirm the business need. The GRC team scores assessments and monitors findings. The CISO approves High and Critical residual risk.",
            "Information Security Policy (P-001), Access Control Policy (P-003), Risk Management Policy (P-004).",
        ),
    },
    {
        "policy_ref": "P-009", "title": "Secure Development Policy", "category": "Engineering",
        "owner": "Arjun Rao", "version": "1.0", "status": "Approved",
        "change_summary": "Annual baseline release.", "effective": -225, "review": 140, "created": -240,
        "content": _policy_text(
            "Integrate security into the software development lifecycle so that the customer platform is designed, built, tested and released securely.",
            "All product engineering teams, contractors who contribute code, and the CI/CD pipeline used to build and deploy the Nexora customer platform.",
            [
                "Security requirements must be recorded for every major feature and reviewed before development starts.",
                "Threat modelling is required for changes that affect authentication, payments, customer data or public endpoints.",
                "Every pull request requires peer review. Secrets must never be committed to source code; the secrets manager is the only approved store.",
                "SAST and dependency scanning run automatically in CI. Critical findings block release unless a time-bound exception is approved.",
                "Development, test and production workloads run in separate AWS accounts. Production data must not be used in test environments; test data is synthetic.",
                "Security testing (DAST or penetration testing) is performed before major releases and at least annually by an independent tester.",
                "Changes to production follow the change management procedure with rollback plans and audit logging.",
            ],
            "The Head of Engineering owns this policy. Engineering managers ensure reviews and testing happen. The Security team defines standards and monitors pipeline results. Release managers enforce change control.",
            "Information Security Policy (P-001), Access Control Policy (P-003), Backup and Business Continuity Policy (P-007).",
        ),
    },
    {
        "policy_ref": "P-010", "title": "Generative AI Acceptable Use Standard", "category": "Emerging Technology",
        "owner": "Priya Raman", "version": "1.0", "status": "Draft",
        "change_summary": "Initial draft. Developed after staff began using unapproved AI writing tools.",
        "effective": None, "review": None, "created": -5,
        "content": _policy_text(
            "Set guardrails for safe and responsible use of generative AI tools while protecting customer and company information.",
            "All workforce members who use or request generative AI features in approved or unapproved tools, including coding assistants, writing assistants and support bots.",
            [
                "Only tools listed on the approved AI register may be used for work. Unapproved tools are blocked at the network and browser level where feasible.",
                "Restricted and Confidential information, including customer personal data and source code, must not be entered into external AI tools without a completed data protection impact assessment and CISO approval.",
                "Vendor AI features that process customer data require a security assessment under the Vendor Security Policy before use.",
                "AI-generated output must be reviewed for accuracy and bias before it is used in customer communications, code releases or decisions about individuals.",
                "AI must not be used to make automated decisions about customers, employees or payments without human review.",
                "Prompt logs and usage of approved tools are retained for monitoring and incident investigation.",
            ],
            "The CISO owns this standard. Legal & Privacy advises on data protection. Managers approve use cases. All staff must follow the approved tool register.",
            "Acceptable Use Policy (P-002), Vendor Security Policy (P-008), Data Classification and Handling Policy (P-006).",
        ),
    },
]

# ---------------------------------------------------------------------------
# Audits and findings
# ---------------------------------------------------------------------------
AUDITS = [
    {
        "audit_ref": "AUD-001", "title": "ISO/IEC 27001:2022 Certification Readiness Audit",
        "scope": "ISMS supporting the Nexora customer platform, corporate IT and the Bengaluru office (250 employees, cloud-hosted infrastructure).",
        "criteria": "ISO/IEC 27001:2022 clauses 4-10 and Annex A; Nexora ISMS policies; Statement of Applicability v1.0.",
        "objective": "Assess conformity of the ISMS and readiness for the Stage 1 certification audit.",
        "methodology": "Document review, interviews with nine process owners, walkthroughs and sample testing of 25 controls.",
        "lead_auditor": "Rohan Iyer", "auditee": "Priya Raman",
        "start": -30, "end": -8, "actual_end": None, "status": "Reporting",
        "conclusion": "Draft report in progress. Six findings raised: two major nonconformities, three minor nonconformities and one observation. ISMS documentation is largely in place; access review, backup restoration and training records need urgent attention before Stage 1.",
    },
    {
        "audit_ref": "AUD-002", "title": "Cloud Security Configuration Review (AWS Production)",
        "scope": "AWS production organisation: IAM, S3, CloudTrail, AWS Backup, network controls and logging accounts.",
        "criteria": "CIS AWS Foundations Benchmark v2.0; Nexora Cloud Security Standard; ISO/IEC 27001:2022 Annex A technological controls.",
        "objective": "Evaluate the design and operating effectiveness of AWS security configurations.",
        "methodology": "Configuration export review, read-only console walkthroughs and sample testing across two production accounts.",
        "lead_auditor": "Rohan Iyer", "auditee": "Vikram Desai",
        "start": -55, "end": -40, "actual_end": -38, "status": "Completed",
        "conclusion": "Limited assurance. Two major nonconformities and one minor nonconformity were raised. One major nonconformity (MFA enforcement) is closed. The S3 public access block remediation is complete and awaits audit verification.",
    },
    {
        "audit_ref": "AUD-003", "title": "Third-Party and Vendor Risk Management Audit",
        "scope": "Vendor lifecycle for the top ten vendors, including onboarding, security assessment, contract clauses and ongoing monitoring.",
        "criteria": "Nexora Vendor Security Policy (draft); ISO/IEC 27001:2022 A.5.19-A.5.22.",
        "objective": "Assess whether vendor risk is identified, assessed, approved and monitored throughout the relationship.",
        "methodology": "Sample of ten vendors, questionnaire review, contract review and interviews with Procurement and GRC.",
        "lead_auditor": "Rohan Iyer", "auditee": "Zoya Khan",
        "start": 18, "end": 36, "actual_end": None, "status": "Planned", "conclusion": None,
    },
    {
        "audit_ref": "AUD-004", "title": "Privileged Access Management Audit",
        "scope": "Production and administrative accounts for AWS, Microsoft 365, GitHub and core SaaS platforms.",
        "criteria": "Nexora Access Control Policy; ISO/IEC 27001:2022 A.5.15-A.5.18, A.8.2 and A.8.18.",
        "objective": "Assess whether privileged access is granted, reviewed and removed according to policy.",
        "methodology": "Access listing analysis, joiner-mover-leaver sample testing, walkthrough and interviews.",
        "lead_auditor": "Rohan Iyer", "auditee": "Neha Kapoor",
        "start": -8, "end": 7, "actual_end": None, "status": "Fieldwork", "conclusion": None,
    },
]

AUDIT_FINDINGS = [
    {
        "finding_ref": "F-100", "audit_ref": "AUD-002", "title": "MFA not enforced for IAM console users",
        "description": "Three users in a legacy AWS account could sign in to the management console with long-lived passwords and no multi-factor authentication.",
        "criterion_ref": "A.8.5", "classification": "Major NC", "root_cause": "Console users retained long-lived credentials without MFA enforcement in one legacy AWS account after the identity migration.",
        "evidence_ref": "IAM credential report; AWS Config rule output; console user listing.",
        "status": "Closed", "owner": "Vikram Desai", "due": -28, "closed": -25,
        "closure_note": "Verified: MFA is enforced for all console users through the IAM Identity Center permission set. The credential report shows no long-lived console credentials.",
    },
    {
        "finding_ref": "F-101", "audit_ref": "AUD-001", "title": "Privileged access rights not reviewed quarterly for production AWS accounts",
        "description": "The production administrator group contained 14 users. Two users had changed roles more than six months ago and still held administrator rights. No quarterly review evidence was available.",
        "criterion_ref": "A.8.2", "classification": "Major NC", "root_cause": "The quarterly access review process was not formalised after the migration to AWS IAM Identity Center.",
        "evidence_ref": "IAM Identity Center user export; access review calendar; interview notes.", "status": "In Remediation",
        "owner": "Neha Kapoor", "due": -6, "closed": None, "closure_note": None,
    },
    {
        "finding_ref": "F-102", "audit_ref": "AUD-001", "title": "Backup restoration test not performed for the customer database in the last 12 months",
        "description": "AWS Backup jobs completed successfully, but no restoration test or RTO validation was documented for the production customer database.",
        "criterion_ref": "A.8.13", "classification": "Major NC", "root_cause": "Backup monitoring is in place, but no scheduled restoration test or documented RTO validation exists.",
        "evidence_ref": "AWS Backup job history; restore test log (none available); interview notes.", "status": "In Remediation",
        "owner": "Neha Kapoor", "due": 4, "closed": None, "closure_note": None,
    },
    {
        "finding_ref": "F-103", "audit_ref": "AUD-001", "title": "Security awareness training completion records missing for 34 of 250 employees",
        "description": "The completion register covered 216 of 250 employees. Contractors and recent joiners were not included in the training tracker.",
        "criterion_ref": "A.6.3", "classification": "Minor NC", "root_cause": "Training completion is tracked in a spreadsheet that excludes contractors and recent joiners.",
        "evidence_ref": "LMS completion export; HR joiners and contractors list.", "status": "In Remediation",
        "owner": "Sana Qureshi", "due": 8, "closed": None, "closure_note": None,
    },
    {
        "finding_ref": "F-104", "audit_ref": "AUD-001", "title": "Information classification labels not applied to shared documents",
        "description": "A sample of 20 shared documents in Google Drive showed no classification label on 17 documents, including three that contained customer account information.",
        "criterion_ref": "A.5.12", "classification": "Minor NC", "root_cause": "The classification standard is not yet embedded in document templates or enforced through collaboration platform settings.",
        "evidence_ref": "Sample of 20 shared drive documents; document review worksheet.", "status": "Open",
        "owner": "Ishaan Verma", "due": 15, "closed": None, "closure_note": None,
    },
    {
        "finding_ref": "F-105", "audit_ref": "AUD-001", "title": "Supplier security reviews not evidenced for 3 of 10 sampled vendors",
        "description": "Annual security reviews were not available for V-004, V-008 and V-009. The vendor register did not schedule reassessment dates for these suppliers.",
        "criterion_ref": "A.5.22", "classification": "Minor NC", "root_cause": "Annual vendor reviews were not scheduled for lower-touch vendors onboarded before the GRC platform went live.",
        "evidence_ref": "Vendor register sample; missing assessment records for three vendors.", "status": "In Remediation",
        "owner": "Zoya Khan", "due": 11, "closed": None, "closure_note": None,
    },
    {
        "finding_ref": "F-106", "audit_ref": "AUD-001", "title": "Internal audit programme not documented as a rolling three-year plan",
        "description": "Audit activities were planned annually. No rolling three-year programme approved by top management was available.",
        "criterion_ref": "ISO/IEC 27001:2022 Clause 9.2", "classification": "Observation", "root_cause": "Audit activities are planned annually without a documented rolling programme approved by top management.",
        "evidence_ref": "Audit schedule; management review minutes.", "status": "Open",
        "owner": "Aarav Mehta", "due": 30, "closed": None, "closure_note": None,
    },
    {
        "finding_ref": "F-107", "audit_ref": "AUD-002", "title": "CloudTrail not enabled in two secondary AWS regions",
        "description": "CloudTrail trails were enabled only in the primary region. Two secondary regions used for disaster recovery had no trail configuration.",
        "criterion_ref": "A.8.15", "classification": "Minor NC", "root_cause": "The landing zone baseline enabled CloudTrail only in the primary region; regional expansion was not matched by a logging configuration update.",
        "evidence_ref": "CloudTrail trail listing; AWS Config snapshot.", "status": "In Remediation",
        "owner": "Vikram Desai", "due": -2, "closed": None, "closure_note": None,
    },
    {
        "finding_ref": "F-108", "audit_ref": "AUD-002", "title": "S3 Block Public Access not enabled at the AWS account level",
        "description": "Bucket-level public access blocks were applied manually on production buckets. The logging account had no account-level block, so a new bucket could be made public.",
        "criterion_ref": "A.8.9", "classification": "Major NC", "root_cause": "Bucket-level settings were applied manually; account-level and organisation-level settings were not enforced.",
        "evidence_ref": "S3 public access block settings export for the logging account.", "status": "Ready for Verification",
        "owner": "Vikram Desai", "due": -12, "closed": None, "closure_note": None,
    },
    {
        "finding_ref": "F-109", "audit_ref": "AUD-002", "title": "No failover test of the customer platform in the last 12 months",
        "description": "The disaster recovery plan describes a multi-AZ failover, but no full failover test was scheduled or evidenced for the customer platform.",
        "criterion_ref": "A.8.14", "classification": "Observation", "root_cause": "The DR plan describes failover, but a full test is not scheduled or evidenced.",
        "evidence_ref": "BCP/DR plan v1.0; AWS resilience review notes.", "status": "Open",
        "owner": "Neha Kapoor", "due": 25, "closed": None, "closure_note": None,
    },
    {
        "finding_ref": "F-110", "audit_ref": "AUD-004", "title": "Two leavers retained active VPN accounts for more than five days",
        "description": "Two former employees who left in the last quarter retained active VPN accounts for 8 and 11 days after their last working day.",
        "criterion_ref": "A.5.18", "classification": "Minor NC", "root_cause": "Leaver notifications are sent by email and are not linked to a tracked deprovisioning ticket.",
        "evidence_ref": "HR termination list; VPN active user report; deprovisioning tickets.", "status": "In Remediation",
        "owner": "Neha Kapoor", "due": 5, "closed": None, "closure_note": None,
    },
]

# ---------------------------------------------------------------------------
# Remediation actions (central task register, linked to a source record)
# ---------------------------------------------------------------------------
ACTIONS = [
    # ref, title, description, source_type, source_ref, owner, priority, due_offset, status, progress, evidence, completed_offset, created_offset
    ("A-001", "Deploy data loss prevention for customer database exports", "Restrict and monitor bulk exports from the production RDS database. Alert on unusual export volume or off-hours access.", "Risk", "R-001", "Neha Kapoor", "Critical", 18, "In Progress", 35, "", None, -40),
    ("A-002", "Reassess top five vendors and add breach notification clauses", "Complete annual security reassessments for the top five vendors. Execute contract addenda with 24-hour breach notification and audit rights.", "Risk", "R-002", "Zoya Khan", "High", 25, "In Progress", 20, "", None, -35),
    ("A-003", "Implement quarterly privileged access review in AWS IAM Identity Center", "Define the review procedure, assign reviewers, remove standing administrator rights and record evidence each quarter.", "Risk", "R-003", "Neha Kapoor", "Critical", 14, "In Progress", 40, "", None, -50),
    ("A-004", "Automate quarterly encrypted backup restoration tests", "Create a scheduled runbook that restores the customer database to an isolated account, validates data and records RTO and RPO results.", "Risk", "R-004", "Neha Kapoor", "High", -2, "In Progress", 65, "", None, -35),
    ("A-005", "Roll out EDR to all endpoints and tune ransomware alerts", "Extend EDR coverage from 188 to all 250 endpoints and enable ransomware behaviour blocking and alerting.", "Risk", "R-005", "Neha Kapoor", "Critical", 30, "In Progress", 25, "", None, -28),
    ("A-006", "Enforce phishing-resistant MFA for all workforce accounts", "Enable FIDO2 security keys for administrators and roll out passkeys to all workforce accounts.", "Risk", "R-006", "Neha Kapoor", "High", 10, "In Progress", 75, "", None, -60),
    ("A-007", "Enable AWS Config rules and organisation-level S3 Block Public Access", "Deploy preventive controls and AWS Config rules that detect public buckets and unencrypted storage.", "Risk", "R-007", "Vikram Desai", "Critical", 7, "In Progress", 60, "", None, -22),
    ("A-008", "Restrict bulk customer record downloads and alert on anomalies", "Remove bulk export permission from standard support roles and add anomaly alerts for large downloads.", "Risk", "R-008", "Vikram Desai", "High", 35, "Open", 0, "", None, -20),
    ("A-009", "Close critical vulnerabilities within 14 days and report patch SLA", "Update the vulnerability management procedure, add weekly authenticated scans and publish a monthly SLA report.", "Risk", "R-010", "Neha Kapoor", "Critical", 21, "In Progress", 30, "", None, -30),
    ("A-010", "Complete ISMS documentation and internal audit cycle before Stage 1", "Close major findings, approve the Statement of Applicability and hold a management review.", "Risk", "R-011", "Aarav Mehta", "Medium", 45, "In Progress", 55, "", None, -45),
    ("A-011", "Centralise security logs in a SIEM with 24x7 alert triage", "Send CloudTrail, GuardDuty, endpoint and application logs to a central SIEM and define alert runbooks.", "Risk", "R-014", "Vikram Desai", "High", 28, "In Progress", 20, "", None, -25),
    ("A-012", "Enable full-disk encryption and MDM enrolment on all laptops", "Enforce FileVault and BitLocker through MDM and report non-compliant devices weekly.", "Risk", "R-012", "Neha Kapoor", "Medium", 40, "In Progress", 50, "", None, -30),
    ("A-013", "Formalise and complete Q4 privileged access review for production AWS accounts", "Produce the first documented quarterly review, remove stale administrator rights and retain reviewer sign-off.", "Audit", "F-101", "Neha Kapoor", "Critical", -6, "In Progress", 45, "", None, -26),
    ("A-014", "Run and document a full restoration test for the customer database", "Restore the latest production backup to an isolated AWS account, validate row counts and record recovery time.", "Audit", "F-102", "Neha Kapoor", "High", 4, "Open", 0, "", None, -24),
    ("A-015", "Migrate training completion records to the HRIS and train outstanding staff", "Add contractors and new joiners to the training tracker. Deliver the annual module to the 34 outstanding people.", "Audit", "F-103", "Sana Qureshi", "High", 8, "In Progress", 70, "", None, -21),
    ("A-016", "Collect and file annual security reviews for three vendors", "Complete assessments for the three vendors identified by the audit and upload the evidence to the GRC platform.", "Audit", "F-105", "Zoya Khan", "High", 11, "In Progress", 30, "", None, -18),
    ("A-017", "Enable CloudTrail in two secondary AWS regions with log file validation", "Deploy the organisation trail to all active regions and enable log file integrity validation.", "Audit", "F-107", "Vikram Desai", "High", -2, "In Progress", 80, "", None, -36),
    ("A-018", "Enable S3 Block Public Access at the AWS account and organisation level", "Apply account-level and organisation-level public access blocks to all AWS accounts and remediate non-compliant buckets.", "Audit", "F-108", "Vikram Desai", "Critical", -12, "Done", 100, "S3 Block Public Access enabled at account and organisation level. AWS Config rule is compliant; change ticket CHG-1214 and configuration screenshots attached.", -3, -38),
    ("A-019", "Automate VPN and SaaS account deprovisioning within 24 hours of termination", "Integrate HR termination events with the identity provider and create an auto-closing deprovisioning ticket.", "Audit", "F-110", "Neha Kapoor", "High", 5, "In Progress", 60, "", None, -6),
    ("A-020", "Enforce MFA for all IAM console users via permission set", "Remove long-lived console credentials and enforce MFA through IAM Identity Center for every console user.", "Audit", "F-100", "Vikram Desai", "Critical", -28, "Closed", 100, "IAM Identity Center permission set enforces MFA for all console users. IAM credential report shows no long-lived console credentials. Verified by Internal Audit on the closure date.", -25, -50),
    ("A-021", "Publish a three-year rolling internal audit plan approved by the Audit Committee", "Define the audit universe, risk-based frequency and approval record; publish the plan on the intranet.", "Audit", "F-106", "Aarav Mehta", "Low", 30, "Open", 0, "", None, -8),
    ("A-022", "Obtain evidence of MFA enforcement on Lumen Analytics admin console", "Request a configuration screenshot and admin user listing from Lumen Analytics. Verify that every admin uses MFA.", "Vendor", "F-001", "Zoya Khan", "High", -4, "In Progress", 50, "", None, -16),
    ("A-023", "Execute contract addendum with 24-hour breach notification clause", "Negotiate and sign the security addendum with Lumen Analytics. File the executed copy in the vendor record.", "Vendor", "F-002", "Zoya Khan", "Medium", 9, "Open", 0, "", None, -13),
    ("A-024", "Agree and document vulnerability remediation SLAs with DevForge Tools", "Obtain the vendor remediation SLA for critical and high vulnerabilities and validate it against Nexora requirements.", "Vendor", "F-003", "Zoya Khan", "High", 12, "In Progress", 10, "", None, -28),
    ("A-025", "Collect annual access review evidence from Salesforce", "Receive the current access review report from Salesforce and file it in the evidence register.", "Vendor", "F-004", "Zoya Khan", "Medium", -15, "Closed", 100, "Salesforce access review report for the current period received and filed in the evidence register.", -14, -58),
    ("A-026", "Confirm secure disposal of legacy archive data during vendor offboarding", "Obtain a certificate of secure deletion from OldMark Analytics and confirm that all access was removed.", "Vendor", "F-005", "Zoya Khan", "High", -21, "Closed", 100, "Certificate of secure deletion received from OldMark Analytics. Offboarding checklist and access removal confirmation filed.", -16, -410),
    ("A-027", "Deploy centralised monitoring dashboards and alert runbooks", "Build the first SIEM dashboards for identity, cloud and endpoint alerts and document triage steps for each alert.", "Control", "A.8.16", "Vikram Desai", "High", 22, "In Progress", 25, "", None, -26),
    ("A-028", "Subscribe to a commercial threat intelligence feed and document weekly review", "Procure a threat intelligence feed, define the weekly triage meeting and record actions for relevant threats.", "Control", "A.5.7", "Aarav Mehta", "Medium", -1, "Open", 0, "", None, -14),
    ("A-029", "Deliver annual security awareness training to 100% of staff and contractors", "Run the annual awareness campaign, include contractors and record completion in the HRIS.", "Control", "A.6.3", "Sana Qureshi", "Medium", 20, "In Progress", 70, "", None, -30),
    ("A-030", "Implement authenticated vulnerability scanning with a 14-day critical remediation SLA", "Select an authenticated scanning tool, scan all production hosts monthly and report SLA performance to the CISO.", "Control", "A.8.8", "Neha Kapoor", "High", 16, "In Progress", 40, "", None, -34),
    ("A-031", "Approve and publish Vendor Security Policy v1.0", "Resolve review comments, obtain CISO approval and publish the policy to all staff and procurement.", "Policy", "P-008", "Zoya Khan", "Medium", -3, "In Progress", 80, "", None, -19),
]

VENDOR_FINDINGS = [
    ("F-001", "V-004", "MFA not enforced on analytics administration console", "The vendor confirmed that three administrator accounts can sign in to the analytics console with a password only.", "Enforce MFA for all administrator accounts and provide a configuration screenshot and admin user listing.", "High", "In Remediation", "Zoya Khan", -4, None, -18),
    ("F-002", "V-004", "Contract lacks 24-hour breach notification clause", "The current services agreement requires notification of a security incident only within five business days.", "Execute a security addendum with a 24-hour notification obligation and a named privacy contact.", "Medium", "In Remediation", "Zoya Khan", 9, None, -15),
    ("F-003", "V-008", "No documented SLA for remediation of critical vulnerabilities", "The vendor could not provide a defined remediation timeframe for critical vulnerabilities in its hosted components.", "Publish and provide a remediation SLA. Critical vulnerabilities must be fixed within 30 days.", "High", "In Remediation", "Zoya Khan", 12, None, -30),
    ("F-004", "V-002", "Annual access review evidence submitted one month late", "The annual user access review report for the CRM platform was received one month after the reassessment due date.", "Submit access review evidence by the agreed reassessment date. Add the due date to the vendor calendar.", "Medium", "Closed", "Zoya Khan", -15, -14, -60),
    ("F-005", "V-010", "Legacy archive encryption at rest not evidenced", "The vendor could not evidence encryption at rest for the legacy archive that held customer email addresses.", "Migrate data to an encrypted service or obtain a secure deletion certificate during offboarding.", "High", "Closed", "Zoya Khan", -21, -16, -410),
    ("F-006", "V-003", "Security awareness training completion at 78% of staff", "The vendor reported that 78% of its staff completed the annual security awareness training, below the 90% target.", "Submit a plan to bring completion above 90% and provide an updated completion report.", "Low", "Open", "Zoya Khan", 22, None, -9),
]

# ---------------------------------------------------------------------------
# Historical audit trail entries (so the trail looks lived-in on day one)
# ---------------------------------------------------------------------------
HISTORY = [
    (-58, 9, 15, "Zoya Khan", "Head of Procurement", "Finding closed", "Vendor", "F-004", "Annual access review evidence received from Salesforce and filed."),
    (-50, 11, 30, "Vikram Desai", "Head of Cloud Operations", "Action closed", "Remediation", "A-020", "MFA enforced for all IAM console users; closure evidence submitted."),
    (-45, 15, 0, "Aarav Mehta", "GRC Analyst", "Risk register refreshed", "Risk", "R-001 to R-014", "Quarterly risk review completed with risk owners."),
    (-38, 17, 20, "Rohan Iyer", "Internal Auditor", "Audit completed", "Audit", "AUD-002", "Cloud Security Configuration Review issued with limited assurance opinion."),
    (-30, 10, 0, "Rohan Iyer", "Internal Auditor", "Audit started", "Audit", "AUD-001", "ISO/IEC 27001 certification readiness audit opened."),
    (-25, 14, 45, "Rohan Iyer", "Internal Auditor", "Finding verified and closed", "Audit", "F-100", "MFA remediation evidence verified; finding closed."),
    (-20, 12, 10, "Priya Raman", "CISO", "Risk acceptance approved", "Risk", "R-006", "Residual risk (score 4, Low) accepted with annual review and ongoing phishing simulations."),
    (-16, 16, 5, "Zoya Khan", "Head of Procurement", "Finding closed", "Vendor", "F-005", "Secure deletion certificate received from OldMark Analytics."),
    (-14, 11, 5, "Zoya Khan", "Head of Procurement", "Action closed", "Remediation", "A-025", "Salesforce access review evidence received."),
    (-8, 16, 30, "Rohan Iyer", "Internal Auditor", "Finding raised", "Audit", "F-108", "Major nonconformity raised: S3 Block Public Access not enabled at account level."),
    (-6, 10, 20, "Rohan Iyer", "Internal Auditor", "Finding raised", "Audit", "F-110", "Minor nonconformity raised: two leavers retained VPN access for more than five days."),
    (-3, 14, 40, "Vikram Desai", "Head of Cloud Operations", "Action marked Done", "Remediation", "A-018", "S3 account and organisation public access blocks enabled. Awaiting audit verification."),
]


def seed_database() -> None:
    """Insert the full Nexora baseline. Assumes an empty database."""
    created = _ts(-120)
    now = now_ts()

    # 1. Users -----------------------------------------------------------------
    for name, email, role, title, department, is_persona in USERS:
        db.execute(
            "INSERT INTO users (name, email, role, title, department, is_persona) VALUES (?, ?, ?, ?, ?, ?)",
            (name, email, role, title, department, is_persona),
        )

    # 2. Controls + evidence register -----------------------------------------
    control_rows = _read_csv("security_controls.csv")
    for index, row in enumerate(control_rows):
        status = row["status"]
        tested = _d(-(15 + (index * 7) % 145)) if status in ("Implemented", "Partially Implemented") else None
        description = (
            f"ISO/IEC 27001:2022 Annex A control {row['control_id']}: {row['title']}. "
            f"NIST CSF 2.0 mapping: {row['nist_category']} ({row['nist_function']})."
        )
        db.execute(
            """INSERT INTO controls
               (control_id, framework, title, theme, nist_function, nist_category, description,
                applicable, status, maturity, owner, evidence_ref, last_tested, gap_notes,
                soa_justification, updated_at)
               VALUES (?, 'ISO/IEC 27001:2022', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                row["control_id"], row["title"], row["theme"], row["nist_function"], row["nist_category"],
                description, int(row["applicable"]), status, int(row["maturity"]), row["owner"],
                row["evidence_ref"] or None, tested, row["gap_notes"] or None, row["soa_justification"], now,
            ),
        )
        if row["evidence_ref"]:
            digest_seed = f"{row['evidence_ref']}|{row['control_id']}|{row['title']}".encode()
            fake_hash = hashlib.sha256(digest_seed).hexdigest()
            db.execute(
                """INSERT INTO evidence
                   (evidence_ref, title, description, control_ref, source, collected_by, collected_date,
                    file_name, file_path, file_hash, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    row["evidence_ref"], f"{row['title']} - {status.lower()} evidence",
                    f"{status} test evidence for {row['control_id']} ({row['title']}). Retained by {row['owner']}.",
                    row["control_id"], "ISMS evidence register", row["owner"], tested,
                    None, None, fake_hash, now,
                ),
            )

    # 3. Risks -----------------------------------------------------------------
    for row in _read_csv("sample_risks.csv"):
        inherent_score, inherent_level = rate_risk(int(row["likelihood"]), int(row["impact"]))
        residual_l, residual_i = int(row["residual_likelihood"]), int(row["residual_impact"])
        validate_residual(int(row["likelihood"]), int(row["impact"]), residual_l, residual_i)
        residual_score, residual_level = rate_risk(residual_l, residual_i)
        target_offset, review_offset = RISK_DATE_OFFSETS[row["risk_id"]]
        approved_by = row["approved_by"] or None
        approved_at = _d(-20) if row["risk_id"] == "R-006" else None
        created_offset = -90 - (int(row["risk_id"].split("-")[1]) * 3)
        db.execute(
            """INSERT INTO risks
               (risk_id, title, description, category, asset, owner, department, likelihood, impact,
                inherent_score, inherent_level, residual_likelihood, residual_impact, residual_score,
                residual_level, risk_response, treatment_summary, target_date, review_date, status,
                acceptance_status, approved_by, approved_at, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                row["risk_id"], row["title"], row["description"], row["category"], row["asset"], row["owner"],
                row["department"], int(row["likelihood"]), int(row["impact"]), inherent_score, inherent_level,
                residual_l, residual_i, residual_score, residual_level, row["risk_response"],
                row["treatment_summary"], _d(target_offset), _d(review_offset), row["status"],
                row["acceptance_status"], approved_by, approved_at, _ts(created_offset), now,
            ),
        )

    # 4. Questionnaire template ------------------------------------------------
    questions = _read_csv("vendor_questionnaire.csv")
    for question in questions:
        db.execute(
            "INSERT INTO questionnaire_questions (question_id, category, question, weight, guidance) VALUES (?, ?, ?, ?, ?)",
            (question["question_id"], question["category"], question["question"], int(question["weight"]), question["guidance"]),
        )
    question_map = {q["question_id"]: {"question_id": q["question_id"], "weight": int(q["weight"])} for q in questions}

    # 5. Vendors, scores and questionnaire answers ------------------------------
    for row in _read_csv("vendors.csv"):
        vendor_id = row["vendor_id"]
        assessment_offset, reassessment_offset = VENDOR_DATE_OFFSETS[vendor_id]
        inherent = inherent_vendor_risk(row["criticality"], row["data_access"])
        answers = VENDOR_ANSWERS.get(vendor_id)
        if answers:
            result = score_questionnaire(question_map.values(), answers)
            security_score, risk_score, rating = result["security_score"], result["risk_score"], result["risk_rating"]
        else:
            security_score = risk_score = rating = None
        created_offset = assessment_offset if assessment_offset is not None else -15
        db.execute(
            """INSERT INTO vendors
               (vendor_id, name, category, service_description, data_access, criticality, country,
                contact_name, contact_email, inherent_risk, onboarding_status, security_score, risk_score,
                risk_rating, assessment_date, reassessment_date, acceptance_status, acceptance_justification,
                approved_by, approved_at, notes, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                vendor_id, row["name"], row["category"], row["service_description"], row["data_access"],
                row["criticality"], row["country"], row["contact_name"], row["contact_email"], inherent,
                row["onboarding_status"], security_score, risk_score, rating,
                _d(assessment_offset) if assessment_offset is not None else None,
                _d(reassessment_offset) if reassessment_offset is not None else None,
                row["acceptance_status"], row["acceptance_justification"] or None, None, None,
                row["notes"], _ts(created_offset), now,
            ),
        )
        if answers:
            for qid, response in answers.items():
                db.execute(
                    """INSERT INTO vendor_questionnaires (vendor_ref, question_id, response, comments, assessed_date)
                       VALUES (?, ?, ?, ?, ?)""",
                    (vendor_id, qid, response, None, _d(assessment_offset or -10)),
                )

    # 6. Vendor findings -------------------------------------------------------
    for (ref, vendor_ref, title, description, recommendation, severity, status, owner, due, closed, created) in VENDOR_FINDINGS:
        db.execute(
            """INSERT INTO vendor_findings
               (finding_id, vendor_ref, title, description, recommendation, severity, status, owner,
                due_date, closed_date, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                ref, vendor_ref, title, description, recommendation, severity, status, owner,
                _d(due), _d(closed) if closed is not None else None, _ts(created), now,
            ),
        )

    # 7. Policies and version history ------------------------------------------
    for policy in POLICIES:
        created_at = _ts(policy["created"])
        effective_date = _d(policy["effective"]) if policy["effective"] is not None else None
        review_date = _d(policy["review"]) if policy["review"] is not None else None
        approved = policy["status"] == "Approved"
        approved_at = effective_date if approved else None
        db.execute(
            """INSERT INTO policies
               (policy_ref, title, category, owner, version, status, classification, content, change_summary,
                effective_date, next_review_date, approved_by, approved_at, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 'Internal', ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                policy["policy_ref"], policy["title"], policy["category"], policy["owner"], policy["version"],
                policy["status"], policy["content"], policy["change_summary"], effective_date, review_date,
                "Priya Raman" if approved else None, approved_at, created_at, now,
            ),
        )
        if policy["policy_ref"] == "P-002":
            previous = _policy_text(
                "Define acceptable use of Nexora information, devices and accounts.",
                "All workforce members, contractors and third parties who use Nexora assets.",
                [
                    "Use Nexora information only for legitimate business purposes.",
                    "Use unique accounts with multi-factor authentication. Never share passwords.",
                    "Lock devices when unattended and encrypt all laptops through the corporate MDM profile.",
                    "Do not install unapproved software on corporate devices.",
                    "Store customer data only in approved locations. Personal cloud storage is prohibited.",
                    "Report lost or stolen devices and suspected phishing messages immediately.",
                ],
                "The CISO owns this policy. Managers enforce it locally. All staff report security events.",
                "Information Security Policy (P-001), Access Control Policy (P-003).",
            )
            db.execute(
                """INSERT INTO policy_versions
                   (policy_ref, version, title, content, change_summary, status, approved_by, approved_at, created_at)
                   VALUES ('P-002', '1.0', ?, ?, 'Initial release.', 'Approved', 'Priya Raman', ?, ?)""",
                (policy["title"], previous, _d(-400), _ts(-410)),
            )
        if approved:
            db.execute(
                """INSERT INTO policy_versions
                   (policy_ref, version, title, content, change_summary, status, approved_by, approved_at, created_at)
                   VALUES (?, ?, ?, ?, ?, 'Approved', 'Priya Raman', ?, ?)""",
                (
                    policy["policy_ref"], policy["version"], policy["title"], policy["content"],
                    policy["change_summary"], approved_at, created_at,
                ),
            )

    # 8. Audits ---------------------------------------------------------------
    for audit in AUDITS:
        db.execute(
            """INSERT INTO audits
               (audit_ref, title, scope, criteria, objective, methodology, lead_auditor, auditee,
                planned_start, planned_end, actual_end, status, conclusion, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                audit["audit_ref"], audit["title"], audit["scope"], audit["criteria"], audit["objective"],
                audit["methodology"], audit["lead_auditor"], audit["auditee"], _d(audit["start"]), _d(audit["end"]),
                _d(audit["actual_end"]) if audit["actual_end"] is not None else None, audit["status"],
                audit["conclusion"], _ts(audit["start"] - 10), now,
            ),
        )

    # 9. Audit findings --------------------------------------------------------
    for finding in AUDIT_FINDINGS:
        severity = severity_from_classification(finding["classification"])
        db.execute(
            """INSERT INTO audit_findings
               (finding_ref, audit_ref, title, description, criterion_ref, classification, severity,
                root_cause, evidence_ref, status, owner, due_date, closed_date, closure_note, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                finding["finding_ref"], finding["audit_ref"], finding["title"], finding["description"],
                finding["criterion_ref"], finding["classification"], severity, finding["root_cause"],
                finding["evidence_ref"], finding["status"], finding["owner"], _d(finding["due"]),
                _d(finding["closed"]) if finding["closed"] is not None else None, finding["closure_note"],
                _ts(min(-5, finding["due"] - 20)), now,
            ),
        )

    # 10. Remediation actions and update history -------------------------------
    for (ref, title, description, source_type, source_ref, owner, priority, due_offset, status,
         progress, evidence, completed_offset, created_offset) in ACTIONS:
        completed_at = _d(completed_offset) if completed_offset is not None else None
        db.execute(
            """INSERT INTO remediation_actions
               (action_ref, title, description, source_type, source_ref, owner, priority, due_date, status,
                progress, completion_evidence, created_at, updated_at, completed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                ref, title, description, source_type, source_ref, owner, priority, _d(due_offset), status,
                progress, evidence or None, _ts(created_offset), now, completed_at,
            ),
        )
        db.execute(
            """INSERT INTO remediation_updates (action_ref, note, progress, status, updated_by, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (ref, f"Action created from {source_type.lower()} {source_ref}.", 0, "Open", owner, _ts(created_offset)),
        )
        if status != "Open":
            note = (
                f"Closure evidence recorded: {evidence}"
                if status in ("Done", "Closed") and evidence
                else f"Progress updated to {progress}% ({status})."
            )
            db.execute(
                """INSERT INTO remediation_updates (action_ref, note, progress, status, updated_by, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (ref, note, progress, status, owner, _ts(completed_offset if completed_offset is not None else -2)),
            )

    # 11. Historical audit trail -----------------------------------------------
    for offset, hour, minute, name, role, action, entity_type, entity_ref, details in HISTORY:
        stamp = (datetime.now() + timedelta(days=offset)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        db.execute(
            "INSERT INTO audit_log (timestamp, user_name, role, action, entity_type, entity_ref, details) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (stamp.strftime("%Y-%m-%d %H:%M:%S"), name, role, action, entity_type, entity_ref, details),
        )
    db.log_action(
        "Baseline seeded",
        "Database",
        "Nexora GRC baseline",
        {
            "risks": 16, "controls": 93, "evidence_items": 73, "vendors": 11, "vendor_findings": 6,
            "policies": 10, "audits": 4, "audit_findings": 11, "remediation_actions": 31,
        },
        user_name="System",
        role="System",
    )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Seed the RISKOPS demo database.")
    parser.add_argument("--reset", action="store_true", help="Drop existing tables, recreate schema and seed.")
    args = parser.parse_args()
    if args.reset:
        db.reset_db()
        print(f"Reset and seeded database at {db.get_db_path()}")
    else:
        db.init_db(seed=True)
        print(f"Database ready at {db.get_db_path()}")


if __name__ == "__main__":
    main()
