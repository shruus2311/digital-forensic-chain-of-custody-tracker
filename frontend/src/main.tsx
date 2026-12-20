import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

type Row = Record<string, any>;
type Data = Record<string, Row[]>;
type Profile = {user_id:number; full_name:string; email:string; department:string; roles:string[]; permissions:string[]};
type Field = {name:string; label:string; type?:string; options?:{value:string|number; label:string}[]; initial?:string|number|string[]; optional?:boolean; multiple?:boolean};
type Form = {title:string; subtitle:string; route:string; fields:Field[]; fixed?:Row; confirm?:string};
type Detail = {type:'case'|'assignment'|'evidence'; id:number};
const categories=['Disk Image','Mobile Device','USB Drive','Memory Dump','Network Capture','Log File','Email Archive','Cloud Export','Other'];
const options=(values:string[])=>values.map(value=>({value,label:value}));
const format=(date:string)=>date ? new Date(date.endsWith('Z')||/[+-]\d\d:\d\d$/.test(date)?date:date+'Z').toLocaleString('en-US',{month:'short',day:'numeric',year:'numeric',hour:'2-digit',minute:'2-digit'}) : '—';
const short=(date:string)=>date?format(date).split(', ').slice(0,2).join(', '):'—';
const bytes=(size:number)=>size>=1e9?(size/1e9).toFixed(1)+' GB':size>=1e6?(size/1e6).toFixed(1)+' MB':size.toLocaleString()+' B';
const initials=(name:string)=>name.split(' ').map(x=>x[0]).join('').slice(0,2);
const badge=(value:string)=> <span className={'badge '+value.toLowerCase().replaceAll(' ','-')}>{value}</span>;
const nav=[['Dashboard','◫'],['Cases','▤'],['Assignments','⌘'],['Evidence','◈'],['Custody','⇄'],['Integrity','✓'],['Access','♙'],['Audit','≡']];
const descriptions:Record<string,string>={Dashboard:'Investigation overview and forensic activity',Cases:'Manage investigations and case records',Assignments:'Allocate investigators and manage reassignment requests',Evidence:'Register and track digital evidence',Custody:'Review the complete chain of custody',Integrity:'Compare evidence hashes and review verification history',Access:'Manage user accounts, roles and permissions',Audit:'Review recorded administrative and forensic activities'};

