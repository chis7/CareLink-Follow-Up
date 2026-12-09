import React,{FormEvent,useEffect,useState} from 'react';
import{createRoot}from'react-dom/client';
import{fetchFollowUp,login,Page,recordContact,Status,User}from'./api';
import './style.css';
import './pagination.css';

const demoAccounts=[
 {label:'Clinician - Mwansa Urban Clinic',token:'clinician-fac0101'},
 {label:'Clinician - Kalemba Rural Health Centre',token:'clinician-fac0207'},
 {label:'District officer - read across facilities',token:'district-demo'}
];
const facilities=[['FAC-0101','Mwansa Urban Clinic'],['FAC-0207','Kalemba Rural Health Centre'],['FAC-0312','Chembe District Hospital']];
const SESSION_TOKEN_KEY='carelink.demoSessionToken';
const localDateTime=()=>{const d=new Date();d.setMinutes(d.getMinutes()-d.getTimezoneOffset());return d.toISOString().slice(0,16)};

function SignIn({onSignedIn}:{onSignedIn:(token:string,user:User)=>void}){
 const [token,setToken]=useState(demoAccounts[0].token),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 async function submit(e:FormEvent){e.preventDefault();setBusy(true);setError('');try{const user=await login(token);onSignedIn(token,user)}catch(err){setError(err instanceof Error?err.message:'Sign-in failed.')}finally{setBusy(false)}}
 return <main className="signin-shell"><section className="signin-card" aria-labelledby="signin-title">
  <div className="brand-mark" aria-hidden="true">CL</div><p className="eyebrow">CARELINK FOLLOW-UP</p><h1 id="signin-title">Sign in</h1>
  <p className="muted">Use a demo identity to access the follow-up workspace.</p>
  <form onSubmit={submit}>
   <label htmlFor="demo-account">Demo account</label>
   <select id="demo-account" value={token} onChange={e=>setToken(e.target.value)}>{demoAccounts.map(a=><option key={a.token} value={a.token}>{a.label}</option>)}</select>
   {error&&<p className="form-error" role="alert">{error}</p>}
   <button className="primary" type="submit" disabled={busy}>{busy?'Signing in…':'Continue'}</button>
  </form>
  <p className="demo-note">Demonstration sign-in uses static role tokens. Production should use the Ministry identity provider with individual accounts and MFA.</p>
 </section></main>
}

