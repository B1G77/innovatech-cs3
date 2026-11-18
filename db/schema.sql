-- HR database schema (database "hr"). Idempotent: safe to apply on every deploy.
-- employees holds only the fields the case asks for (GDPR data minimisation), plus timestamps.
CREATE TABLE IF NOT EXISTS employees (
  id          BIGSERIAL PRIMARY KEY,
  name        TEXT NOT NULL,
  email       TEXT NOT NULL UNIQUE,
  department  TEXT NOT NULL,
  status      TEXT NOT NULL DEFAULT 'onboarding'
              CHECK (status IN ('onboarding', 'active', 'failed', 'offboarding', 'offboarded')),
  role        TEXT NOT NULL CHECK (role IN ('hr', 'developer', 'finance', 'it-admin')),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Who did what to which employee, and when (P3-01 auditability). Rows are only ever added.
CREATE TABLE IF NOT EXISTS audit_log (
  id          BIGSERIAL PRIMARY KEY,
  at          TIMESTAMPTZ NOT NULL DEFAULT now(),
  actor       TEXT NOT NULL,
  action      TEXT NOT NULL,
  employee_id BIGINT REFERENCES employees (id),
  detail      JSONB
);

CREATE INDEX IF NOT EXISTS audit_log_employee ON audit_log (employee_id);
