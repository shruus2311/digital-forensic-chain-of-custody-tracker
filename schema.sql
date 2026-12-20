-- EVIDENCECHAIN PostgreSQL 16 schema. Execute against an empty database.

BEGIN;

CREATE TABLE permissions (
	permission_id SERIAL NOT NULL, 
	code VARCHAR(80) NOT NULL, 
	description TEXT NOT NULL, 
	PRIMARY KEY (permission_id), 
	UNIQUE (code)
);

CREATE TABLE roles (
	role_id SERIAL NOT NULL, 
	name VARCHAR(60) NOT NULL, 
	description TEXT NOT NULL, 
	PRIMARY KEY (role_id), 
	UNIQUE (name)
);

CREATE TABLE users (
	user_id SERIAL NOT NULL, 
	full_name VARCHAR(120) NOT NULL, 
	email VARCHAR(150) NOT NULL, 
	password_hash TEXT NOT NULL, 
	department VARCHAR(100) NOT NULL, 
	active INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (user_id), 
	UNIQUE (email)
);

CREATE TABLE audit_logs (
	audit_id SERIAL NOT NULL, 
	performed_by INTEGER NOT NULL, 
	action VARCHAR(80) NOT NULL, 
	entity VARCHAR(50) NOT NULL, 
	entity_id INTEGER NOT NULL, 
	detail TEXT NOT NULL, 
	performed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (audit_id), 
	FOREIGN KEY(performed_by) REFERENCES users (user_id)
);

CREATE TABLE cases (
	case_id SERIAL NOT NULL, 
	case_number VARCHAR(30) NOT NULL, 
	title VARCHAR(180) NOT NULL, 
	case_type VARCHAR(60) NOT NULL, 
	priority VARCHAR(20) NOT NULL, 
	status VARCHAR(25) NOT NULL, 
	description TEXT NOT NULL, 
	opened_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER NOT NULL, 
	PRIMARY KEY (case_id), 
	CONSTRAINT case_priority CHECK (priority IN ('Critical','High','Medium','Low')), 
	CONSTRAINT case_status CHECK (status IN ('Open','Investigating','Closed')), 
	UNIQUE (case_number), 
	FOREIGN KEY(created_by) REFERENCES users (user_id)
);

CREATE TABLE role_permissions (
	role_id INTEGER NOT NULL, 
	permission_id INTEGER NOT NULL, 
	PRIMARY KEY (role_id, permission_id), 
	FOREIGN KEY(role_id) REFERENCES roles (role_id), 
	FOREIGN KEY(permission_id) REFERENCES permissions (permission_id)
);

CREATE TABLE user_roles (
	user_id INTEGER NOT NULL, 
	role_id INTEGER NOT NULL, 
	PRIMARY KEY (user_id, role_id), 
	FOREIGN KEY(user_id) REFERENCES users (user_id), 
	FOREIGN KEY(role_id) REFERENCES roles (role_id)
);

CREATE TABLE case_assignments (
	assignment_id SERIAL NOT NULL, 
	case_id INTEGER NOT NULL, 
	primary_investigator_id INTEGER NOT NULL, 
	assigned_by INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	assignment_date TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (assignment_id), 
	CONSTRAINT assignment_status CHECK (status IN ('Active','Completed','Reassigned')), 
	FOREIGN KEY(case_id) REFERENCES cases (case_id), 
	FOREIGN KEY(primary_investigator_id) REFERENCES users (user_id), 
	FOREIGN KEY(assigned_by) REFERENCES users (user_id)
);

CREATE INDEX ix_case_assignments_case ON case_assignments (case_id);

CREATE UNIQUE INDEX uq_case_active_assignment ON case_assignments (case_id) WHERE status = 'Active';

CREATE TABLE evidence (
	evidence_id SERIAL NOT NULL, 
	evidence_number VARCHAR(30) NOT NULL, 
	case_id INTEGER NOT NULL, 
	label VARCHAR(150) NOT NULL, 
	category VARCHAR(50) NOT NULL, 
	description TEXT NOT NULL, 
	source VARCHAR(150) NOT NULL, 
	serial_number VARCHAR(100), 
	sha256 VARCHAR(64) NOT NULL, 
	size_bytes BIGINT NOT NULL, 
	acquired_by INTEGER NOT NULL, 
	acquired_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (evidence_id), 
	CONSTRAINT evidence_metadata CHECK (length(sha256) = 64 AND size_bytes >= 0), 
	UNIQUE (evidence_number), 
	FOREIGN KEY(case_id) REFERENCES cases (case_id), 
	FOREIGN KEY(acquired_by) REFERENCES users (user_id)
);

CREATE INDEX ix_evidence_case ON evidence (case_id);

CREATE TABLE assignment_history (
	history_id SERIAL NOT NULL, 
	assignment_id INTEGER NOT NULL, 
	performed_by INTEGER NOT NULL, 
	action VARCHAR(80) NOT NULL, 
	reason TEXT NOT NULL, 
	performed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (history_id), 
	FOREIGN KEY(assignment_id) REFERENCES case_assignments (assignment_id), 
	FOREIGN KEY(performed_by) REFERENCES users (user_id)
);

CREATE INDEX ix_history_assignment ON assignment_history (assignment_id);

CREATE TABLE assignment_participants (
	assignment_id INTEGER NOT NULL, 
	investigator_id INTEGER NOT NULL, 
	participant_role VARCHAR(50) NOT NULL, 
	removed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (assignment_id, investigator_id), 
	FOREIGN KEY(assignment_id) REFERENCES case_assignments (assignment_id), 
	FOREIGN KEY(investigator_id) REFERENCES users (user_id)
);

