export type Status = 'due_soon'|'missed'|'overdue';
export interface Patient { id:string; patient_number:string; first_name:string; last_name:string; facility_id:string; facility_name:string; appointment_date:string; days_overdue:number; follow_up_status:Status; phone_number:string|null; last_contact_attempt:string|null }
export interface Page { page:number; page_size:number; total:number; items:Patient[] }
export async function fetchFollowUp(facility:string,status:string,signal?:AbortSignal):Promise<Page>{
 const q=new URLSearchParams({facility_id:facility,page:'1',page_size:'50',sort:'days_overdue_desc'}); if(status) q.set('status',status);
 const response=await fetch(`/api/follow-up?${q}`,{headers:{Authorization:'Bearer district-demo'},signal});
 if(!response.ok) throw new Error('The follow-up list could not be loaded. Check your connection and retry.');
 return response.json() as Promise<Page>;
}
