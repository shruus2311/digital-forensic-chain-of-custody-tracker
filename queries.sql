-- 1. Case registry with evidence counts (LEFT JOIN retains cases without evidence).
SELECT c.case_number, c.title, c.priority, c.status, COUNT(e.evidence_id) AS evidence_count
FROM cases c LEFT JOIN evidence e ON c.case_id=e.case_id
GROUP BY c.case_id ORDER BY c.opened_at DESC;

-- 2. Active case assignments, investigator and allocating administrator.
SELECT c.case_number, c.title, lead.full_name AS primary_investigator,
       assigner.full_name AS assigned_by, a.assignment_date
FROM case_assignments a
JOIN cases c ON c.case_id=a.case_id
JOIN users lead ON lead.user_id=a.primary_investigator_id
JOIN users assigner ON assigner.user_id=a.assigned_by
WHERE a.status='Active';

-- 3. Current evidence custodian and most recent integrity result.
WITH ranked_custody AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY evidence_id ORDER BY event_id DESC) AS rn
    FROM custody_events
), ranked_checks AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY evidence_id ORDER BY check_id DESC) AS rn
    FROM integrity_checks
)
SELECT e.evidence_number, e.label, u.full_name AS custodian, ce.location,
       ce.event_type, COALESCE(ic.result,'Pending') AS integrity
FROM evidence e JOIN ranked_custody ce ON ce.evidence_id=e.evidence_id AND ce.rn=1
JOIN users u ON u.user_id=ce.to_user_id
LEFT JOIN ranked_checks ic ON ic.evidence_id=e.evidence_id AND ic.rn=1
ORDER BY e.evidence_number;

-- 4. Full chronological custody history with acquisition shown as an external origin.
SELECT e.evidence_number, ce.event_type, sender.full_name AS previous_custodian,
       receiver.full_name AS receiving_custodian, ce.location, ce.reason, ce.event_at
FROM custody_events ce JOIN evidence e ON e.evidence_id=ce.evidence_id
LEFT JOIN users sender ON sender.user_id=ce.from_user_id
JOIN users receiver ON receiver.user_id=ce.to_user_id
ORDER BY e.evidence_number, ce.event_id;

-- 5. Find recorded integrity mismatches.
SELECT e.evidence_number, e.label, e.sha256 AS acquisition_hash, i.observed_hash,
       u.full_name AS checked_by, i.checked_at
FROM integrity_checks i JOIN evidence e ON e.evidence_id=i.evidence_id
JOIN users u ON u.user_id=i.checked_by WHERE i.result='Mismatch';

-- 6. Effective role permissions (M:N user-role and role-permission relations).
SELECT DISTINCT u.full_name, r.name AS role, p.code AS permission
FROM users u JOIN user_roles ur ON ur.user_id=u.user_id
JOIN roles r ON r.role_id=ur.role_id
JOIN role_permissions rp ON rp.role_id=r.role_id
JOIN permissions p ON p.permission_id=rp.permission_id
ORDER BY u.full_name, r.name, p.code;

-- 7. Pending requests with optional reviewer.
SELECT rr.request_id, c.case_number, requesting.full_name AS requested_by,
       replacement.full_name AS proposed_investigator, reviewing.full_name AS reviewed_by, rr.reason
FROM assignment_reassignment_requests rr
JOIN case_assignments a ON a.assignment_id=rr.assignment_id
JOIN cases c ON c.case_id=a.case_id
JOIN users requesting ON requesting.user_id=rr.requested_by
JOIN users replacement ON replacement.user_id=rr.proposed_investigator_id
LEFT JOIN users reviewing ON reviewing.user_id=rr.reviewed_by
WHERE rr.status='Pending';

-- 8. Verify continuity across custody events using LAG.
WITH chain AS (
    SELECT *, LAG(to_user_id) OVER(PARTITION BY evidence_id ORDER BY event_id) AS previous_receiver
    FROM custody_events
)
SELECT evidence_id, event_id, previous_receiver, from_user_id
FROM chain WHERE from_user_id IS DISTINCT FROM previous_receiver;
-- Expected result for valid sample data: zero rows.
