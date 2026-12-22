-- ============================================================
-- HelpDesk AI - PostgreSQL Schema & Synthetic Seed Data
-- Organization: Northstar Labs Inc. (Fictional Demo Data Only)
--
-- WARNING: Demonstration authentication only.
-- Synthetic demo passcodes (hashed below with PBKDF2-SHA256):
--   E101 -> demo-e101  (Software Engineer)
--   E102 -> demo-e102  (Data Scientist)
--   E103 -> demo-e103  (HR Manager - NO unrestricted cross-employee access)
-- ============================================================

CREATE TABLE IF NOT EXISTS employees (
    employee_id     VARCHAR(16) PRIMARY KEY,
    full_name       VARCHAR(120) NOT NULL,
    email           VARCHAR(160) UNIQUE NOT NULL,
    role            VARCHAR(80) NOT NULL,
    department      VARCHAR(80) NOT NULL,
    location        VARCHAR(80) NOT NULL,
    passcode_hash   TEXT NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS leave_balances (
    employee_id         VARCHAR(16) PRIMARY KEY
                        REFERENCES employees(employee_id) ON DELETE CASCADE,
    annual_entitlement  INTEGER NOT NULL CHECK (annual_entitlement >= 0),
    annual_used         INTEGER NOT NULL CHECK (annual_used >= 0),
    annual_remaining    INTEGER NOT NULL CHECK (annual_remaining >= 0),
    sick_remaining      INTEGER NOT NULL CHECK (sick_remaining >= 0),
    floating_remaining  INTEGER NOT NULL CHECK (floating_remaining >= 0),
    carryover_remaining INTEGER NOT NULL DEFAULT 0 CHECK (carryover_remaining >= 0),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS devices (
    device_id       VARCHAR(24) PRIMARY KEY,
    employee_id     VARCHAR(16) NOT NULL
                    REFERENCES employees(employee_id) ON DELETE CASCADE,
    device_type     VARCHAR(40) NOT NULL,
    model_name      VARCHAR(120) NOT NULL,
    serial_number   VARCHAR(64) UNIQUE NOT NULL,
    os_version      VARCHAR(60) NOT NULL,
    issued_date     DATE NOT NULL,
    warranty_until  DATE NOT NULL,
    status          VARCHAR(30) NOT NULL DEFAULT 'active'
);

CREATE INDEX IF NOT EXISTS idx_devices_employee ON devices(employee_id);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id       VARCHAR(24) PRIMARY KEY,
    employee_id     VARCHAR(16) NOT NULL
                    REFERENCES employees(employee_id) ON DELETE CASCADE,
    category        VARCHAR(60) NOT NULL,
    priority        VARCHAR(16) NOT NULL DEFAULT 'P3',
    subject         VARCHAR(160) NOT NULL,
    description     TEXT NOT NULL,
    status          VARCHAR(30) NOT NULL DEFAULT 'open',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_tickets_employee ON tickets(employee_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_open_ticket_subject
    ON tickets (employee_id, LOWER(category), LOWER(subject))
    WHERE status IN ('open', 'in_progress');

CREATE TABLE IF NOT EXISTS sessions (
    token_hash      CHAR(64) PRIMARY KEY,
    employee_id     VARCHAR(16) NOT NULL
                    REFERENCES employees(employee_id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at      TIMESTAMPTZ NOT NULL,
    revoked_at      TIMESTAMPTZ NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_employee ON sessions(employee_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at);

-- ============================================================
-- Synthetic Demo Employees (Idempotent Seed)
-- ============================================================
INSERT INTO employees (employee_id, full_name, email, role, department, location, passcode_hash)
VALUES
    (
        'E101',
        'Aarav Patel',
        'aarav.patel@northstar-demo.internal',
        'Software Engineer',
        'Engineering',
        'Bengaluru',
        'pbkdf2_sha256$260000$02ed796b3ef5b4fa77120f2335d44b5d$301fb5317ee0693cbfc316c3cad1fcebbf8356c1ca52dc2493d05e9865b29e56'
    ),
    (
        'E102',
        'Maya Lin',
        'maya.lin@northstar-demo.internal',
        'Data Scientist',
        'Data Science',
        'Austin',
        'pbkdf2_sha256$260000$cb3e5cc72c2095832ee5c67e99a9083a$62483e7a4337f3a205a5e0a4dceae41ed10a7e42034c9fa1da8e3bf589f78dad'
    ),
    (
        'E103',
        'Priya Sharma',
        'priya.sharma@northstar-demo.internal',
        'HR Manager',
        'People & Culture',
        'London',
        'pbkdf2_sha256$260000$8f1e1ea6e167bc73c655540dbe7dbbbf$d11a2c52f83fcbbdf7f92f091d83a363d174e6649fbef3c2cfea740a38344c4a'
    )
ON CONFLICT (employee_id) DO NOTHING;

-- Different leave balances per synthetic employee
INSERT INTO leave_balances (
    employee_id, annual_entitlement, annual_used, annual_remaining,
    sick_remaining, floating_remaining, carryover_remaining
)
VALUES
    ('E101', 20, 6, 14, 10, 2, 2),
    ('E102', 23, 5, 18, 12, 1, 3),
    ('E103', 25, 14, 11, 9, 2, 0)
ON CONFLICT (employee_id) DO NOTHING;

-- Assigned devices per synthetic employee
INSERT INTO devices (
    device_id, employee_id, device_type, model_name, serial_number,
    os_version, issued_date, warranty_until, status
)
VALUES
    ('DEV-101A', 'E101', 'Laptop', 'MacBook Pro 16" M3 Pro', 'SN-NSL-10101', 'macOS 15.2', '2023-01-15', '2026-01-15', 'active'),
    ('DEV-101B', 'E101', 'Monitor', 'Dell UltraSharp U2723QE', 'SN-NSL-10199', 'N/A', '2023-01-20', '2026-01-20', 'active'),
    ('DEV-102A', 'E102', 'Laptop', 'Lenovo ThinkPad P1 Gen 6', 'SN-NSL-10202', 'Ubuntu 24.04 LTS', '2024-06-10', '2027-06-10', 'active'),
    ('DEV-103A', 'E103', 'Laptop', 'Dell Latitude 7440', 'SN-NSL-10303', 'Windows 11 Enterprise', '2025-02-01', '2028-02-01', 'active')
ON CONFLICT (device_id) DO NOTHING;

-- Existing support tickets (strictly owned per employee)
INSERT INTO tickets (
    ticket_id, employee_id, category, priority, subject, description, status
)
VALUES
    (
        'TKT-1001',
        'E101',
        'Hardware Replacement',
        'P3',
        'MacBook battery health below 65%',
        'Synthetic demo ticket: battery drains in under 2 hours; eligible for 3-year lifecycle review.',
        'in_progress'
    ),
    (
        'TKT-1002',
        'E102',
        'Software Request',
        'P3',
        'Request Docker Desktop enterprise license',
        'Synthetic demo ticket: needed for local model evaluation containers.',
        'open'
    ),
    (
        'TKT-1003',
        'E103',
        'Access & MFA',
        'P2',
        'Enroll backup FIDO2 security key',
        'Synthetic demo ticket: registering secondary hardware key for HR portal MFA.',
        'resolved'
    )
ON CONFLICT (ticket_id) DO NOTHING;