function App(){
  const [auth,setAuth]=useState<string>(()=>sessionStorage.getItem('evidencechain_token')||'');
  const [profile,setProfile]=useState<Profile|null>(null);
  const [data,setData]=useState<Data>({});
  const [page,setPage]=useState('Dashboard');
  const [query,setQuery]=useState('');
  const [filter,setFilter]=useState('All');
  const [form,setForm]=useState<Form|null>(null);
  const [detail,setDetail]=useState<Detail|null>(null);
  const [message,setMessage]=useState('');
  const [failure,setFailure]=useState('');
  const [loading,setLoading]=useState(true);
  const [loginEmail,setLoginEmail]=useState('admin@evidencechain.test');
  const [loginPassword,setLoginPassword]=useState('EvidenceChain123!');
  const [loginBusy,setLoginBusy]=useState(false);
  const has=(permission:string)=>profile?.permissions.includes(permission)??false;
  const get=(name:string)=>data[name]||[];
  const request=async(path:string,body?:Row)=>{
    const response=await fetch('/api'+path,{method:body?'POST':'GET',headers:{'Content-Type':'application/json',...(auth?{Authorization:'Bearer '+auth}:{})},...(body?{body:JSON.stringify(body)}:{})});
    const json=await response.json();
    if(!response.ok)throw new Error(typeof json.detail==='string'?json.detail:'Request failed');
    return json;
  };
  const refresh=async()=>{setData(await request('/data'));};
  const logout=()=>{sessionStorage.removeItem('evidencechain_token');setAuth('');setProfile(null);setData({});setDetail(null);setPage('Dashboard');};
  useEffect(()=>{
    if(!auth){setLoading(false);return;}
    setLoading(true);
    Promise.all([request('/me'),request('/data')]).then(([user,records])=>{setProfile(user);setData(records);setFailure('');})
      .catch(error=>{logout();setFailure(error.message);}).finally(()=>setLoading(false));
  },[auth]);
  useEffect(()=>{if(message){const id=setTimeout(()=>setMessage(''),4500);return()=>clearTimeout(id);}},[message]);
  const login=async(e:React.FormEvent)=>{e.preventDefault();setLoginBusy(true);setFailure('');
    try{const r=await request('/login',{email:loginEmail,password:loginPassword});sessionStorage.setItem('evidencechain_token',r.token);setAuth(r.token);}
    catch(error){setFailure((error as Error).message);}finally{setLoginBusy(false);}
  };
  const navigate=(name:string)=>{setPage(name);setQuery('');setFilter('All');setDetail(null);setFailure('');};
  const list=(name:string,statusKey='status')=>get(name).filter(r=>(filter==='All'||r[statusKey]===filter)&&(!query||Object.values(r).some(v=>String(v).toLowerCase().includes(query.toLowerCase()))));
  const people=(exclude?:number)=>get('users').filter(u=>u.active&&u.user_id!==exclude).map(u=>({value:u.user_id,label:u.full_name+' · '+u.roles.join(', ')}));
  const casesOptions=()=>get('cases').filter(c=>c.status!=='Closed').map(c=>({value:c.case_id,label:c.case_number+' · '+c.title}));
  const roleOptions=()=>get('roles').map(r=>({value:r.role_id,label:r.name}));
  const openForm=(f:Form)=>{setFailure('');setForm(f);};
  const caseForm=()=>openForm({title:'Create investigation case',subtitle:'Register a new investigation record.',route:'/cases',fields:[
    {name:'title',label:'Case title'},{name:'case_type',label:'Case type',options:options(['Financial Fraud','Data Breach','Malware','Insider Threat','Mobile Forensics','Network Intrusion','Data Recovery','Identity Theft','Other'])},
    {name:'priority',label:'Priority',options:options(['Critical','High','Medium','Low']),initial:'Medium'},{name:'description',label:'Investigation description',type:'textarea'}]});
  const evidenceForm=(cid?:number)=>openForm({title:'Register evidence',subtitle:'Record the acquired digital item and its SHA-256 fingerprint.',route:'/evidence',fields:[
    {name:'case_id',label:'Investigation case',options:casesOptions(),initial:cid},{name:'label',label:'Evidence label'},
    {name:'category',label:'Evidence category',options:options(categories)},{name:'source',label:'Acquisition location / source'},
    {name:'serial_number',label:'Device or item serial number',optional:true},{name:'size_bytes',label:'Size in bytes',type:'number',initial:0},
    {name:'sha256',label:'Original SHA-256',type:'hash'},{name:'description',label:'Evidence description',type:'textarea'}]});
  const assignForm=(cid?:number)=>openForm({title:'Assign investigator',subtitle:'Create an active case assignment.',route:'/assignments',fields:[
    {name:'case_id',label:'Investigation case',options:casesOptions(),initial:cid},{name:'primary_investigator_id',label:'Primary investigator',options:people()},
    {name:'reason',label:'Assignment reason',type:'textarea'}]});
  const participantForm=(a:Row)=>openForm({title:'Add participant',subtitle:'Add an investigator to the active assignment.',route:'/assignments/'+a.assignment_id+'/participants',fields:[
    {name:'investigator_id',label:'Investigator',options:people(a.primary_investigator_id)},
    {name:'participant_role',label:'Participant role',options:options(['Support','Forensic Analyst','Network Analyst','Evidence Officer','Observer'])}]});
  const requestForm=(a:Row)=>openForm({title:'Request reassignment',subtitle:'Submit a proposed investigator change for review.',route:'/requests',fixed:{assignment_id:a.assignment_id},fields:[
    {name:'proposed_investigator_id',label:'Proposed primary investigator',options:people(a.primary_investigator_id)},{name:'reason',label:'Reason for reassignment',type:'textarea'}]});
  const reviewForm=(r:Row)=>openForm({title:'Review reassignment',subtitle:r.case_title+' · Proposed: '+r.proposed_investigator,route:'/requests/'+r.request_id+'/review',fields:[
    {name:'status',label:'Decision',options:options(['Approved','Rejected'])},{name:'review_comments',label:'Review comments',type:'textarea'}]});
  const transferForm=(e:Row)=>openForm({title:'Record custody transfer',subtitle:e.evidence_number+' · Current custodian: '+e.current_custodian,route:'/evidence/'+e.evidence_id+'/custody',fixed:{from_user_id:e.current_custodian_id},fields:[
    {name:'event_type',label:'Custody event',options:options(['Transfer','Analysis','Storage','Return','Release'])},
    {name:'to_user_id',label:'Receiving custodian',options:people(e.current_custodian_id)},{name:'location',label:'New storage / examination location'},
    {name:'reason',label:'Transfer purpose',type:'textarea'}]});
  const verifyForm=(e:Row)=>openForm({title:'Verify evidence integrity',subtitle:'Compare an observed SHA-256 fingerprint against the acquisition record.',route:'/evidence/'+e.evidence_id+'/integrity',fields:[
    {name:'observed_hash',label:'Observed SHA-256',type:'hash'},{name:'notes',label:'Verification notes',type:'textarea',optional:true}]});
  const userForm=()=>openForm({title:'Create user',subtitle:'Register a staff member and assign an access role.',route:'/users',fields:[
    {name:'full_name',label:'Full name'},{name:'email',label:'Email',type:'email'},{name:'department',label:'Department'},
    {name:'password',label:'Initial password (10+ characters)',type:'password'},{name:'role_ids',label:'Access roles',options:roleOptions(),multiple:true}]});
  const submit=async(f:Form,values:Row)=>{
    try{const result=await request(f.route,{...f.fixed,...values});setForm(null);setFailure('');await refresh();setMessage(result.result?'Integrity result: '+result.result:'Record saved successfully.');}
    catch(error){setFailure((error as Error).message);}
  };
  const download=async(kind:string)=>{
    try{const response=await fetch('/api/export/'+kind,{headers:{Authorization:'Bearer '+auth}});
      if(!response.ok)throw Error('Report download failed');const url=URL.createObjectURL(await response.blob());const a=document.createElement('a');a.href=url;a.download='evidencechain-'+kind+'.csv';a.click();URL.revokeObjectURL(url);setMessage('CSV report downloaded.');}
    catch(error){setMessage((error as Error).message);}
  };
  const show=(type:Detail['type'],id:number)=>setDetail({type,id});
  const table=(heads:string[],records:Row[],cells:(r:Row)=>React.ReactNode[],onClick?:(r:Row)=>void)=>
    <div className="table-wrap"><table><thead><tr>{heads.map(h=><th key={h}>{h}</th>)}{onClick&&<th aria-label="Details"></th>}</tr></thead><tbody>
      {records.map((r,i)=><tr key={i} onClick={onClick?()=>onClick(r):undefined} className={onClick?'clickable':''}>{cells(r).map((c,j)=><td key={j}>{c}</td>)}{onClick&&<td><button className="row-arrow" aria-label="Open details" onClick={e=>{e.stopPropagation();onClick(r);}}>›</button></td>}</tr>)}
      {!records.length&&<tr><td colSpan={heads.length+(onClick?1:0)} className="empty">No records found.</td></tr>}</tbody></table></div>;
  const identity=(title:string,sub:string)=><div className="identity"><strong>{title}</strong><small>{sub}</small></div>;
  const caseTable=(items:Row[])=>table(['Case','Priority','Status','Evidence','Opened'],items,c=>[identity(c.title,c.case_number),badge(c.priority),badge(c.status),c.evidence_count,short(c.opened_at)],c=>show('case',c.case_id));
  const evidenceTable=(items:Row[])=>table(['Evidence','Case','Custodian','Status','Integrity'],items,e=>[identity(e.label,e.evidence_number),e.case_number,e.current_custodian,badge(e.status),badge(e.integrity_status)],e=>show('evidence',e.evidence_id));
  const eventTable=(items:Row[])=>table(['Evidence','Event','From','To','Location','Time'],items,e=>[identity(e.label,e.evidence_number),badge(e.event_type),e.from_name,e.to_name,e.location,format(e.event_at)],e=>show('evidence',e.evidence_id));
  const checksTable=(items:Row[])=>table(['Evidence','Result','Checked by','Date'],items,c=>[identity(c.label,c.evidence_number),badge(c.result),c.checker,format(c.checked_at)],c=>show('evidence',c.evidence_id));
  const assignmentTable=(items:Row[])=>table(['Case','Primary investigator','Assigned by','Status','Assigned'],items,a=>[identity(a.case_title,a.case_number),a.primary_investigator,a.assigner,badge(a.status),short(a.assignment_date)],a=>show('assignment',a.assignment_id));
  const requestsTable=(items:Row[])=>table(['Case','Proposed investigator','Requester','Status','Review'],items,r=>[r.case_title,r.proposed_investigator,r.requester,badge(r.status),r.status==='Pending'&&has('assignments.review')?<button className="btn small" onClick={()=>reviewForm(r)}>Review</button>:r.reviewer||'Awaiting review']);
  const toolbar=(statuses:string[],kind?:string)=><div className="toolbar"><div className="search"><span>⌕</span><input aria-label="Search records" placeholder="Search records…" value={query} onChange={e=>setQuery(e.target.value)}/></div>
    {statuses.length>0&&<select aria-label="Filter records" value={filter} onChange={e=>setFilter(e.target.value)}><option>All</option>{statuses.map(x=><option key={x}>{x}</option>)}</select>}
    {kind&&<button className="btn" onClick={()=>download(kind)}>↓ Export CSV</button>}</div>;
  const panel=(title:string,children:React.ReactNode,action?:React.ReactNode)=><section className="panel"><div className="panel-head"><h2>{title}</h2>{action}</div>{children}</section>;
  const kpi=(label:string,value:number,sub:string,icon:string,alert=false)=><div className={'kpi '+(alert?'alert':'')}><span className="kpi-icon">{icon}</span><div className="kpi-value">{value}</div><strong>{label}</strong><small>{sub}</small></div>;
  const dashboard=()=>{
    const ev=get('evidence'),active=get('cases').filter(c=>c.status!=='Closed').length,verified=ev.filter(e=>e.integrity_status==='Verified').length;
    const mismatch=ev.filter(e=>e.integrity_status==='Mismatch').length,pending=ev.length-verified-mismatch;
    const statuses=['Collected','In Analysis','Secured','In Custody','Released'].map(label=>({label,count:ev.filter(e=>e.status===label).length}));
    return <><div className="hero"><div><span className="hero-mark">● &nbsp; DIGITAL EVIDENCE CENTER</span><h2>Investigation workspace</h2><p>Monitor cases, evidence integrity and chain of custody from one place.</p></div><button className="btn primary" onClick={()=>navigate('Evidence')}>View evidence registry →</button></div>
      <div className="kpis">{kpi('Active cases',active,'Open and investigating','▤')}{kpi('Evidence items',ev.length,'Registered digital evidence','◈')}{kpi('Custody events',get('custody').length,'Recorded handovers','⇄')}{kpi('Integrity verified',verified,mismatch+' mismatch alerts','✓',mismatch>0)}</div>
      <div className="dash-grid">{panel('Evidence distribution',<div className="chart">{statuses.map((s,i)=><div className="bar-row" key={s.label}><span>{s.label}</span><div className="track"><i style={{width:(ev.length?s.count/ev.length*100:0)+'%',background:['#447975','#789b89','#c49b53','#7796b7','#9b9fa4'][i]}}/></div><b>{s.count}</b></div>)}</div>,<span className="subtle">{ev.length} total</span>)}
      {panel('Integrity status',<div className="integrity-chart"><div className="donut" style={{background:'conic-gradient(#4c8b78 0 '+(ev.length?verified/ev.length*100:0)+'%, #c26854 '+(ev.length?verified/ev.length*100:0)+'% '+(ev.length?(verified+mismatch)/ev.length*100:0)+'%, #dce2e8 0)'}}><div><strong>{ev.length?Math.round(verified/ev.length*100):0}%</strong><small>Verified</small></div></div><div className="legend"><p><i className="green"/>Verified <b>{verified}</b></p><p><i className="red"/>Mismatch <b>{mismatch}</b></p><p><i className="gray"/>Pending <b>{pending}</b></p></div></div>,<button className="text-btn" onClick={()=>navigate('Integrity')}>Details →</button>)}</div>
      {panel('Recent cases',caseTable(get('cases').slice(0,5)),<button className="text-btn" onClick={()=>navigate('Cases')}>View all →</button>)}
      {panel('Latest custody activity',eventTable(get('custody').slice(0,5)),<button className="text-btn" onClick={()=>navigate('Custody')}>View ledger →</button>)}</>;
  };
  const main=()=>{
    switch(page){
      case 'Dashboard': return dashboard();
      case 'Cases': return <>{toolbar(['Open','Investigating','Closed'],'cases')}{panel('Investigation cases',caseTable(list('cases')),<span className="subtle">{list('cases').length} records</span>)}</>;
      case 'Assignments':return <>{toolbar(['Active','Completed','Reassigned'],'assignments')}{panel('Case assignments',assignmentTable(list('assignments')))}{panel('Reassignment requests',requestsTable(get('requests')))}</>;
      case 'Evidence':return <>{toolbar(['Collected','In Analysis','Secured','In Custody','Released'],'evidence')}{panel('Evidence registry',evidenceTable(list('evidence')),<span className="subtle">{list('evidence').length} items</span>)}</>;
      case 'Custody':return <>{toolbar(['Acquisition','Transfer','Analysis','Storage','Return','Release'],'custody')}{panel('Chain of custody ledger',eventTable(list('custody','event_type')))}</>;
      case 'Integrity':return <>{toolbar(['Verified','Mismatch','Pending'],'integrity')}{panel('Evidence integrity overview',evidenceTable(list('evidence','integrity_status')))}
        {panel('Verification history',checksTable(get('integrity').filter(c=>filter==='All'||c.result===filter).filter(c=>!query||String(Object.values(c)).toLowerCase().includes(query.toLowerCase()))))}</>;
      case 'Access':return <>{toolbar([])}{panel('Users',table(['Staff member','Department','Roles','Account','Action'],list('users'),u=>[identity(u.full_name,u.email),u.department,u.roles.join(', '),badge(u.active?'Active':'Inactive'),u.user_id!==profile?.user_id&&has('admin.users')?<button className="btn small" onClick={()=>openForm({title:'Change access roles',subtitle:u.full_name,route:'/users/'+u.user_id+'/role',fields:[{name:'role_ids',label:'Access roles',options:roleOptions(),multiple:true,initial:get('user_roles').filter(r=>r.user_id===u.user_id).map(r=>String(r.role_id))}]})}>Edit roles</button>:'—']))}
        {panel('Role permission matrix',table(['Permission',...get('roles').map(r=>r.name)],get('permissions'),p=>[identity(p.code,p.description),...get('roles').map(r=>get('role_permissions').some(x=>x.role_id===r.role_id&&x.permission_id===p.permission_id)?<span className="grant">✓</span>:<span className="subtle">—</span>) ]))}</>;
      case 'Audit':return <>{toolbar([],'audit')}{panel('Activity log',table(['Action','Entity','Performed by','Details','Time'],list('audit'),a=>[a.action,a.entity+' #'+a.entity_id,a.performer,a.detail,format(a.performed_at)]))}</>;
    }
  };
  const detailContent=()=>{
    if(!detail)return null;
    if(detail.type==='case'){
      const c=get('cases').find(x=>x.case_id===detail.id);if(!c)return null;
      const active=get('assignments').some(a=>a.case_id===c.case_id&&a.status==='Active');
      return <><div className="detail-top"><small>{c.case_number}</small><h2>{c.title}</h2><div className="badges">{badge(c.priority)}{badge(c.status)}</div><p>{c.description}</p><dl><dt>Case type</dt><dd>{c.case_type}</dd><dt>Opened</dt><dd>{format(c.opened_at)}</dd><dt>Evidence items</dt><dd>{c.evidence_count}</dd></dl></div>
        <div className="actions">{has('cases.write')&&<button className="btn" onClick={()=>openForm({title:'Update case status',subtitle:c.title,route:'/cases/'+c.case_id+'/status',fields:[{name:'status',label:'Status',options:options(['Open','Investigating','Closed']),initial:c.status}]})}>Update status</button>}
        {has('assignments.write')&&!active&&c.status!=='Closed'&&<button className="btn primary" onClick={()=>assignForm(c.case_id)}>Assign investigator</button>}
        {has('evidence.write')&&c.status!=='Closed'&&<button className="btn primary" onClick={()=>evidenceForm(c.case_id)}>Register evidence</button>}</div>
        <h3>Assignment history</h3>{assignmentTable(get('assignments').filter(a=>a.case_id===c.case_id))}
        <h3>Case evidence</h3>{evidenceTable(get('evidence').filter(e=>e.case_id===c.case_id))}</>;
    }
    if(detail.type==='assignment'){
      const a=get('assignments').find(x=>x.assignment_id===detail.id);if(!a)return null;
      const parts=get('participants').filter(p=>p.assignment_id===a.assignment_id);
      return <><div className="detail-top"><small>{a.case_number} · Assignment #{a.assignment_id}</small><h2>{a.case_title}</h2>{badge(a.status)}
        <dl><dt>Primary investigator</dt><dd>{a.primary_investigator}</dd><dt>Assigned by</dt><dd>{a.assigner}</dd><dt>Assignment date</dt><dd>{format(a.assignment_date)}</dd></dl></div>
        <div className="actions">{a.status==='Active'&&has('assignments.write')&&<button className="btn primary" onClick={()=>participantForm(a)}>Add participant</button>}
        {a.status==='Active'&&has('assignments.request')&&<button className="btn" onClick={()=>requestForm(a)}>Request reassignment</button>}</div>
        <h3>Participants</h3>{table(['Investigator','Role','Status','Action'],parts,p=>[p.investigator,p.participant_role,badge(p.removed_at?'Removed':'Active'),!p.removed_at&&a.status==='Active'&&has('assignments.write')?<button className="btn small" onClick={()=>openForm({title:'Remove participant',subtitle:p.investigator,route:'/assignments/'+a.assignment_id+'/participants',fixed:{investigator_id:p.investigator_id,remove:true},fields:[],confirm:'Remove participant'})}>Remove</button>:'—'])}
        <h3>Reassignment requests</h3>{requestsTable(get('requests').filter(r=>r.assignment_id===a.assignment_id))}
        <h3>Assignment activity</h3>{table(['Action','Performed by','Reason','Time'],get('history').filter(h=>h.assignment_id===a.assignment_id),h=>[h.action,h.performer,h.reason,format(h.performed_at)])}</>;
    }
    const e=get('evidence').find(x=>x.evidence_id===detail.id);if(!e)return null;
    return <><div className="detail-top"><small>{e.evidence_number} · {e.case_number}</small><h2>{e.label}</h2><div className="badges">{badge(e.status)}{badge(e.integrity_status)}</div><p>{e.description}</p>
      <dl><dt>Category</dt><dd>{e.category}</dd><dt>Size</dt><dd>{bytes(e.size_bytes)}</dd><dt>Acquired by</dt><dd>{e.acquirer}</dd><dt>Acquisition</dt><dd>{format(e.acquired_at)}</dd><dt>Custodian</dt><dd>{e.current_custodian}</dd><dt>Location</dt><dd>{e.current_location}</dd></dl>
      <div className="hash-box"><small>Recorded SHA-256</small><code>{e.sha256}</code><button className="text-btn" onClick={()=>{navigator.clipboard.writeText(e.sha256).then(()=>setMessage('SHA-256 copied.')).catch(()=>setMessage('Copy the displayed hash manually.'));}}>Copy hash</button></div></div>
      <div className="actions">{has('custody.write')&&e.status!=='Released'&&<button className="btn primary" onClick={()=>transferForm(e)}>Record transfer</button>}{has('integrity.write')&&<button className="btn" onClick={()=>verifyForm(e)}>Verify integrity</button>}</div>
      <h3>Chain of custody</h3><div className="timeline">{get('custody').filter(c=>c.evidence_id===e.evidence_id).map(c=><div className="timeline-item" key={c.event_id}><span className="timeline-dot"/><div><strong>{c.event_type} · {c.location}</strong><p>{c.from_name} → {c.to_name}</p><small>{c.reason} · Recorded by {c.recorder}</small></div><time>{format(c.event_at)}</time></div>)}</div>
      <h3>Integrity history</h3>{table(['Result','Checked by','Observed hash','Time'],get('integrity').filter(c=>c.evidence_id===e.evidence_id),c=>[badge(c.result),c.checker,<code className="hash-mini" title={c.observed_hash}>{c.observed_hash}</code>,format(c.checked_at)])}</>;
  };
  if(loading&&!profile)return <div className="loading"><span className="brand-symbol">E</span><p>Opening EVIDENCECHAIN…</p></div>;
  if(!profile)return <div className="login"><div className="login-art"><div className="brand"><span className="brand-symbol">E</span><span>EVIDENCECHAIN<small>DIGITAL FORENSICS</small></span></div><div className="login-copy"><span className="eyebrow">DIGITAL FORENSICS</span><h1>Every piece of evidence.<br/>Every recorded action.</h1><p>Investigation management, accountability and digital evidence integrity in a single workspace.</p><div className="login-grid"><span>CASE MANAGEMENT</span><span>CHAIN OF CUSTODY</span><span>INTEGRITY CHECKS</span><span>ROLE-BASED ACCESS</span></div></div><span className="login-footer">Academic demonstration system · Synthetic data</span></div>
    <div className="login-form"><form onSubmit={login}><span className="eyebrow">SECURE WORKSPACE</span><h2>Welcome back</h2><p>Sign in to your forensic control center.</p>{failure&&<div className="error">{failure}</div>}<label>Email<input type="email" required value={loginEmail} onChange={e=>setLoginEmail(e.target.value)}/></label><label>Password<input type="password" required value={loginPassword} onChange={e=>setLoginPassword(e.target.value)}/></label><button className="btn primary wide" disabled={loginBusy}>{loginBusy?'Signing in…':'Sign in →'}</button><div className="demo"><strong>Demo access</strong><p>Administrator credentials are prefilled. Other sample users use the same password.</p></div></form></div></div>;
  return <div className="shell"><aside className="sidebar"><div className="brand"><span className="brand-symbol">E</span><span>EVIDENCECHAIN<small>DIGITAL FORENSICS</small></span></div><div className="nav-label">WORKSPACE</div><nav>{nav.filter(([name])=>name!=='Access'||has('admin.users')).filter(([name])=>name!=='Audit'||has('admin.audit')).map(([name,icon])=><button key={name} className={page===name?'active':''} onClick={()=>navigate(name)}><span>{icon}</span>{name}</button>)}</nav><div className="sidebar-bottom"><div className="system"><i/> Database connected</div><div className="account"><div className="avatar">{initials(profile.full_name)}</div><div><strong>{profile.full_name}</strong><small>{profile.roles.join(', ')}</small></div></div><button className="signout" onClick={logout}>↪ Sign out</button></div></aside>
    <main className="content"><header className="topbar"><div className="crumb">EVIDENCECHAIN <span>/</span> {page}</div><div className="top-right"><span className="environment">DEMO ENVIRONMENT</span><button className="refresh" aria-label="Refresh" onClick={()=>refresh().then(()=>setMessage('Workspace refreshed.')).catch(e=>setMessage(e.message))}>↻</button></div></header><div className="workspace"><div className="page-title"><div><h1>{page==='Access'?'Access control':page==='Custody'?'Chain of custody':page}</h1><p>{descriptions[page]}</p></div>
      {page==='Cases'&&has('cases.write')&&<button className="btn primary" onClick={caseForm}>＋ New case</button>}
      {page==='Assignments'&&has('assignments.write')&&<button className="btn primary" onClick={()=>assignForm()}>＋ New assignment</button>}
      {page==='Evidence'&&has('evidence.write')&&<button className="btn primary" onClick={()=>evidenceForm()}>＋ Register evidence</button>}
      {page==='Access'&&has('admin.users')&&<button className="btn primary" onClick={userForm}>＋ Add user</button>}</div>{main()}</div></main>
    {detail&&<div className="overlay" onClick={()=>setDetail(null)}><aside className="drawer" onClick={e=>e.stopPropagation()}><div className="drawer-head"><span>Record details</span><button className="close" onClick={()=>setDetail(null)} aria-label="Close details">×</button></div>{detailContent()}</aside></div>}
    {form&&<FormModal form={form} failure={failure} onClose={()=>{setForm(null);setFailure('');}} onSubmit={submit}/>}
    {message&&<div className="toast" role="status">{message}<button onClick={()=>setMessage('')}>×</button></div>}</div>;
}

