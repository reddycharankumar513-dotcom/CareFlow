"use client";
import Link from "next/link";
import {useQuery,useMutation,useQueryClient} from "@tanstack/react-query";
import {apiFetch} from "@/services/api";
import {OperationsShell,useOperations,Notice} from "@/components/OperationsShell";
export default function Notifications(){
 const {token,scope}=useOperations();const qc=useQueryClient();
 const notices=useQuery({queryKey:[...scope,"notices"],queryFn:()=>apiFetch<Notice[]>("/operations/notices"),enabled:!!token,refetchInterval:15000});
 const ack=useMutation({mutationFn:(id:string)=>apiFetch(`/operations/notices/${id}/acknowledge`,{method:"POST"}),onSuccess:()=>qc.invalidateQueries({queryKey:scope})});
 return <OperationsShell title="Notifications & stock alerts" description="Linked in-app alerts for stock thresholds, batch expiry, replenishment reviews and appointment updates. Refreshes every 15 seconds.">{(notices.error||ack.error)&&<p role="alert" className="text-red-800 mb-5">{(notices.error??ack.error)?.message}</p>}<div className="space-y-4">{notices.isLoading&&<p>Loading notifications...</p>}{notices.data?.length===0&&<p className="bg-white rounded-xl p-6 border">No notifications yet. Stock scans and appointment activity will appear here.</p>}{notices.data?.map(n=><article key={n.id} className={`bg-white rounded-xl border p-5 ${n.status==="unread"?"border-l-4 border-l-teal-600":""}`}><div className="flex flex-wrap justify-between gap-4"><div><p className="text-xs uppercase text-slate-500">{n.kind.replaceAll("_"," ")} / {n.status}</p><h2 className="font-semibold text-lg mt-1">{n.title}</h2><p className="text-slate-600 mt-2">{n.summary}</p></div><div className="flex gap-4 items-center"><Link href={n.href} className="text-teal-800 underline">Open linked record</Link>{n.status==="unread"&&<button disabled={ack.isPending} className="text-sm underline" onClick={()=>ack.mutate(n.id)}>Acknowledge</button>}</div></div></article>)}</div></OperationsShell>;
}