function App(){
 const [session,setSession]=useState<{token:string;user:User}|null>(null);
 const [restoringSession,setRestoringSession]=useState(true);
 const [facility,setFacility]=useState('FAC-0101');
 const [status,setStatus]=useState('');
 const [page,setPage]=useState(1);
 const [data,setData]=useState<Page|null>(null);
 const [error,setError]=useState('');
 const [loading,setLoading]=useState(false);
 const [attempt,setAttempt]=useState(0);
 const [contactPatient,setContactPatient]=useState<string|null>(null);
 const [contactedAt,setContactedAt]=useState(localDateTime);
 const [contactNote,setContactNote]=useState('');
 const [contactError,setContactError]=useState('');
 const [contactBusy,setContactBusy]=useState(false);
 const [contactMessage,setContactMessage]=useState('');

 // Keep the demo token for this browser tab so a page refresh does not sign the
 // user out. Revalidate it with the API before restoring the authenticated UI.
 useEffect(()=>{
  const token=sessionStorage.getItem(SESSION_TOKEN_KEY);
  if(!token){setRestoringSession(false);return}
  let active=true;
  login(token)
   .then(user=>{
    if(!active)return;
    setSession({token,user});
    setFacility(user.facility_id??'FAC-0101');
   })
   .catch(()=>sessionStorage.removeItem(SESSION_TOKEN_KEY))
   .finally(()=>{if(active)setRestoringSession(false)});
  return()=>{active=false};
 },[]);

 useEffect(()=>{
  if(!session){setData(null);return}
  const controller=new AbortController();
  setLoading(true);
  setError('');
  fetchFollowUp(session.token,facility,status,page,controller.signal)
   .then(setData)
   .catch(err=>{if(err.name!=='AbortError'){setError(err.message);setData(null)}})
   .finally(()=>{if(!controller.signal.aborted)setLoading(false)});
  return()=>controller.abort();
 },[session,facility,status,page,attempt]);

 if(restoringSession)return <main className="signin-shell"><p role="status">Restoring your session…</p></main>;
 if(!session)return <SignIn onSignedIn={(token,user)=>{
  sessionStorage.setItem(SESSION_TOKEN_KEY,token);
  setSession({token,user});
  setFacility(user.facility_id??'FAC-0101');
  setPage(1);
 }}/>

 const{user}=session;
 const clinician=user.role==='CLINICIAN';
 const pageCount=data?Math.max(1,Math.ceil(data.total/data.page_size)):1;
 function signOut(){sessionStorage.removeItem(SESSION_TOKEN_KEY);setSession(null);setData(null);setStatus('');setPage(1);setError('')}
 const sessionToken=session.token;

 async function submitContact(e:FormEvent){
  e.preventDefault();
  if(!contactPatient)return;
  setContactBusy(true);setContactError('');
  try{
   await recordContact(sessionToken,contactPatient,contactedAt,contactNote);
   setContactMessage('Contact attempt saved.');setContactPatient(null);setContactNote('');setAttempt(n=>n+1);
  }catch(err){setContactError(err instanceof Error?err.message:'The contact attempt could not be saved.')}
  finally{setContactBusy(false)}
 }

 return <main className="workspace">
  <header className="topbar">
   <div><p className="eyebrow">CARELINK FOLLOW-UP</p><h1>Follow-up list</h1></div>
   <div className="account">
    <div className="avatar" aria-hidden="true">{user.username.slice(0,1).toUpperCase()}</div>
    <div className="account-copy"><strong>{user.username}</strong><span>{user.role.replace('_',' ')}{user.facility_name?` · ${user.facility_name}`:' · District-wide read access'}</span></div>
    <button className="quiet" onClick={signOut}>Sign out</button>
   </div>
  </header>
  <section className="access-banner" aria-label="Your access">
   <strong>Signed in as {user.username}</strong>
   <span className="role-pill">{user.role==='DISTRICT_OFFICER'?'Read only':'Clinician'}</span>
   <span>{clinician?`Access limited to ${user.facility_name} (${user.facility_id}).`:'Read access across facilities. Contact recording is not permitted.'}</span>
  </section>
  <p className="intro">Patients with an upcoming or missed appointment. Status is based on the latest recorded visit.</p>
  <div className="filters">
   <label>Facility<select value={facility} disabled={clinician} onChange={e=>{setFacility(e.target.value);setPage(1)}}>{facilities.map(([id,name])=><option key={id} value={id}>{name} ({id})</option>)}</select></label>
   <label>Status<select value={status} onChange={e=>{setStatus(e.target.value);setPage(1)}}><option value="">All statuses</option><option value="due_soon">Due soon</option><option value="missed">Missed</option><option value="overdue">Overdue</option></select></label>
  </div>
  {contactMessage&&<p className="save-message" role="status">{contactMessage}</p>}
  {loading&&<p role="status">Loading follow-up patients…</p>}
  {error&&<div className="error-box" role="alert"><p>{error}</p><button onClick={()=>error.includes('Sign in again')?signOut():setAttempt(attempt+1)}>{error.includes('Sign in again')?'Return to sign in':'Retry'}</button></div>}
  {!loading&&!error&&data&&data.total===0&&<p className="empty">No patients match these filters.</p>}
  {!loading&&!error&&data&&data.total>0&&<>
   <p className="count">{data.total} patients match · showing {data.items.length} on this page</p>
   {data.items.length>0?<div className="table-wrap"><table>
    <thead><tr><th>Patient</th><th>Facility</th><th>Appointment</th><th>Days overdue</th><th>Status</th><th>Last contact</th><th>Action</th></tr></thead>
    <tbody>{data.items.map(p=><React.Fragment key={p.id}>
     <tr>
      <td>{p.first_name} {p.last_name}<br/><small>{p.patient_number}</small></td>
      <td>{p.facility_name}</td><td>{p.appointment_date}</td><td>{p.days_overdue}</td>
      <td><span className={`status status-${p.follow_up_status}`}>{({due_soon:'Due soon',missed:'Missed',overdue:'Overdue'} satisfies Record<Status,string>)[p.follow_up_status]}</span></td>
      <td>{p.last_contact_attempt??'None recorded'}</td>
      <td>{clinician?<button className="contact-button" onClick={()=>{setContactPatient(contactPatient===p.id?null:p.id);setContactedAt(localDateTime());setContactNote('');setContactError('')}}>{contactPatient===p.id?'Cancel':'Record contact'}</button>:<span className="read-only">Read only</span>}</td>
     </tr>
     {contactPatient===p.id&&clinician&&<tr className="form-row"><td colSpan={7}><form className="contact-form" onSubmit={submitContact}>
      <h2>Record contact attempt for {p.first_name} {p.last_name}</h2>
      <div className="contact-fields">
       <label htmlFor="contacted-at">Contacted at<input id="contacted-at" type="datetime-local" required value={contactedAt} onChange={e=>setContactedAt(e.target.value)}/></label>
       <label htmlFor="contact-note">Note <span className="optional">(optional)</span><textarea id="contact-note" rows={2} maxLength={1000} value={contactNote} onChange={e=>setContactNote(e.target.value)} aria-describedby="note-help"/><span id="note-help" className="hint">Up to 1,000 characters. Avoid unnecessary sensitive details.</span></label>
      </div>
      {contactError&&<p className="form-error" role="alert">{contactError}</p>}
      <div className="form-actions"><button className="primary save-button" type="submit" disabled={contactBusy}>{contactBusy?'Saving…':'Save contact attempt'}</button><button type="button" className="quiet" onClick={()=>setContactPatient(null)}>Cancel</button></div>
     </form></td></tr>}
    </React.Fragment>)}</tbody>
   </table></div>:<p className="empty">No patients on this page. Return to the previous page.</p>}
   <nav className="pagination" aria-label="Follow-up list pages">
    <button type="button" className="quiet" disabled={loading||page<=1} onClick={()=>setPage(current=>Math.max(1,current-1))}>Previous</button>
    <span aria-live="polite">Page {data.page} of {pageCount}</span>
    <button type="button" className="quiet" disabled={loading||page>=pageCount} onClick={()=>setPage(current=>Math.min(pageCount,current+1))}>Next</button>
   </nav>
  </>}
 </main>
}
createRoot(document.getElementById('root')!).render(<App/>);
