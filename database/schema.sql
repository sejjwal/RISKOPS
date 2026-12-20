-- RISKOPS | Enterprise GRC & Risk Management Platform
-- SQLite schema for Nexora Technologies Pvt. Ltd. (fictional scenario)

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    email TEXT,
    role TEXT NOT NULL,
    title TEXT,
    department TEXT,
    is_persona INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS risks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    risk_id TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT,
    category TEXT NOT NULL,
    asset TEXT,
    owner TEXT NOT NULL,
    department TEXT,
    likelihood INTEGER NOT NULL CHECK (likelihood BETWEEN 1 AND 5),
    impact INTEGER NOT NULL CHECK (impact BETWEEN 1 AND 5),
    inherent_score INTEGER NOT NULL,
    inherent_level TEXT NOT NULL,
    residual_likelihood INTEGER NOT NULL CHECK (residual_likelihood BETWEEN 1 AND 5),
    residual_impact INTEGER NOT NULL CHECK (residual_impact BETWEEN 1 AND 5),
    residual_score INTEGER NOT NULL,
    residual_level TEXT NOT NULL,
    risk_response TEXT NOT NULL DEFAULT 'Mitigate',
    treatment_summary TEXT,
    target_date TEXT,
    review_date TEXT,
    status TEXT NOT NULL DEFAULT 'Open',
    acceptance_status TEXT NOT NULL DEFAULT 'Not Requested',
    approved_by TEXT,
    approved_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS controls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    control_id TEXT NOT NULL UNIQUE,
    framework TEXT NOT NULL DEFAULT 'ISO/IEC 27001:2022',
    title TEXT NOT NULL,
    theme TEXT NOT NULL,
    nist_function TEXT NOT NULL,
    nist_category TEXT NOT NULL,
    description TEXT,
    applicable INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'Not Implemented',
    maturity INTEGER NOT NULL DEFAULT 1 CHECK (maturity BETWEEN 0 AND 5),
    owner TEXT,
    evidence_ref TEXT,
    last_tested TEXT,
    gap_notes TEXT,
    soa_justification TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    evidence_ref TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT,
    control_ref TEXT,
    source TEXT,
    collected_by TEXT,
    collected_date TEXT,
    file_name TEXT,
    file_path TEXT,
    file_hash TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vendors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_id TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    service_description TEXT,
    data_access TEXT NOT NULL,
    criticality TEXT NOT NULL,
    country TEXT,
    contact_name TEXT,
    contact_email TEXT,
    inherent_risk TEXT NOT NULL,
    onboarding_status TEXT NOT NULL DEFAULT 'Prospect',
    security_score REAL,
    risk_score REAL,
    risk_rating TEXT,
    assessment_date TEXT,
    reassessment_date TEXT,
    acceptance_status TEXT NOT NULL DEFAULT 'Not Required',
    acceptance_justification TEXT,
    approved_by TEXT,
    approved_at TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS questionnaire_questions (
    question_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    question TEXT NOT NULL,
    weight INTEGER NOT NULL DEFAULT 1,
    guidance TEXT
);

CREATE TABLE IF NOT EXISTS vendor_questionnaires (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_ref TEXT NOT NULL REFERENCES vendors(vendor_id) ON DELETE CASCADE,
    question_id TEXT NOT NULL REFERENCES questionnaire_questions(question_id),
    response TEXT NOT NULL CHECK (response IN ('Yes', 'Partial', 'No', 'N/A')),
    comments TEXT,
    assessed_date TEXT,
    UNIQUE (vendor_ref, question_id)
);

CREATE TABLE IF NOT EXISTS vendor_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_id TEXT NOT NULL UNIQUE,
    vendor_ref TEXT NOT NULL REFERENCES vendors(vendor_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    recommendation TEXT,
    severity TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Open',
    owner TEXT,
    due_date TEXT,
    closed_date TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_ref TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    scope TEXT,
    criteria TEXT,
    objective TEXT,
    methodology TEXT,
    lead_auditor TEXT,
    auditee TEXT,
    planned_start TEXT,
    planned_end TEXT,
    actual_end TEXT,
    status TEXT NOT NULL DEFAULT 'Planned',
    conclusion TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_ref TEXT NOT NULL UNIQUE,
    audit_ref TEXT NOT NULL REFERENCES audits(audit_ref) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    criterion_ref TEXT,
    classification TEXT NOT NULL,
    severity TEXT NOT NULL,
    root_cause TEXT,
    evidence_ref TEXT,
    status TEXT NOT NULL DEFAULT 'Open',
    owner TEXT,
    due_date TEXT,
    closed_date TEXT,
    closure_note TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS policies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    policy_ref TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    owner TEXT NOT NULL,
    version TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Draft',
    classification TEXT NOT NULL DEFAULT 'Internal',
    content TEXT,
    change_summary TEXT,
    effective_date TEXT,
    next_review_date TEXT,
    approved_by TEXT,
    approved_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (policy_ref, version)
);

CREATE TABLE IF NOT EXISTS policy_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    policy_ref TEXT NOT NULL,
    version TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT,
    change_summary TEXT,
    status TEXT NOT NULL,
    approved_by TEXT,
    approved_at TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (policy_ref, version)
);

CREATE TABLE IF NOT EXISTS remediation_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_ref TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT,
    source_type TEXT NOT NULL,
    source_ref TEXT NOT NULL,
    owner TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'Medium',
    due_date TEXT,
    status TEXT NOT NULL DEFAULT 'Open',
    progress INTEGER NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
    completion_evidence TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS remediation_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_ref TEXT NOT NULL REFERENCES remediation_actions(action_ref) ON DELETE CASCADE,
    note TEXT NOT NULL,
    progress INTEGER,
    status TEXT,
    updated_by TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    user_name TEXT NOT NULL,
    role TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_ref TEXT,
    details TEXT
);

CREATE INDEX IF NOT EXISTS idx_risks_level ON risks(residual_level);
CREATE INDEX IF NOT EXISTS idx_controls_theme ON controls(theme);
CREATE INDEX IF NOT EXISTS idx_actions_source ON remediation_actions(source_type, source_ref);
CREATE INDEX IF NOT EXISTS idx_actions_due ON remediation_actions(due_date);
CREATE INDEX IF NOT EXISTS idx_findings_audit ON audit_findings(audit_ref);
CREATE INDEX IF NOT EXISTS idx_audit_log_time ON audit_log(timestamp);
