"use client";
import Link from "next/link";
import {usePathname,useRouter} from "next/navigation";
import {ReactNode,useState} from "react";
import {useQuery,useQueryClient} from "@tanstack/react-query";
import {Activity,Bell,CalendarDays,Pill,Bot,Users,HeartPulse,Receipt,FlaskConical,ShieldCheck,Building2,LogOut,Menu,X,Moon,Sun} from "lucide-react";
import {useAuthStore} from "@/hooks/useAuthStore";
import {useOperations,Notice} from "@/hooks/useOperations";
import {apiFetch} from "@/services/api";

export function WorkspaceShell({title,description,section,children}:{title:string;description?:string;section?:string;children:ReactNode}){
 const pathname=usePathname();const router=useRouter();const qc=useQueryClient();const [menu,setMenu]=useState(false);
 const {token,organization,scope,permissions,accessError}=useOperations();
 const {user,activeRoleKey,darkMode,toggleDarkMode,switchOrganization,logout}=useAuthStore();
 const notices=useQuery({queryKey:[...scope,"notices"],queryFn:()=>apiFetch<Notice[]>("/operations/notices"),enabled:!!token&&!!organization,refetchInterval:15000});
 const unread=notices.data?.filter(n=>n.status==="unread").length??0;
 const platform=activeRoleKey==="platform_super_admin";
 const items=[
  {href:"/dashboard",label:platform?"Platform overview":"Overview & KPIs",icon:Activity,visible:true},
  {href:"/dashboard?section=erp",label:"Patients & beds",icon:Users,visible:!!(permissions["patients:read"]||permissions["wards:read"])},
  {href:"/appointments",label:"Appointments",icon:CalendarDays,visible:!!permissions["appointments:read"]},
  {href:"/dashboard?section=icu_er",label:"ICU & emergency",icon:HeartPulse,visible:!!(permissions["icu_records:read"]||permissions["emergencies:read"])},
  {href:"/pharmacy",label:"Pharmacy stock",icon:Pill,visible:!!permissions["pharmacy:read"]},
  {href:"/dashboard?section=pharmacy_lab",label:"Diagnostics & LIMS",icon:FlaskConical,visible:!!permissions["diagnostics:read"]},
  {href:"/dashboard?section=billing",label:"Billing & finance",icon:Receipt,visible:!!permissions["billing:read"]},
  {href:"/notifications",label:"Notifications",icon:Bell,visible:true},
  {href:"/agents",label:"Multi-agent workflows",icon:Bot,visible:!!(permissions["appointments:read"]||permissions["pharmacy:read"])},
  {href:"/assistant",label:"Healthcare assistant",icon:Activity,visible:!!permissions["ai_workflows:create"]},
  {href:"/dashboard?section=ai",label:"Clinical AI & approvals",icon:ShieldCheck,visible:!!(permissions["approvals:read"]||permissions["ai_workflows:read"])},
  {href:"/dashboard?section=platform",label:"Organizations",icon:Building2,visible:platform},
 ].filter(item=>item.visible);
 function signOut(){qc.clear();logout();router.replace("/login");}
 if(!token)return <main className="min-h-screen grid place-items-center bg-slate-50"><Link href="/login" className="rounded-lg bg-teal-700 text-white px-5 py-3">Sign in to CareFlow</Link></main>;
 return <div className="cf-workspace min-h-screen flex bg-slate-50 dark:bg-[#08121d] text-slate-900 dark:text-slate-100">
  <a href="#workspace-content" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-white focus:p-3">Skip to content</a>
  {menu&&<button className="fixed inset-0 z-30 bg-black/40 md:hidden" aria-label="Close navigation overlay" onClick={()=>setMenu(false)}/>}
  <aside aria-label="CareFlow sidebar" className={`${menu?"flex":"hidden"} md:flex fixed md:sticky top-0 inset-y-0 left-0 z-40 w-64 shrink-0 h-screen flex-col justify-between bg-[#0F2942] text-white p-4 overflow-y-auto`}>
   <div><div className="flex items-center justify-between mb-6"><Link href="/dashboard" className="flex gap-2 items-center"><Activity className="h-7 w-7 text-teal-400"/><div><p className="font-bold">CareFlow</p><p className="text-[10px] uppercase tracking-wider text-teal-300">Unified healthcare workspace</p></div></Link><button className="md:hidden" aria-label="Close navigation" onClick={()=>setMenu(false)}><X size={20}/></button></div>
    <label htmlFor="workspace-organization" className="block text-xs text-slate-300 mb-2">Active organization</label><select id="workspace-organization" className="w-full rounded-lg border border-white/20 bg-[#173a59] text-white p-2 text-xs mb-5" value={organization??""} onChange={e=>{switchOrganization(e.target.value);setMenu(false);router.push("/dashboard");}}>{user?.memberships.map(m=><option key={m.organization_id} value={m.organization_id}>{m.organization_name}</option>)}</select>
    <nav aria-label="CareFlow workspace" className="space-y-1">{items.map(item=>{const Icon=item.icon;const active=item.href.includes("?section=")?pathname==="/dashboard"&&section===item.href.split("=")[1]:pathname===item.href&&(pathname!=="/dashboard"||!section||section==="overview");return <Link key={item.href} href={item.href} aria-current={active?"page":undefined} onClick={()=>setMenu(false)} className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm ${active?"bg-teal-700 text-white":"text-slate-200 hover:bg-white/10"}`}><Icon size={17}/><span className="flex-1">{item.label}</span>{item.href==="/notifications"&&unread>0&&<span className="rounded-full bg-teal-300 text-slate-900 px-2 text-xs">{unread}</span>}</Link>})}</nav>
   </div><div className="border-t border-white/15 mt-6 pt-4"><p className="text-sm truncate">{user?.full_name}</p><p className="text-xs text-teal-300 capitalize mb-3">{activeRoleKey?.replaceAll("_"," ")}</p><div className="flex gap-2"><button className="rounded-lg bg-white/10 flex-1 py-2 text-xs flex items-center justify-center gap-2" onClick={toggleDarkMode}>{darkMode?<Sun size={14}/>:<Moon size={14}/>} {darkMode?"Light":"Dark"}</button><button className="rounded-lg bg-rose-700 flex-1 py-2 text-xs flex items-center justify-center gap-2" onClick={signOut}><LogOut size={14}/>Sign out</button></div></div>
  </aside>
  <div className="min-w-0 flex-1"><header className="flex items-center justify-between gap-4 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0b1623] px-5 md:px-8 py-4"><div className="flex items-center gap-3"><button aria-label="Open navigation" className="md:hidden" onClick={()=>setMenu(true)}><Menu size={21}/></button><div><p className="font-semibold text-sm">{user?.memberships.find(m=>m.organization_id===organization)?.organization_name??"CareFlow workspace"}</p><p className="text-xs text-slate-500">Synthetic demonstration environment</p></div></div><Link aria-label={`Notifications, ${unread} unread`} href="/notifications" className="flex items-center gap-2 rounded-lg border border-slate-200 dark:border-slate-700 px-3 py-2 text-sm"><Bell size={17}/>{unread} unread</Link></header>
   <main id="workspace-content" className="p-5 md:p-8 max-w-[1600px] mx-auto"><div className="mb-6"><h1 className="text-2xl md:text-3xl font-bold text-[#0F2942] dark:text-white">{title}</h1>{description&&<p className="text-slate-500 dark:text-slate-400 mt-2">{description}</p>}</div>{accessError&&<p role="alert" className="text-red-700 mb-4">{accessError.message}</p>}{children}</main>
  </div>
 </div>;
}
