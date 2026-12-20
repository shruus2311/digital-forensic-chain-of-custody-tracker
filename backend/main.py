import csv
import io
import os
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response, FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, func, and_, delete
from sqlalchemy.exc import IntegrityError
import schema as s
from security import check_password, hash_password, token, token_user
from seed import seed


@asynccontextmanager
async def lifespan(_):
    s.initialize()
    if os.getenv("SEED_DEMO", "1") == "1":
        seed()
    yield


app = FastAPI(title="EvidenceChain — Digital Forensic Tracker", version="1.0", lifespan=lifespan)
HASH = re.compile(r"^[0-9a-f]{64}$")
CATEGORIES = ["Disk Image","Mobile Device","USB Drive","Memory Dump","Network Capture","Log File","Email Archive","Cloud Export","Other"]


def db():
    with s.engine.begin() as conn:
        yield conn


def row(conn, stmt):
    result = conn.execute(stmt).mappings().first()
    return dict(result) if result else None


def rows(conn, stmt):
    return [dict(x) for x in conn.execute(stmt).mappings()]


def now():
    return datetime.now(timezone.utc)


def fail(detail, status=400):
    raise HTTPException(status_code=status, detail=detail)


def field(data, name, limit=1000):
    value = data.get(name)
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        fail(f"{name.replace('_',' ').capitalize()} is required (maximum {limit} characters)")
    return value.strip()


def choice(data, name, options):
    value = field(data, name)
    if value not in options:
        fail(f"Invalid {name.replace('_',' ')}")
    return value


def number(data, name, minimum=1):
    value = data.get(name)
    if isinstance(value, bool):
        fail(f"Invalid {name}")
    try:
        value = int(value)
    except (TypeError, ValueError):
        fail(f"Select {name.replace('_',' ')}")
    if value < minimum:
        fail(f"Invalid {name.replace('_',' ')}")
    return value


def sha256(data, name):
    value = field(data, name, 64).lower()
    if not HASH.fullmatch(value):
        fail("SHA-256 must contain exactly 64 hexadecimal characters")
    return value


def insert(conn, table, **values):
    return conn.execute(table.insert().values(**values)).inserted_primary_key[0]


def get(conn, table, key, value, lock=False):
    query = select(table).where(table.c[key] == value)
    result = row(conn, query.with_for_update() if lock else query)
    if not result:
        fail(f"{table.name.replace('_',' ').capitalize()} record not found", 404)
    return result


def active_user(conn, user_id):
    user = get(conn,s.users,"user_id",user_id)
    if not user["active"]:
        fail("Selected user is inactive")
    return user


def user_profile(conn, uid):
    profile = row(conn,select(s.users.c.user_id,s.users.c.full_name,s.users.c.email,
                              s.users.c.department,s.users.c.active).where(s.users.c.user_id==uid))
    if not profile or not profile["active"]:
        return None
    profile["roles"] = [x[0] for x in conn.execute(select(s.roles.c.name).join(s.user_roles).where(s.user_roles.c.user_id==uid))]
    profile["permissions"] = [x[0] for x in conn.execute(select(s.permissions.c.code).join(s.role_permissions)
        .join(s.user_roles,s.user_roles.c.role_id==s.role_permissions.c.role_id).where(s.user_roles.c.user_id==uid).distinct())]
    return profile


def current_user(authorization: str = Header(default=""),conn=Depends(db)):
    uid = token_user(authorization.removeprefix("Bearer ")) if authorization.startswith("Bearer ") else None
    profile = user_profile(conn,uid) if uid else None
    if not profile:
        fail("Sign in to continue",401)
    return profile


def require(user, permission):
    if permission not in user["permissions"]:
        fail("Your role does not have permission for this action",403)


def record(conn,user,action,entity,entity_id,detail):
    insert(conn,s.audit,performed_by=user["user_id"],action=action,entity=entity,
           entity_id=entity_id,detail=detail,performed_at=now())


