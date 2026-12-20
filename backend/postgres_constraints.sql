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
