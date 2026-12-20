# EvidenceChain — Digital Forensic Tracker

DBMS academic project for digital evidence management and forensic investigation. The project uses a React and TypeScript interface, a Python FastAPI backend, SQLAlchemy relational data access and PostgreSQL 16.

## Run the web application

### Option A — Docker Desktop (recommended)

1. Ensure Docker Desktop is running.
2. Open this directory and double-click **Start_EVIDENCECHAIN.bat**, or execute:

```powershell
docker compose up -d --build
```

3. Open **http://127.0.0.1:8089**. The first start downloads the required images and builds the application. Wait until the service is ready.
4. Sign in with a sample account below.

The PostgreSQL database initializes automatically. Its records persist in the Docker volume after a normal shutdown. Run `docker compose down` or double-click **Stop_EVIDENCECHAIN.bat** to stop the application.

If port 8089 is in use, set `APP_PORT` in an environment file or PowerShell before starting. For example, `$env:APP_PORT=8090` and then open port 8090.

### Option B — Local development

Install Python 3.11+, Node.js 20+ and PostgreSQL 16. Create a database named `evidencechain`, and set its database connection URL before running the server:

```powershell
cd backend
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
$env:DATABASE_URL="postgresql+psycopg://YOUR_USER:YOUR_PASSWORD@127.0.0.1:5432/evidencechain"
$env:APP_SECRET="replace-with-a-random-secret"
./.venv/Scripts/python.exe -m uvicorn main:app --reload --port 8000
```

Run the frontend development server in a separate terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. To produce the frontend bundle, run `npm run build` inside `frontend` and restart the FastAPI server. FastAPI then serves the production bundle at http://127.0.0.1:8000. The Vite development server proxies API requests to port 8000. The interactive API documentation is at `/docs`.

## Demonstration credentials

All eight synthetic accounts use the password **EvidenceChain123!**.

| Email | Role | Typical actions |
| --- | --- | --- |
| admin@evidencechain.test | Administrator | All workflows, user access, assignments and audit |
| isha@evidencechain.test | Investigator | Evidence, transfers, hash verification, reassignment requests |
| rohan@evidencechain.test | Evidence Officer | Evidence registration, custody and integrity |
| ananya@evidencechain.test | Reviewer | Assignments, reassignment review and activity log |
| maya@evidencechain.test | Investigator | Forensic case and evidence work |
| kabir@evidencechain.test | Investigator | Network forensic work |
| vikram@evidencechain.test | Investigator | Incident response |
| neha@evidencechain.test | Evidence Officer | Evidence control |

## Working features

- **Dashboard** — active investigations, evidence counts, custody activity, status distribution and integrity results.
- **Case management** — create cases, set priorities and change status. Closing a case completes its active assignment.
- **Assignment management** — assign the primary investigator, add and remove participants, submit reassignment requests, approve or reject requests, record assignment history. Approval preserves the historical assignment and creates a new active assignment.
- **Evidence registry** — record evidence metadata, source, size, SHA-256 and initial acquisition. SHA-256 can be entered manually or computed from a selected local file in the browser.
- **Chain of custody** — record acquisition, transfer, analysis, storage, return and release. Current custodian and storage location are derived from the latest event.
- **Integrity verification** — compare the observed SHA-256 against the original fingerprint, save the result and retain the verification history.
- **User access** — sign in, view role permissions, create accounts and assign one or multiple access roles as an administrator.
- **Audit and reporting** — track recorded actions and export cases, assignments, evidence, custody, integrity and audit records as CSV.

## Database model

The first ten tables implement the entities from the supplied traditional Chen ER diagram. A copy is included in `docs/EVIDENCECHAIN_Chen_ER_Diagram.pdf`.

| Chen entity | PostgreSQL table | Identifier / reference |
| --- | --- | --- |
| USER | users | user_id |
| ROLE | roles | role_id |
| PERMISSION | permissions | permission_id |
| USER_ROLES | user_roles | user_id + role_id |
| ROLE_PERMISSIONS | role_permissions | role_id + permission_id |
| CASE | cases | case_id |
| CASE_ASSIGNMENT | case_assignments | assignment_id |
| ASSIGNMENT_PARTICIPANT | assignment_participants | assignment_id + investigator_id |
| ASSIGNMENT_REASSIGNMENT_REQUEST | assignment_reassignment_requests | request_id |
| ASSIGNMENT_HISTORY | assignment_history | history_id |