def assignment_history(conn,user,aid,action,reason):
    insert(conn,s.history,assignment_id=aid,performed_by=user["user_id"],action=action,reason=reason,performed_at=now())


def code(prefix):
    return f"{prefix}-{now().year}-{uuid.uuid4().hex[:6].upper()}"


@app.exception_handler(IntegrityError)
async def integrity_error(_, exc):
    return JSONResponse(status_code=409,content={"detail":"The operation conflicts with an existing record or database constraint."})


@app.get("/api/health")
def health(conn=Depends(db)):
    conn.execute(select(1))
    return {"status":"ok","database":s.engine.dialect.name}


@app.post("/api/login")
def login(data:dict,conn=Depends(db)):
    email=field(data,"email",150).lower()
    password=field(data,"password",200)
    user=row(conn,select(s.users).where(s.users.c.email==email))
    if not user or not user["active"] or not check_password(password,user["password_hash"]):
        fail("Invalid email or password",401)
    profile=user_profile(conn,user["user_id"])
    record(conn,profile,"Signed in","User",user["user_id"],"Successful authentication")
    return {"token":token(user["user_id"]),"user":profile}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return user


def load_data(conn,user):
    require(user,"cases.read")
    users=rows(conn,select(s.users.c.user_id,s.users.c.full_name,s.users.c.email,s.users.c.department,s.users.c.active).order_by(s.users.c.full_name))
    names={x["user_id"]:x["full_name"] for x in users}
    roles=rows(conn,select(s.roles).order_by(s.roles.c.role_id))
    permissions=rows(conn,select(s.permissions).order_by(s.permissions.c.code))
    user_roles=rows(conn,select(s.user_roles))
    role_permissions=rows(conn,select(s.role_permissions))
    role_names={x["role_id"]:x["name"] for x in roles}
    for item in users:
        item["roles"]=[role_names[r["role_id"]] for r in user_roles if r["user_id"]==item["user_id"]]
    evidence_count=select(s.evidence.c.case_id,func.count().label("evidence_count")).group_by(s.evidence.c.case_id).subquery()
    case_rows=rows(conn,select(s.cases,func.coalesce(evidence_count.c.evidence_count,0).label("evidence_count"))
         .outerjoin(evidence_count,s.cases.c.case_id==evidence_count.c.case_id).order_by(s.cases.c.opened_at.desc()))
    case_map={x["case_id"]:x for x in case_rows}
    assignment_rows=rows(conn,select(s.assignments).order_by(s.assignments.c.assignment_date.desc()))
    for a in assignment_rows:
        a.update(primary_investigator=names[a["primary_investigator_id"]],assigner=names[a["assigned_by"]],
                 case_number=case_map[a["case_id"]]["case_number"],case_title=case_map[a["case_id"]]["title"])
    part_rows=rows(conn,select(s.participants))
    for p in part_rows:p["investigator"]=names[p["investigator_id"]]
    req_rows=rows(conn,select(s.requests).order_by(s.requests.c.created_at.desc()))
    aid_map={a["assignment_id"]:a for a in assignment_rows}
    for r in req_rows:
        r.update(requester=names[r["requested_by"]],reviewer=names.get(r["reviewed_by"],""),
            proposed_investigator=names[r["proposed_investigator_id"]],case_title=aid_map[r["assignment_id"]]["case_title"])
    hist_rows=rows(conn,select(s.history).order_by(s.history.c.performed_at.desc()))
    for h in hist_rows:h["performer"]=names[h["performed_by"]]
    last_custody=select(s.custody.c.evidence_id,func.max(s.custody.c.event_id).label("last_id")).group_by(s.custody.c.evidence_id).subquery()
    last_check=select(s.integrity.c.evidence_id,func.max(s.integrity.c.check_id).label("last_id")).group_by(s.integrity.c.evidence_id).subquery()
    items=rows(conn,select(s.evidence,s.custody.c.to_user_id.label("current_custodian_id"),
        s.custody.c.location.label("current_location"),s.custody.c.event_type.label("last_event_type"),
        s.custody.c.event_at.label("last_event_at"),func.coalesce(s.integrity.c.result,"Pending").label("integrity_status"))
        .join(last_custody,s.evidence.c.evidence_id==last_custody.c.evidence_id)
        .join(s.custody,s.custody.c.event_id==last_custody.c.last_id)
        .outerjoin(last_check,s.evidence.c.evidence_id==last_check.c.evidence_id)
        .outerjoin(s.integrity,s.integrity.c.check_id==last_check.c.last_id)
        .order_by(s.evidence.c.acquired_at.desc()))
    statuses={"Acquisition":"Collected","Analysis":"In Analysis","Storage":"Secured","Release":"Released","Transfer":"In Custody","Return":"In Custody"}
    for e in items:
        e.update(case_number=case_map[e["case_id"]]["case_number"],case_title=case_map[e["case_id"]]["title"],
                 current_custodian=names[e["current_custodian_id"]],acquirer=names[e["acquired_by"]],
                 status=statuses[e["last_event_type"]])
    e_map={e["evidence_id"]:e for e in items}
    events=rows(conn,select(s.custody).order_by(s.custody.c.event_at.desc(),s.custody.c.event_id.desc()))
    for t in events:
        t.update(from_name=names.get(t["from_user_id"],"—"),to_name=names[t["to_user_id"]],
            recorder=names[t["recorded_by"]],evidence_number=e_map[t["evidence_id"]]["evidence_number"],
            label=e_map[t["evidence_id"]]["label"])
    checks=rows(conn,select(s.integrity).order_by(s.integrity.c.checked_at.desc()))
    for c in checks:
        c.update(checker=names[c["checked_by"]],evidence_number=e_map[c["evidence_id"]]["evidence_number"],label=e_map[c["evidence_id"]]["label"])
    audits=rows(conn,select(s.audit).order_by(s.audit.c.performed_at.desc()).limit(300)) if "admin.audit" in user["permissions"] else []
    for a in audits:a["performer"]=names[a["performed_by"]]
    return {"users":users,"roles":roles,"permissions":permissions,"user_roles":user_roles,"role_permissions":role_permissions,
        "cases":case_rows,"assignments":assignment_rows,"participants":part_rows,"requests":req_rows,"history":hist_rows,
        "evidence":items,"custody":events,"integrity":checks,"audit":audits}