CREATE TABLE assignment_reassignment_requests (
	request_id SERIAL NOT NULL, 
	assignment_id INTEGER NOT NULL, 
	requested_by INTEGER NOT NULL, 
	reviewed_by INTEGER, 
	proposed_investigator_id INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	reason TEXT NOT NULL, 
	review_comments TEXT, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (request_id), 
	CONSTRAINT request_status CHECK (status IN ('Pending','Approved','Rejected')), 
	CONSTRAINT request_review CHECK ((status = 'Pending' AND reviewed_by IS NULL AND reviewed_at IS NULL) OR (status <> 'Pending' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)), 
	FOREIGN KEY(assignment_id) REFERENCES case_assignments (assignment_id), 
	FOREIGN KEY(requested_by) REFERENCES users (user_id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (user_id), 
	FOREIGN KEY(proposed_investigator_id) REFERENCES users (user_id)
);

CREATE INDEX ix_requests_assignment ON assignment_reassignment_requests (assignment_id);

CREATE UNIQUE INDEX uq_assignment_pending_request ON assignment_reassignment_requests (assignment_id) WHERE status = 'Pending';

CREATE TABLE custody_events (
	event_id SERIAL NOT NULL, 
	evidence_id INTEGER NOT NULL, 
	event_type VARCHAR(30) NOT NULL, 
	from_user_id INTEGER, 
	to_user_id INTEGER NOT NULL, 
	recorded_by INTEGER NOT NULL, 
	location VARCHAR(150) NOT NULL, 
	reason TEXT NOT NULL, 
	event_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (event_id), 
	CONSTRAINT custody_type CHECK (event_type IN ('Acquisition','Transfer','Analysis','Storage','Return','Release')), 
	CONSTRAINT custody_parties CHECK ((event_type='Acquisition' AND from_user_id IS NULL) OR (event_type<>'Acquisition' AND from_user_id IS NOT NULL AND from_user_id<>to_user_id)), 
	FOREIGN KEY(evidence_id) REFERENCES evidence (evidence_id), 
	FOREIGN KEY(from_user_id) REFERENCES users (user_id), 
	FOREIGN KEY(to_user_id) REFERENCES users (user_id), 
	FOREIGN KEY(recorded_by) REFERENCES users (user_id)
);

CREATE INDEX ix_custody_chain ON custody_events (evidence_id, event_id);

CREATE TABLE integrity_checks (
	check_id SERIAL NOT NULL, 
	evidence_id INTEGER NOT NULL, 
	checked_by INTEGER NOT NULL, 
	observed_hash VARCHAR(64) NOT NULL, 
	result VARCHAR(12) NOT NULL, 
	notes TEXT NOT NULL, 
	checked_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (check_id), 
	CONSTRAINT integrity_result CHECK (length(observed_hash) = 64 AND result IN ('Verified','Mismatch')), 
	FOREIGN KEY(evidence_id) REFERENCES evidence (evidence_id), 
	FOREIGN KEY(checked_by) REFERENCES users (user_id)
);

CREATE INDEX ix_integrity_evidence ON integrity_checks (evidence_id, check_id);

-- PostgreSQL protects append-only records and validates custody continuity independently of the API.
CREATE OR REPLACE FUNCTION reject_history_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'Historical records are append-only';
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='valid_acquisition_hash' AND conrelid='evidence'::regclass) THEN
    ALTER TABLE evidence ADD CONSTRAINT valid_acquisition_hash CHECK (sha256 ~ '^[0-9a-f]{64}$');
  END IF;
END $$;
DO $$
DECLARE relation_name text;
BEGIN
  FOREACH relation_name IN ARRAY ARRAY['custody_events','integrity_checks','assignment_history','audit_logs','evidence']
  LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'protect_' || relation_name AND tgrelid = relation_name::regclass) THEN
      EXECUTE format('CREATE TRIGGER %I BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION reject_history_mutation()', 'protect_' || relation_name, relation_name);
    END IF;
  END LOOP;
END $$;

CREATE OR REPLACE FUNCTION validate_custody() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE previous custody_events%ROWTYPE; item evidence%ROWTYPE;
BEGIN
  SELECT * INTO item FROM evidence WHERE evidence_id=NEW.evidence_id FOR UPDATE;
  SELECT * INTO previous FROM custody_events WHERE evidence_id=NEW.evidence_id ORDER BY event_id DESC LIMIT 1;
  IF NOT FOUND THEN
    IF NEW.event_type <> 'Acquisition' OR NEW.to_user_id <> item.acquired_by OR NEW.event_at <> item.acquired_at THEN
      RAISE EXCEPTION 'First custody event must match acquisition';
    END IF;
  ELSE
    IF NEW.event_type='Acquisition' OR previous.event_type='Release'
       OR NEW.from_user_id IS DISTINCT FROM previous.to_user_id OR NEW.event_at < previous.event_at THEN
      RAISE EXCEPTION 'Invalid chain of custody transition';
    END IF;
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS validate_custody_insert ON custody_events;
CREATE TRIGGER validate_custody_insert BEFORE INSERT ON custody_events FOR EACH ROW EXECUTE FUNCTION validate_custody();

CREATE OR REPLACE FUNCTION validate_integrity_result() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE expected text;
BEGIN
  SELECT sha256 INTO expected FROM evidence WHERE evidence_id=NEW.evidence_id;
  IF NEW.observed_hash !~ '^[0-9a-f]{64}$' OR NEW.result <> (CASE WHEN expected=NEW.observed_hash THEN 'Verified' ELSE 'Mismatch' END) THEN
    RAISE EXCEPTION 'Hash comparison result is invalid';
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS validate_integrity_insert ON integrity_checks;
CREATE TRIGGER validate_integrity_insert BEFORE INSERT ON integrity_checks FOR EACH ROW EXECUTE FUNCTION validate_integrity_result();


COMMIT;