All confirmed attributes and distinct USER references from the original ER diagram are preserved. Missing attribute lists were completed with implementation-specific identifiers and fields required by the web application. The proposed investigator foreign key on reassignment requests enables the approval workflow.

Four application extensions support digital evidence functionality that was outside the confirmed ER diagram: `evidence`, `custody_events`, `integrity_checks` and `audit_logs`. These are normalized relational tables with foreign keys to cases, evidence and users. The supplied original ER diagram remains the source for the confirmed assignment and access-control relationships.

Design features include:

- Junction tables with composite primary keys for M:N user-role and role-permission relationships.
- A PostgreSQL partial unique index allowing only one active assignment per case and one pending request per assignment.
- Foreign keys and CHECK constraints to prevent invalid relationships and workflow statuses.
- Transactions and row locks for reassignment approval, case closure and custody handover.
- PostgreSQL triggers that reject historical record updates/deletes, enforce custody continuity and validate recorded hash results.
- A role-based authorization check on server-side mutation endpoints, PBKDF2 password hashing and signed expiring session tokens.
- Derived current possession and integrity status from chronological event history.

## Sample dataset

All case descriptions, personnel, evidence records and fingerprints are synthetic. No actual investigation files are stored in the dataset.

| Table | Seed rows |
| --- | ---: |
| users | 8 |
| roles | 4 |
| permissions | 10 |
| user_roles | 8 |
| role_permissions | 24 |
| cases | 8 |
| case_assignments | 9 |
| assignment_participants | 16 |
| assignment_reassignment_requests | 3 |
| assignment_history | 14 |
| evidence | 28 |
| custody_events | 95 |
| integrity_checks | 21 |
| audit_logs | 8 |
| **Total** | **256** |

The dataset includes open, investigating and closed cases, a pending reassignment request, approved and rejected historical requests, multiple custody states and two deliberate synthetic integrity mismatches for demonstration.

`dataset/` contains all 14 tables as CSV and a PostgreSQL seed script. User password hashes are omitted from the public user CSV. The SQL seed and application seed include password hashes for the documented demo accounts.

## SQL demonstration

The database model and PostgreSQL constraints are in `backend/schema.py` and `backend/postgres_constraints.sql`. A standalone PostgreSQL schema is included as `schema.sql`. For a new, empty PostgreSQL database, execute `schema.sql` then `dataset/seed.sql` to create and populate the data manually. Alternatively, let the API initialize and seed through SQLAlchemy.

`queries.sql` includes eight academic queries covering joins, grouping, aggregate counts, role permissions, null reviewer participation, common table expressions, window functions and custody continuity.

## Suggested project demonstration

1. Sign in as the administrator and browse the dashboard.
2. Create a case and assign an investigator.
3. Add a supporting participant to the assignment.
4. Submit and review a reassignment request, then examine the preserved assignment history.
5. Register digital evidence using a SHA-256 value or calculate its hash from a local file.
6. Transfer the evidence to an evidence officer and examine the ledger.
7. Compare matching and deliberately mismatching hashes.
8. Export a custody report and view the audit trail.
9. Sign in as a non-administrator to demonstrate server-side access control.

## Verification and deployment scope

The backend workflows were exercised against an isolated PostgreSQL 16 database, including the append-only trigger, zero custody continuity gaps, role restrictions, case closure, reassignment approval, evidence creation, transfers, hash comparisons and CSV export. The standalone PostgreSQL schema and seed SQL were imported successfully into an empty database. The TypeScript frontend was compiled with a successful Vite production build, and the running dashboard, evidence detail drawer and custody-transfer form were checked in the browser.

This is a local academic application for recording and examining synthetic evidence metadata. Its preconfigured demo accounts, local HTTP endpoint and demo secret are intended for classroom use. Deploying for real investigations would require application-specific security hardening, institutional policies, identity management and operational controls.