@app.get("/api/data")
def data(user=Depends(current_user),conn=Depends(db)):
    return load_data(conn,user)


@app.post("/api/cases")
def create_case(data:dict,user=Depends(current_user),conn=Depends(db)):
    require(user,"cases.write")
    title=field(data,"title",180)
    cid=insert(conn,s.cases,case_number=code("EC"),title=title,case_type=field(data,"case_type",60),
               priority=choice(data,"priority",["Critical","High","Medium","Low"]),status="Open",
               description=field(data,"description"),created_by=user["user_id"],opened_at=now())
    record(conn,user,"Case created","Case",cid,title)
    return {"id":cid}


@app.post("/api/cases/{cid}/status")
def case_status(cid:int,data:dict,user=Depends(current_user),conn=Depends(db)):
    require(user,"cases.write")
    get(conn,s.cases,"case_id",cid,True)
    status=choice(data,"status",["Open","Investigating","Closed"])
    active=row(conn,select(s.assignments).where(and_(s.assignments.c.case_id==cid,s.assignments.c.status=="Active")).with_for_update())
    if status=="Closed" and active:
        aid=active["assignment_id"]
        if row(conn,select(s.requests).where(and_(s.requests.c.assignment_id==aid,s.requests.c.status=="Pending"))):
            fail("Resolve the pending reassignment request before closing the case")
        conn.execute(s.assignments.update().where(s.assignments.c.assignment_id==aid).values(status="Completed"))
        assignment_history(conn,user,aid,"Assignment completed","Case closed")
    conn.execute(s.cases.update().where(s.cases.c.case_id==cid).values(status=status))
    record(conn,user,"Case status changed","Case",cid,status)
    return {"id":cid}


