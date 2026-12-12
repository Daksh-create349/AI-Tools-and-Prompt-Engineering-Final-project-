CREATE TABLE IF NOT EXISTS grievances (
    case_id TEXT PRIMARY KEY,
    complaint_text TEXT NOT NULL,
    language TEXT NOT NULL,
    model TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    current_queue TEXT,
    priority_alert INTEGER NOT NULL DEFAULT 0,
    restricted INTEGER NOT NULL DEFAULT 0,
    urgency TEXT,
    urgency_reason TEXT,
    ward TEXT,
    processing_ms INTEGER,
    failure_code TEXT,
    route_revision INTEGER NOT NULL DEFAULT 0,
    draft_revision INTEGER NOT NULL DEFAULT 0,
    handoff_ready INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS stages (
    id INTEGER PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES grievances(case_id),
    stage TEXT NOT NULL,
    gate TEXT NOT NULL,
    code TEXT NOT NULL,
    elapsed_ms INTEGER NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS stages_case ON stages(case_id);

CREATE TABLE IF NOT EXISTS route_decisions (
    case_id TEXT NOT NULL REFERENCES grievances(case_id),
    revision INTEGER NOT NULL,
    issue_id TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    input_json TEXT NOT NULL,
    decision_json TEXT NOT NULL,
    PRIMARY KEY (case_id, revision, issue_id)
);

CREATE TABLE IF NOT EXISTS drafts (
    case_id TEXT NOT NULL REFERENCES grievances(case_id),
    revision INTEGER NOT NULL,
    route_revision INTEGER NOT NULL,
    digest TEXT NOT NULL,
    draft_json TEXT NOT NULL,
    actor TEXT,
    PRIMARY KEY (case_id, revision)
);

CREATE TABLE IF NOT EXISTS officer_actions (
    id INTEGER PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES grievances(case_id),
    officer_id TEXT NOT NULL,
    action TEXT NOT NULL,
    reason TEXT NOT NULL,
    record_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY,
    case_id TEXT NOT NULL,
    event TEXT NOT NULL,
    actor TEXT,
    data_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_case ON audit_events(case_id);

CREATE TABLE IF NOT EXISTS batches (
    batch_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    pause_until REAL
);

CREATE TABLE IF NOT EXISTS batch_members (
    batch_id TEXT NOT NULL REFERENCES batches(batch_id),
    case_id TEXT NOT NULL REFERENCES grievances(case_id),
    PRIMARY KEY (batch_id, case_id)
);

CREATE TABLE IF NOT EXISTS public_receipts (
    case_id TEXT PRIMARY KEY REFERENCES grievances(case_id),
    tracking_digest TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS public_receipt_aliases (
    original_case_id TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES public_receipts(case_id),
    PRIMARY KEY (original_case_id, case_id)
);

CREATE TABLE IF NOT EXISTS follow_up_messages (
    id INTEGER PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES grievances(case_id),
    sender TEXT NOT NULL CHECK (sender IN ('resident','officer')),
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    request_id TEXT NOT NULL,
    reviewed_at TEXT,
    UNIQUE (case_id, sender, request_id)
);
CREATE INDEX IF NOT EXISTS follow_up_case ON follow_up_messages(case_id, id);
