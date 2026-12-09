export type Status = 'due_soon'|'missed'|'overdue';
export type Role = 'CLINICIAN'|'DISTRICT_OFFICER';
export interface User { username:string; role:Role; facility_id:string|null; facility_name:string|null }
export interface Patient { id:string; patient_number:string; first_name:string; last_name:string; facility_id:string; facility_name:string; appointment_date:string; days_overdue:number; follow_up_status:Status; phone_number:string|null; last_contact_attempt:string|null }
export interface Page { page:number; page_size:number; total:number; items:Patient[] }
// Stable-link sites set this at build time to the national API. Facility deployments
// leave it empty so requests use the API served on the facility LAN.
const API_BASE_URL=(import.meta.env.VITE_API_BASE_URL??'').replace(/\/$/,'');
const apiUrl=(path:string)=>`${API_BASE_URL}${path}`;

export async function login(token:string):Promise<User>{
 const response=await fetch(apiUrl('/api/auth/me'),{headers:{Authorization:`Bearer ${token}`}});
 if(!response.ok) throw new Error('Sign-in failed. Check the demo token and try again.');
 return response.json() as Promise<User>;
}
export async function fetchFollowUp(token:string,facility:string,status:string,page:number,signal?:AbortSignal):Promise<Page>{
 const q=new URLSearchParams({facility_id:facility,page:String(page),page_size:'50',sort:'days_overdue_desc'}); if(status) q.set('status',status);
 const response=await fetch(apiUrl(`/api/follow-up?${q}`),{headers:{Authorization:`Bearer ${token}`},signal});
 if(response.status===401) throw new Error('Your sign-in has expired. Sign in again.');
 if(response.status===403) throw new Error('Your account does not have access to this facility.');
 if(!response.ok) throw new Error('The follow-up list could not be loaded. Check your connection and retry.');
 return response.json() as Promise<Page>;
}
export async function recordContact(token:string,patientId:string,contactedAt:string,note:string):Promise<void>{
 const response=await fetch(apiUrl(`/api/follow-up/${encodeURIComponent(patientId)}/contacted`),{
  method:'POST',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},
  body:JSON.stringify({contacted_at:new Date(contactedAt).toISOString(),note:note.trim()||null})
 });
 if(response.status===401) throw new Error('Your sign-in has expired. Sign in again.');
 if(response.status===403) throw new Error('Your account is not allowed to record contacts for this patient.');
 if(!response.ok) throw new Error('The contact attempt could not be saved. Please retry.');
}