def new_assignment(conn,user,cid,lead,reason):
    aid=insert(conn,s.assignments,case_id=cid,primary_investigator_id=lead,assigned_by=user["user_id"],
        status="Active",assignment_date=now())
    assignment_history(conn,user,aid,"Assignment created",reason)
    return aid


@app.post("/api/assignments")
def assign(data:dict,user=Depends(current_user),conn=Depends(db)):
    require(user,"assignments.write")
    cid=number(data,"case_id")
    case=get(conn,s.cases,"case_id",cid,True)
    if case["status"]=="Closed":fail("Reopen the case before allocating an investigator")
    if row(conn,select(s.assignments).where(and_(s.assignments.c.case_id==cid,s.assignments.c.status=="Active"))):
        fail("This case already has an active assignment. Use reassignment.")
    lead=number(data,"primary_investigator_id")
    active_user(conn,lead)
    aid=new_assignment(conn,user,cid,lead,field(data,"reason"))
    record(conn,user,"Investigator allocated","Assignment",aid,f"Case #{cid}")
    return {"id":aid}


@app.post("/api/assignments/{aid}/participants")
def participant(aid:int,data:dict,user=Depends(current_user),conn=Depends(db)):
    require(user,"assignments.write")
    assignment=get(conn,s.assignments,"assignment_id",aid,True)
    if assignment["status"]!="Active":fail("Only active assignments can change participants")
    uid=number(data,"investigator_id")
    active_user(conn,uid)
    if uid==assignment["primary_investigator_id"]:fail("The primary investigator is already assigned")
    condition=and_(s.participants.c.assignment_id==aid,s.participants.c.investigator_id==uid)
    existing=row(conn,select(s.participants).where(condition))
    if data.get("remove"):
        if not existing or existing["removed_at"]:fail("Participant is not active")
        conn.execute(s.participants.update().where(condition).values(removed_at=now()))
        action="Participant removed"
    else:
        role=field(data,"participant_role",50)
        if existing and not existing["removed_at"]:fail("Participant already exists")
        if existing:conn.execute(s.participants.update().where(condition).values(participant_role=role,removed_at=None))
        else:conn.execute(s.participants.insert().values(assignment_id=aid,investigator_id=uid,participant_role=role))
        action="Participant added"
    assignment_history(conn,user,aid,action,f"User #{uid}")
    record(conn,user,action,"Assignment",aid,f"User #{uid}")
    return {"id":aid}


@app.post("/api/requests")
def request_reassignment(data:dict,user=Depends(current_user),conn=Depends(db)):
    require(user,"assignments.request")
    aid=number(data,"assignment_id")
    assignment=get(conn,s.assignments,"assignment_id",aid)
    case=get(conn,s.cases,"case_id",assignment["case_id"],True)
    assignment=get(conn,s.assignments,"assignment_id",aid,True)
    if assignment["status"]!="Active" or case["status"]=="Closed":fail("Assignment is no longer active")
    proposed=number(data,"proposed_investigator_id")
    active_user(conn,proposed)
    if proposed==assignment["primary_investigator_id"]:fail("Select a different investigator")
    if row(conn,select(s.requests).where(and_(s.requests.c.assignment_id==aid,s.requests.c.status=="Pending"))):
        fail("This assignment already has a pending request")
    reason=field(data,"reason")
    rid=insert(conn,s.requests,assignment_id=aid,requested_by=user["user_id"],proposed_investigator_id=proposed,
        status="Pending",reason=reason,created_at=now())
    assignment_history(conn,user,aid,"Reassignment requested",reason)
    record(conn,user,"Reassignment requested","Request",rid,reason)
    return {"id":rid}