function FormModal({form,failure,onClose,onSubmit}:{form:Form;failure:string;onClose:()=>void;onSubmit:(form:Form,values:Row)=>Promise<void>}){
  const initial=useMemo(()=>Object.fromEntries(form.fields.map(f=>[f.name,f.initial??(f.multiple?[]:'')])),[form]);
  const [values,setValues]=useState<Row>(initial);
  const [busy,setBusy]=useState(false);
  const [localError,setLocalError]=useState('');
  const set=(name:string,value:any)=>setValues(v=>({...v,[name]:value}));
  const hashFile=async(name:string,file:File)=>{
    try{setLocalError('');const digest=await crypto.subtle.digest('SHA-256',await file.arrayBuffer());set(name,Array.from(new Uint8Array(digest)).map(x=>x.toString(16).padStart(2,'0')).join(''));if(form.fields.some(f=>f.name==='size_bytes'))set('size_bytes',file.size);}
    catch{setLocalError('Could not hash the selected file. Enter the SHA-256 manually.');}
  };
  return <div className="overlay modal-overlay" onClick={onClose}><form className="modal" onClick={e=>e.stopPropagation()} onSubmit={async e=>{e.preventDefault();setBusy(true);await onSubmit(form,values);setBusy(false);}}>
    <div className="modal-head"><div><h2>{form.title}</h2><p>{form.subtitle}</p></div><button type="button" className="close" onClick={onClose} aria-label="Close form">×</button></div>
    <div className="modal-body">{(failure||localError)&&<div className="error">{failure||localError}</div>}{form.fields.map(f=>f.multiple?<fieldset className="role-picker" key={f.name}><legend>{f.label}</legend>{f.options?.map(o=><label key={o.value}><input type="checkbox" checked={values[f.name].includes(String(o.value))} onChange={e=>set(f.name,e.target.checked?[...values[f.name],String(o.value)]:values[f.name].filter((v:string)=>v!==String(o.value)))}/>{o.label}</label>)}</fieldset>:<label key={f.name}>{f.label}{f.optional&&<small> (optional)</small>}
      {f.options?<select required={!f.optional} value={values[f.name]} onChange={e=>set(f.name,e.target.value)}><option value="">Select…</option>{f.options.map(o=><option key={o.value} value={o.value}>{o.label}</option>)}</select>:
       f.type==='textarea'?<textarea rows={3} required={!f.optional} value={values[f.name]} onChange={e=>set(f.name,e.target.value)}/>:
       <><input required={!f.optional} type={f.type==='hash'?'text':f.type||'text'} min={f.type==='number'?0:undefined} value={values[f.name]} pattern={f.type==='hash'?'[0-9a-fA-F]{64}':undefined} onChange={e=>set(f.name,e.target.value)} placeholder={f.type==='hash'?'64 hexadecimal characters':''}/>{f.type==='hash'&&<div className="hash-file"><span>Or compute SHA-256 from a local file</span><input type="file" aria-label="Calculate SHA-256" onChange={e=>{if(e.target.files?.[0])void hashFile(f.name,e.target.files[0]);}}/></div>}</>}
    </label>)}</div><div className="modal-foot"><button className="btn" type="button" onClick={onClose}>Cancel</button><button className="btn primary" disabled={busy}>{busy?'Saving…':form.confirm||'Save record'}</button></div></form></div>;
}

createRoot(document.getElementById('root')!).render(<App/>);
