"""Idempotent synthetic academic dataset. Run against a dedicated demo database."""
import csv
import hashlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy import select, func
import schema as s
from security import hash_password

BASE = datetime(2026, 11, 24, 8, tzinfo=timezone.utc)
DEMO_PASSWORD = "EvidenceChain123!"
PERMISSIONS = {
    "cases.read": "View cases and investigation records",
    "cases.write": "Create cases and update case status",
    "assignments.write": "Allocate investigators and participants",
    "assignments.request": "Submit investigator reassignment requests",
    "assignments.review": "Review reassignment requests",
    "evidence.write": "Register digital evidence",
    "custody.write": "Record custody transfers",
    "integrity.write": "Record evidence hash comparisons",
    "admin.users": "Manage users and access roles",
    "admin.audit": "View administrative activity",
}
ROLE_GRANTS = {
    "Administrator": list(PERMISSIONS),
    "Investigator": ["cases.read","assignments.request","evidence.write","custody.write","integrity.write"],
    "Evidence Officer": ["cases.read","evidence.write","custody.write","integrity.write"],
    "Reviewer": ["cases.read","assignments.write","assignments.review","assignments.request","admin.audit"],
}
PEOPLE = [
    ("Aarav Mehta", "admin", "Administration", "Administrator"),
    ("Isha Patel", "isha", "Digital Forensics", "Investigator"),
    ("Rohan Sen", "rohan", "Evidence Control", "Evidence Officer"),
    ("Maya Rao", "maya", "Digital Forensics", "Investigator"),
    ("Kabir Shah", "kabir", "Network Forensics", "Investigator"),
    ("Ananya Das", "ananya", "Lab Supervision", "Reviewer"),
    ("Vikram Nair", "vikram", "Incident Response", "Investigator"),
    ("Neha Kapoor", "neha", "Evidence Control", "Evidence Officer"),
]
CASE_DATA = [
    ("Unauthorized financial access","Financial Fraud","Critical","Investigating",1),
    ("Corporate email compromise","Data Breach","High","Investigating",3),
    ("Ransomware workstation incident","Malware","Critical","Open",6),
    ("Internal document exfiltration","Insider Threat","High","Investigating",3),
    ("Suspicious mobile application","Mobile Forensics","Medium","Open",1),
    ("Gateway intrusion investigation","Network Intrusion","High","Investigating",4),
    ("Deleted media recovery","Data Recovery","Low","Closed",3),
    ("Account impersonation incident","Identity Theft","Medium","Closed",4),
]
ITEMS = [
    (1,"Finance workstation image","Disk Image",256_000_000_000),
    (1,"Payment server audit logs","Log File",24_000_000),
    (1,"External USB storage","USB Drive",32_000_000_000),
    (1,"Browser session memory","Memory Dump",8_000_000_000),
    (2,"Compromised mailbox export","Email Archive",1_200_000_000),
    (2,"Identity provider logs","Log File",54_000_000),
    (2,"Executive laptop image","Disk Image",512_000_000_000),
    (3,"Encrypted workstation image","Disk Image",256_000_000_000),
    (3,"Volatile process capture","Memory Dump",16_000_000_000),
    (3,"Malware network traffic","Network Capture",430_000_000),
    (3,"Recovery USB drive","USB Drive",16_000_000_000),
    (4,"Employee laptop image","Disk Image",512_000_000_000),
    (4,"File access audit export","Log File",65_000_000),
    (4,"Shared drive snapshot","Cloud Export",4_200_000_000),
    (5,"Android handset extraction","Mobile Device",128_000_000_000),
    (5,"Application activity logs","Log File",19_000_000),
    (5,"Mobile device backup","Cloud Export",9_000_000_000),
    (6,"Firewall packet capture","Network Capture",890_000_000),
    (6,"Gateway authentication logs","Log File",110_000_000),
    (6,"Router configuration archive","Other",8_000_000),
    (7,"Recovered camera card","Disk Image",64_000_000_000),
    (7,"Recovered media archive","Other",2_400_000_000),
    (7,"Portable backup disk","Disk Image",128_000_000_000),
    (8,"Phishing message archive","Email Archive",198_000_000),
    (8,"Browser artifact export","Other",720_000_000),
    (8,"Account access audit","Log File",38_000_000),
    (6,"DNS resolver packet trace","Network Capture",42_000_000),
    (2,"Cloud sharing activity export","Cloud Export",65_000_000),
]


def add(conn, table, **data):
    return conn.execute(table.insert().values(**data)).inserted_primary_key[0]