@app.post("/api/requests/{rid}/review")
def review(rid:int,data:dict,user=Depends(current_user),conn=Depends(db)):
    require(user,"assignments.review")
    req=get(conn,s.requests,"request_id",rid)
    assignment=get(conn,s.assignments,"assignment_id",req["assignment_id"])
    case=get(conn,s.cases,"case_id",assignment["case_id"],True)
    assignment=get(conn,s.assignments,"assignment_id",req["assignment_id"],True)
    req=get(conn,s.requests,"request_id",rid,True)
    if req["status"]!="Pending":fail("Request has already been reviewed")
    status=choice(data,"status",["Approved","Rejected"])
    reason=field(data,"review_comments")
    if status=="Approved":
        if assignment["status"]!="Active" or case["status"]=="Closed":fail("The original assignment is no longer active")
        active_user(conn,req["proposed_investigator_id"])
        conn.execute(s.assignments.update().where(s.assignments.c.assignment_id==assignment["assignment_id"]).values(status="Reassigned"))
        aid=new_assignment(conn,user,assignment["case_id"],req["proposed_investigator_id"],f"Approved request #{rid}")
        old_parts=rows(conn,select(s.participants).where(and_(s.participants.c.assignment_id==assignment["assignment_id"],s.participants.c.removed_at.is_(None))))
        for p in old_parts:
            if p["investigator_id"]!=req["proposed_investigator_id"]:
                conn.execute(s.participants.insert().values(assignment_id=aid,investigator_id=p["investigator_id"],participant_role=p["participant_role"]))
    conn.execute(s.requests.update().where(s.requests.c.request_id==rid).values(status=status,reviewed_by=user["user_id"],
        review_comments=reason,reviewed_at=now()))
    assignment_history(conn,user,assignment["assignment_id"],f"Reassignment {status.lower()}",reason)
    record(conn,user,f"Reassignment {status.lower()}","Request",rid,reason)
    return {"id":rid}


@app.post("/api/evidence")
def register(data:dict,user=Depends(current_user),conn=Depends(db)):
    require(user,"evidence.write")
    cid=number(data,"case_id")
    case=get(conn,s.cases,"case_id",cid,True)
    if case["status"]=="Closed":fail("Evidence cannot be added to a closed case")
    label=field(data,"label",150)
    source=field(data,"source",150)
    timestamp=now()
    eid=insert(conn,s.evidence,evidence_number=code("EV"),case_id=cid,label=label,
        category=choice(data,"category",CATEGORIES),description=field(data,"description"),source=source,
        serial_number=str(data.get("serial_number",""))[:100],sha256=sha256(data,"sha256"),size_bytes=number(data,"size_bytes",0),
        acquired_by=user["user_id"],acquired_at=timestamp)
    insert(conn,s.custody,evidence_id=eid,event_type="Acquisition",from_user_id=None,to_user_id=user["user_id"],
        recorded_by=user["user_id"],location=source,reason="Initial acquisition",event_at=timestamp)
    record(conn,user,"Evidence registered","Evidence",eid,label)
    return {"id":eid}


@app.post("/api/evidence/{eid}/custody")
def transfer(eid:int,data:dict,user=Depends(current_user),conn=Depends(db)):
    require(user,"custody.write")
    get(conn,s.evidence,"evidence_id",eid,True)
    last=row(conn,select(s.custody).where(s.custody.c.evidence_id==eid).order_by(s.custody.c.event_id.desc()).limit(1))
    if not last or last["event_type"]=="Release":fail("Evidence is no longer in active custody")
    if last["to_user_id"]!=number(data,"from_user_id"):fail("Custodian changed. Refresh and try again.")
    receiver=number(data,"to_user_id")
    active_user(conn,receiver)
    if receiver==last["to_user_id"]:fail("Select a different recipient")
    action=choice(data,"event_type",["Transfer","Analysis","Storage","Return","Release"])
    tid=insert(conn,s.custody,evidence_id=eid,event_type=action,from_user_id=last["to_user_id"],to_user_id=receiver,
        recorded_by=user["user_id"],location=field(data,"location",150),reason=field(data,"reason"),event_at=now())
    record(conn,user,f"Custody {action.lower()}","Evidence",eid,f"Event #{tid}")
    return {"id":tid}


@app.post("/api/evidence/{eid}/integrity")
def verify(eid:int,data:dict,user=Depends(current_user),conn=Depends(db)):
    require(user,"integrity.write")
    item=get(conn,s.evidence,"evidence_id",eid,True)
    observed=sha256(data,"observed_hash")
    status="Verified" if item["sha256"]==observed else "Mismatch"
    check=insert(conn,s.integrity,evidence_id=eid,checked_by=user["user_id"],observed_hash=observed,
        result=status,notes=str(data.get("notes",""))[:1000],checked_at=now())
    record(conn,user,"Integrity checked","Evidence",eid,status)
    return {"id":check,"result":status}


@app.post("/api/users")
def create_user(data:dict,user=Depends(current_user),conn=Depends(db)):
    require(user,"admin.users")
    email=field(data,"email",150).lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):fail("Enter a valid email")
    password=field(data,"password",200)
    if len(password)<10:fail("Password must have at least 10 characters")
    role_ids=selected_roles(conn,data)
    uid=insert(conn,s.users,full_name=field(data,"full_name",120),email=email,department=field(data,"department",100),
        password_hash=hash_password(password),active=1,created_at=now())
    conn.execute(s.user_roles.insert(),[{"user_id":uid,"role_id":rid} for rid in role_ids])
    record(conn,user,"User created","User",uid,email)
    return {"id":uid}


@app.post("/api/users/{uid}/role")
def change_role(uid:int,data:dict,user=Depends(current_user),conn=Depends(db)):
    require(user,"admin.users")
    if uid==user["user_id"]:fail("You cannot change your own access role")
    get(conn,s.users,"user_id",uid,True)
    role_ids=selected_roles(conn,data)
    conn.execute(delete(s.user_roles).where(s.user_roles.c.user_id==uid))
    conn.execute(s.user_roles.insert(),[{"user_id":uid,"role_id":rid} for rid in role_ids])
    role_names=[get(conn,s.roles,"role_id",rid)["name"] for rid in role_ids]
    record(conn,user,"User roles changed","User",uid,", ".join(role_names))
    return {"id":uid}


def selected_roles(conn,data):
    supplied=data.get("role_ids")
    if supplied is None:
        supplied=[number(data,"role_id")]
    if not isinstance(supplied,list) or not supplied:
        fail("Select at least one role")
    ids=list(dict.fromkeys(number({"role_id":value},"role_id") for value in supplied))
    for rid in ids:
        get(conn,s.roles,"role_id",rid)
    return ids


@app.get("/api/export/{kind}")
def export(kind:str,user=Depends(current_user),conn=Depends(db)):
    if kind not in ("cases","assignments","evidence","custody","integrity","audit"):fail("Report not found",404)
    if kind=="audit":require(user,"admin.audit")
    records=load_data(conn,user)[kind]
    stream=io.StringIO()
    if records:
        writer=csv.DictWriter(stream,fieldnames=list(records[0]))
        writer.writeheader()
        for record_item in records:
            writer.writerow({k:"'"+v if isinstance(v,str) and v.startswith(("=","+","-","@")) else v for k,v in record_item.items()})
    return Response(stream.getvalue(),media_type="text/csv",headers={"Content-Disposition":f'attachment; filename="evidencechain-{kind}.csv"'})


STATIC=Path(__file__).resolve().parent.parent/"frontend"/"dist"
if (STATIC/"index.html").exists():
    app.mount("/assets",StaticFiles(directory=STATIC/"assets"),name="assets")
    @app.get("/",include_in_schema=False)
    def index():
        return FileResponse(STATIC/"index.html")