def seed():
    s.initialize()
    with s.engine.begin() as conn:
        if conn.scalar(select(func.count()).select_from(s.users)):
            return
        permission_ids = {code: add(conn, s.permissions, code=code, description=description) for code,description in PERMISSIONS.items()}
        role_ids = {}
        for name,codes in ROLE_GRANTS.items():
            role_ids[name] = add(conn,s.roles,name=name,description=f"{name} access profile")
            for code in codes:
                conn.execute(s.role_permissions.insert().values(role_id=role_ids[name],permission_id=permission_ids[code]))
        user_ids = []
        for name,login,department,role in PEOPLE:
            uid = add(conn,s.users,full_name=name,email=f"{login}@evidencechain.test",department=department,
                      password_hash=hash_password(DEMO_PASSWORD),active=1,created_at=BASE)
            user_ids.append(uid)
            conn.execute(s.user_roles.insert().values(user_id=uid,role_id=role_ids[role]))
        admin,isha,rohan,maya,kabir,ananya,vikram,neha = user_ids
        case_ids, assignment_ids = [], []
        for index,(title,kind,priority,status,lead) in enumerate(CASE_DATA,1):
            date = BASE+timedelta(days=index)
            cid = add(conn,s.cases,case_number=f"EC-2026-{index:03}",title=title,case_type=kind,
                      priority=priority,status=status,description=f"Synthetic training investigation for {title.lower()}.",
                      created_by=admin,opened_at=date)
            case_ids.append(cid)
            aid = add(conn,s.assignments,case_id=cid,primary_investigator_id=user_ids[lead],assigned_by=admin,
                      status="Completed" if status=="Closed" else "Active",assignment_date=date)
            assignment_ids.append(aid)
            for user in (rohan, neha if index%2 else kabir):
                conn.execute(s.participants.insert().values(assignment_id=aid,investigator_id=user,participant_role="Support",removed_at=None))
            add(conn,s.history,assignment_id=aid,performed_by=admin,action="Assignment created",reason="Initial allocation",performed_at=date)
            add(conn,s.audit,performed_by=admin,action="Case created",entity="Case",entity_id=cid,detail=title,performed_at=date)
        for index, proposed, status in [(0, maya,"Pending"),(1,kabir,"Rejected"),(3,isha,"Approved")]:
            at = BASE+timedelta(days=10+index)
            aid = assignment_ids[index]
            request_id = add(conn,s.requests,assignment_id=aid,requested_by=isha,proposed_investigator_id=proposed,
                reviewed_by=ananya if status!="Pending" else None,status=status,reason="Workload and technical specialization",
                review_comments="Reviewed in training scenario" if status!="Pending" else None,created_at=at,
                reviewed_at=at+timedelta(hours=1) if status!="Pending" else None)
            add(conn,s.history,assignment_id=aid,performed_by=isha,action="Reassignment requested",reason=f"Request #{request_id}",performed_at=at)
            if status != "Pending":
                add(conn,s.history,assignment_id=aid,performed_by=ananya,action=f"Reassignment {status.lower()}",reason="Training review",performed_at=at+timedelta(hours=1))
            if status == "Approved":
                conn.execute(s.assignments.update().where(s.assignments.c.assignment_id==aid).values(status="Reassigned"))
                new_id = add(conn,s.assignments,case_id=case_ids[index],primary_investigator_id=proposed,assigned_by=ananya,
                    status="Active",assignment_date=at+timedelta(hours=1))
                add(conn,s.history,assignment_id=new_id,performed_by=ananya,action="Assignment created",reason=f"Approved request #{request_id}",performed_at=at+timedelta(hours=1))
        for index,(case,label,kind,size) in enumerate(ITEMS,1):
            when = BASE+timedelta(days=case+2,hours=index)
            owner = isha if index%2 else vikram
            sha = hashlib.sha256(f"EVIDENCECHAIN-SYNTHETIC-EVIDENCE-{index}".encode()).hexdigest()
            eid = add(conn,s.evidence,evidence_number=f"EV-2026-{index:04}",case_id=case_ids[case-1],label=label,
                      category=kind,description=f"Simulated evidence record for {label.lower()}.",source="Training scene",
                      serial_number=f"DEMO-{index:04}",sha256=sha,size_bytes=size,acquired_by=owner,acquired_at=when)
            add(conn,s.custody,evidence_id=eid,event_type="Acquisition",from_user_id=None,to_user_id=owner,recorded_by=owner,
                location="Training scene",reason="Initial acquisition",event_at=when)
            steps = [("Transfer",rohan,"Evidence intake")]
            if index%5: steps.append(("Analysis",maya,"Digital lab"))
            if index%3==0 or case>=7: steps.append(("Storage",neha,"Restricted vault"))
            if case>=7 and index%2==0: steps.append(("Release",ananya,"Release desk"))
            for offset,(action,receiver,location) in enumerate(steps,1):
                add(conn,s.custody,evidence_id=eid,event_type=action,from_user_id=owner,to_user_id=receiver,recorded_by=admin,
                    location=location,reason=f"Training {action.lower()}",event_at=when+timedelta(hours=offset*9))
                owner=receiver
            if index%4:
                observed=sha if index not in (10,19) else hashlib.sha256(f"mismatch-{index}".encode()).hexdigest()
                add(conn,s.integrity,evidence_id=eid,checked_by=isha,observed_hash=observed,result="Verified" if sha==observed else "Mismatch",
                    notes="Synthetic hash comparison",checked_at=when+timedelta(hours=18))
        print("Seeded EVIDENCECHAIN demonstration records.")


def export_dataset(path):
    path.mkdir(parents=True,exist_ok=True)
    with s.engine.connect() as conn:
        for table in s.m.sorted_tables:
            cols = [c for c in table.columns if c.name!="password_hash"]
            data=conn.execute(select(*cols)).all()
            with (path/f"{table.name}.csv").open("w",newline="",encoding="utf-8") as file:
                writer=csv.writer(file)
                writer.writerow([c.name for c in cols])
                writer.writerows(data)
            print(f"{table.name}: {len(data)}")


if __name__=="__main__":
    seed()
    if len(sys.argv)>1:
        export_dataset(Path(sys.argv[1]))
