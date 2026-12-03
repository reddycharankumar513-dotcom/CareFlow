"use client";

import React, { useState } from "react";
import Link from "next/link";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import { useOperations } from "@/hooks/useOperations";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  BedDouble,
  Bot,
  Building2,
  CheckCircle2,
  FileText,
  FlaskConical,
  HeartPulse,
  LogOut,
  Moon,
  Pill,
  QrCode,
  Receipt,
  ShieldAlert,
  Sun,
  Users,
} from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CareFlowAPI } from "@/services/api";
import { useAuthStore } from "@/hooks/useAuthStore";
import { Badge, Button, Card } from "@/components/ui";

type TabKey = "overview" | "erp" | "icu_er" | "pharmacy_lab" | "billing" | "ai" | "platform";

export function RoleDashboardView({section}:{section?:string}) {
 const organization=useAuthStore(s=>s.activeOrganizationId);
 const userId=useAuthStore(s=>s.user?.id);
 return <DashboardContent key={`${organization}:${userId}`} section={section}/>;
}

function DashboardContent({section}:{section?:string}) {
  const qc = useQueryClient();
  const { activeOrganizationId, activeRoleKey } =
    useAuthStore();
  const {scope,permissions,accessLoading}=useOperations();
  const sections:TabKey[]=["overview","erp","icu_er","pharmacy_lab","billing","ai","platform"];
  const tab:TabKey=sections.includes(section as TabKey)?section as TabKey:activeRoleKey==="platform_super_admin"?"platform":"overview";

  // Local interactive form states
  const [newPatientName, setNewPatientName] = useState("");
  const [newPatientPhone, setNewPatientPhone] = useState("");
  const [qrPreview, setQrPreview] = useState<{ mrn: string; qr_png_base64: string } | null>(null);
  const [emgComplaint, setEmgComplaint] = useState("");
  const [aiInput, setAiInput] = useState("");
  const [aiLang, setAiLang] = useState<"en" | "te" | "hi">("en");
  const [aiMessages, setAiMessages] = useState<
    Array<{ role: "user" | "assistant"; text: string; agent?: string; isEmergency?: boolean; requiresApproval?: boolean }>
  >([]);

  const isSuperAdmin = activeRoleKey === "platform_super_admin";

  const analyticsQ = useQuery({
    queryKey: [...scope, "analytics"],
    queryFn: () => CareFlowAPI.getAnalyticsDashboard(),
    enabled: !isSuperAdmin && !!activeOrganizationId && !!permissions["organizations:read"],
    refetchInterval: 15000,
  });

  const wardsQ = useQuery({
    queryKey: [...scope, "wards"],
    queryFn: () => CareFlowAPI.getWardsAndBeds(),
    enabled: !isSuperAdmin && !!permissions["wards:read"] && (tab === "erp" || tab === "overview"),
  });

  const patientsQ = useQuery({
    queryKey: [...scope, "patient-records"],
    queryFn: () => CareFlowAPI.getPatients(),
    enabled: !isSuperAdmin && !!permissions["patients:read"] && tab === "erp",
  });

  const simTelemetryQ = useQuery({
    queryKey: [...scope, "sim-telemetry"],
    queryFn: () => CareFlowAPI.getSimulatedTelemetry(),
    enabled: !isSuperAdmin && !!permissions["icu_records:read"] && tab === "icu_er",
    refetchInterval: 8000,
  });

  const emergenciesQ = useQuery({
    queryKey: [...scope, "emergencies"],
    queryFn: () => CareFlowAPI.getEmergencies(),
    enabled: !isSuperAdmin && !!permissions["emergencies:read"] && tab === "icu_er",
  });


  const diagnosticsQ = useQuery({
    queryKey: [...scope, "diagnostics"],
    queryFn: () => CareFlowAPI.getDiagnosticsOverview(),
    enabled: !isSuperAdmin && !!permissions["diagnostics:read"] && tab === "pharmacy_lab",
  });

  const invoicesQ = useQuery({
    queryKey: [...scope, "invoices"],
    queryFn: () => CareFlowAPI.getInvoices(),
    enabled: !isSuperAdmin && !!permissions["billing:read"] && tab === "billing",
  });

  const roleCardsQ = useQuery({
    queryKey: [...scope, "role-cards"],
    queryFn: () => CareFlowAPI.getRoleCards(),
    enabled: !isSuperAdmin && !!permissions["ai_workflows:read"] && tab === "ai",
  });

  const approvalsQ = useQuery({
    queryKey: [...scope, "approvals"],
    queryFn: () => CareFlowAPI.getApprovals(),
    enabled: !isSuperAdmin && !!permissions["approvals:read"] && tab === "ai",
  });

  const replenishmentsQ=useQuery({queryKey:[...scope,"reorders"],queryFn:()=>import("@/services/api").then(({apiFetch})=>apiFetch<Array<{id:string;status:string;quantity:number}>>("/operations/reorders")),enabled:tab==="ai"&&!!permissions["procurement:read"]});

  const platformOrgsQ = useQuery({
    queryKey: [...scope, "platform-orgs"],
    queryFn: () => CareFlowAPI.getPlatformOrgs(),
    enabled: isSuperAdmin && tab === "platform",
  });

  const platformOverviewQ = useQuery({
    queryKey: [...scope, "platform-overview"],
    queryFn: () => CareFlowAPI.getPlatformOverview(),
    enabled: isSuperAdmin && tab === "platform",
  });

  const createPatientMut = useMutation({
    mutationFn: () => CareFlowAPI.createPatient({ full_name: newPatientName, phone: newPatientPhone }),
    onSuccess: () => {
      setNewPatientName("");
      setNewPatientPhone("");
      qc.invalidateQueries({ queryKey: scope });
      qc.invalidateQueries({ queryKey: [...scope, "analytics"] });
    },
  });

  const createEmgMut = useMutation({
    mutationFn: () => CareFlowAPI.registerEmergency({ chief_complaint: emgComplaint, triage_level: "priority_red" }),
    onSuccess: () => {
      setEmgComplaint("");
      qc.invalidateQueries({ queryKey: [...scope, "emergencies"] });
      qc.invalidateQueries({ queryKey: [...scope, "analytics"] });
    },
  });

  const aiChatMut = useMutation({
    mutationFn: (msg: string) => CareFlowAPI.aiChat({ message: msg, language: aiLang }),
    onSuccess: (res) => {
      setAiMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.response,
          agent: res.selected_agent,
          isEmergency: res.is_emergency,
          requiresApproval: res.requires_approval,
        },
      ]);
      qc.invalidateQueries({ queryKey: [...scope, "approvals"] });
    },
  });

  const decideApprovalMut = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approved" | "rejected" }) =>
      CareFlowAPI.decideApproval(id, decision),
    onSuccess: () => qc.invalidateQueries({ queryKey: [...scope, "approvals"] }),
  });

  const kpis = analyticsQ.data?.kpis;
  const chartData = kpis
    ? [
        { name: "Billed (INR)", amount: kpis.total_billed_inr },
        { name: "Collected (INR)", amount: kpis.total_collected_inr },
        { name: "Pending (INR)", amount: kpis.pending_bills_inr },
      ]
    : [];

  const titles:Record<TabKey,string>={overview:"Hospital overview",erp:"Patients & bed management",icu_er:"ICU & emergency",pharmacy_lab:"Diagnostics & laboratory",billing:"Billing & finance",ai:"Clinical AI & approval workspace",platform:"Platform governance"};
  const canView=tab==="overview" || (tab==="platform"?isSuperAdmin:tab==="erp"?permissions["patients:read"]||permissions["wards:read"]:tab==="icu_er"?permissions["icu_records:read"]||permissions["emergencies:read"]:tab==="pharmacy_lab"?permissions["diagnostics:read"]:tab==="billing"?permissions["billing:read"]:permissions["ai_workflows:read"]||permissions["approvals:read"]);
  if(!canView&&!accessLoading)return <WorkspaceShell title={titles[tab]} section={tab}><p role="alert">This section is unavailable for your current role. Use the permitted modules in the sidebar.</p></WorkspaceShell>;
  return <WorkspaceShell title={titles[tab]} section={tab} description="Your original CareFlow hospital modules and connected operational workflows in one workspace."><div className="space-y-6">
        {tab==="overview"&&<div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">{[
          {href:"/appointments",label:"Appointments",description:"Book, reschedule and manage live doctor slots",allowed:permissions["appointments:read"]},
          {href:"/pharmacy",label:"Pharmacy stock",description:"Batches, receipts, dispensing and replenishment",allowed:permissions["pharmacy:read"]},
          {href:"/notifications",label:"Notifications & alerts",description:"Linked hospital notices and stock warnings",allowed:true},
          {href:"/agents",label:"Multi-agent workflows",description:"Coordinate appointments, inventory and approvals",allowed:permissions["appointments:read"]||permissions["pharmacy:read"]},
        ].filter(item=>item.allowed).map(item=><Link key={item.href} href={item.href} className="rounded-xl border bg-white dark:bg-slate-900 dark:border-slate-700 p-5 hover:border-teal-500"><h2 className="font-semibold text-teal-700 dark:text-teal-300">{item.label}</h2><p className="mt-2 text-sm text-slate-500">{item.description}</p></Link>)}</div>}
        {/* OVERVIEW TAB */}
        {tab === "overview" && kpis && (
          <div className="space-y-6">
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {[
                { label: "Total Patients", value: kpis.total_patients, icon: Users },
                { label: "ICU Occupancy", value: `${kpis.icu_occupancy_percent}%`, icon: HeartPulse },
                { label: "Available Beds", value: `${kpis.available_beds} / ${kpis.total_beds}`, icon: BedDouble },
                { label: "Pending Bills", value: `₹${kpis.pending_bills_inr.toLocaleString()}`, icon: Receipt },
                { label: "Today's Appointments", value: kpis.todays_appointments, icon: FileText },
                { label: "Active Admissions", value: kpis.current_admissions, icon: Activity },
                { label: "Active Emergencies", value: kpis.emergency_cases, icon: AlertTriangle },
                { label: "Inventory Alerts", value: kpis.inventory_alerts, icon: Pill },
              ].map((stat) => (
                <Card key={stat.label} className="p-4 flex items-center justify-between">
                  <div>
                    <div className="text-xs text-slate-500">{stat.label}</div>
                    <div className="text-2xl font-bold text-[#0F2942] dark:text-white mt-1">{stat.value}</div>
                  </div>
                  <stat.icon className="h-6 w-6 text-[#0D9488]" />
                </Card>
              ))}
            </div>

            <div className="grid lg:grid-cols-2 gap-6">
              <Card className="p-5 space-y-3">
                <h2 className="font-semibold text-[#0F2942] dark:text-white">Revenue &amp; Receivables Snapshot (INR)</h2>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="name" />
                      <YAxis />
                      <Tooltip />
                      <Bar dataKey="amount" fill="#0D9488" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card className="p-5 space-y-3">
                <h2 className="font-semibold text-[#0F2942] dark:text-white">Live Ward &amp; Bed Status</h2>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                  {wardsQ.data?.beds.map((b) => (
                    <div
                      key={b.id}
                      className={`rounded-lg border p-3 text-xs ${
                        b.status === "occupied"
                          ? "border-amber-300 bg-amber-50 dark:bg-amber-950/30"
                          : "border-teal-300 bg-teal-50 dark:bg-teal-950/30"
                      }`}
                    >
                      <div className="font-bold">{b.bed_number}</div>
                      <div className="uppercase text-[10px] text-slate-600 dark:text-slate-300">
                        {b.bed_type} • {b.status}
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          </div>
        )}

        {/* ERP & PATIENTS TAB */}
        {tab === "erp" && (
          <div className="grid lg:grid-cols-3 gap-6">
            <Card className="p-5 space-y-4">
              <h2 className="font-semibold text-[#0F2942] dark:text-white">Register New Patient</h2>
              <input
                value={newPatientName}
                onChange={(e) => setNewPatientName(e.target.value)}
                placeholder="Full Name (Synthetic)"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm bg-transparent"
              />
              <input
                value={newPatientPhone}
                onChange={(e) => setNewPatientPhone(e.target.value)}
                placeholder="Phone (+91-...)"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm bg-transparent"
              />
              <Button
                variant="teal"
                className="w-full"
                disabled={!permissions["patients:create"] || !newPatientName || createPatientMut.isPending}
                onClick={() => createPatientMut.mutate()}
              >
                {createPatientMut.isPending ? "Registering..." : "Register & Generate QR ID"}
              </Button>
              {qrPreview && (
                <div className="p-3 border rounded-lg text-center space-y-2">
                  <div className="text-xs font-semibold">QR ID: {qrPreview.mrn}</div>
                  <img
                    src={`data:image/png;base64,${qrPreview.qr_png_base64}`}
                    alt="Patient QR"
                    className="mx-auto h-32 w-32"
                  />
                </div>
              )}
            </Card>

            <Card className="p-5 lg:col-span-2 space-y-3">
              <h2 className="font-semibold text-[#0F2942] dark:text-white">Registered Patients</h2>
              <div className="divide-y divide-slate-200 dark:divide-slate-800">
                {patientsQ.data?.map((p) => (
                  <div key={p.id} className="py-3 flex items-center justify-between gap-3">
                    <div>
                      <div className="font-medium text-sm">{p.full_name}</div>
                      <div className="text-xs text-slate-500">
                        MRN: {p.mrn} • Blood: {p.blood_group || "N/A"} • {p.phone || "No phone"}
                      </div>
                    </div>
                    <div className="flex items-center gap-3">{permissions["appointments:create"]&&<Link href={`/appointments?patient=${p.id}`} className="text-xs text-teal-700 underline">Book appointment</Link>}
                    <Button
                      variant="outline"
                      onClick={async () => {
                        const qr = await CareFlowAPI.getPatientQR(p.id);
                        setQrPreview(qr);
                      }}
                    >
                      <QrCode className="h-4 w-4" /> QR Card
                    </Button></div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        )}

        {/* ICU & EMERGENCY TAB */}
        {tab === "icu_er" && (
          <div className="grid lg:grid-cols-2 gap-6">
            <Card className="p-5 space-y-4 border-amber-300">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-[#0F2942] dark:text-white">ICU Telemetry Monitor</h2>
                <Badge variant="warning">SIMULATED DATA — NOT LIVE TELEMETRY</Badge>
              </div>
              {simTelemetryQ.data && (
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div className="p-3 rounded-lg bg-slate-100 dark:bg-slate-800">
                    Heart Rate: <strong>{String(simTelemetryQ.data.heart_rate_bpm)} bpm</strong>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-100 dark:bg-slate-800">
                    SpO2: <strong>{String(simTelemetryQ.data.spo2_percent)}%</strong>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-100 dark:bg-slate-800">
                    Resp Rate: <strong>{String(simTelemetryQ.data.respiratory_rate)} /min</strong>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-100 dark:bg-slate-800">
                    AI Device Control: <strong>DISABLED</strong>
                  </div>
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-[#0F2942] dark:text-white">Rapid Emergency Intake (Zero Payment Block)</h2>
                <Badge variant="danger">Priority Care</Badge>
              </div>
              <div className="flex gap-2">
                <input
                  value={emgComplaint}
                  onChange={(e) => setEmgComplaint(e.target.value)}
                  placeholder="Chief emergency complaint..."
                  className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm bg-transparent"
                />
                <Button variant="danger" disabled={!emgComplaint} onClick={() => createEmgMut.mutate()}>
                  Register ER
                </Button>
              </div>
              <div className="space-y-2">
                {emergenciesQ.data?.map((e) => (
                  <div key={String(e.id)} className="p-3 rounded-lg border border-rose-200 dark:border-rose-900 text-xs">
                    <div className="font-bold">{String(e.temporary_identifier)} • {String(e.triage_level)}</div>
                    <div>{String(e.chief_complaint)}</div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        )}

        {/* PHARMACY & LABS TAB */}
        {tab === "pharmacy_lab" && (
          <div className="grid lg:grid-cols-2 gap-6">
            <Card className="p-5 space-y-3"><h2 className="font-semibold">Connected pharmacy operations</h2><p className="text-sm text-slate-500">Manage receipts, dispensing, expiry alerts and replenishment in the unified pharmacy workspace.</p><Link href="/pharmacy" className="text-teal-700 underline">Open pharmacy stock and ledger</Link></Card>

            <Card className="p-5 space-y-3">
              <h2 className="font-semibold flex items-center gap-2"><FlaskConical className="h-4 w-4 text-teal-600" /> Diagnostic LIMS Catalogue</h2>
              <div className="space-y-2 text-xs">
                {((diagnosticsQ.data?.tests as Array<Record<string, unknown>>) || []).map((t) => (
                  <div key={String(t.id)} className="p-2.5 rounded border flex justify-between">
                    <span>{String(t.name)} ({String(t.sample_type)})</span>
                    <strong>₹{String(t.price_inr)}</strong>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        )}

        {/* BILLING TAB */}
        {tab === "billing" && (
          <Card className="p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-[#0F2942] dark:text-white">Multi-Tax Invoices &amp; Ledger</h2>
              <Badge variant="navy">Deterministic GST Engine</Badge>
            </div>
            <div className="space-y-2 text-sm">
              {invoicesQ.data?.map((inv) => (
                <div key={String(inv.id)} className="p-3 rounded-lg border flex flex-wrap justify-between gap-2">
                  <div>
                    <div className="font-semibold">{String(inv.invoice_number)}</div>
                    <div className="text-xs text-slate-500">Type: {String(inv.invoice_type)} • Tax: ₹{String(inv.tax_inr)}</div>
                  </div>
                  <div className="text-right">
                    <div className="font-bold">₹{String(inv.total_inr)} (Paid: ₹{String(inv.paid_inr)})</div>
                    <Badge variant={inv.status === "paid" ? "teal" : "warning"}>{String(inv.status)}</Badge>
                  </div>
                </div>
              ))}
            </div>
          </Card>
        )}

        {/* AGENTIC AI & HITL TAB */}
        {tab === "ai" && (
          <div className="grid lg:grid-cols-3 gap-6">
            <Card className="lg:col-span-3 p-5 flex flex-wrap gap-5"><Link className="text-teal-700 underline" href="/assistant">Open healthcare & operations assistant</Link><Link className="text-teal-700 underline" href="/agents">Open live multi-agent workflows</Link>{permissions["procurement:read"]&&<Link className="text-teal-700 underline" href="/pharmacy?view=reorders">Review replenishment requests</Link>}</Card>
            <Card className="p-5 lg:col-span-2 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold flex items-center gap-2">
                  <Bot className="h-5 w-5 text-teal-600" /> Clinical workflow drafts &amp; review
                </h2>
                <select
                  value={aiLang}
                  onChange={(e) => setAiLang(e.target.value as "en" | "te" | "hi")}
                  className="rounded border px-2 py-1 text-xs bg-transparent"
                >
                  <option value="en">English</option>
                  <option value="te">తెలుగు (Telugu)</option>
                  <option value="hi">हिंदी (Hindi)</option>
                </select>
              </div>

              <div className="h-72 overflow-y-auto space-y-2.5 p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border">
                {aiMessages.length === 0 && (
                  <p className="text-xs text-slate-500">
                    Try asking: &quot;Check ICU visiting hours&quot;, &quot;Please draft a discharge summary&quot;, or test emergency/injection guardrails.
                  </p>
                )}
                {aiMessages.map((m, idx) => (
                  <div
                    key={idx}
                    className={`p-3 rounded-lg text-sm ${
                      m.role === "user"
                        ? "bg-[#0F2942] text-white ml-10"
                        : m.isEmergency
                          ? "bg-rose-50 border border-rose-300 text-rose-900 mr-10"
                          : "bg-white dark:bg-slate-900 border mr-10"
                    }`}
                  >
                    {m.agent && <div className="text-[11px] font-semibold text-teal-600 mb-1">Agent: {m.agent}</div>}
                    <div>{m.text}</div>
                  </div>
                ))}
              </div>

              <div className="flex gap-2">
                <input
                  value={aiInput}
                  onChange={(e) => setAiInput(e.target.value)}
                  placeholder="Ask CareFlow multi-agent supervisor..."
                  className="flex-1 rounded-lg border px-3 py-2 text-sm bg-transparent"
                />
                <Button
                  variant="teal"
                  disabled={!aiInput || aiChatMut.isPending}
                  onClick={() => {
                    const msg = aiInput;
                    setAiMessages((prev) => [...prev, { role: "user", text: msg }]);
                    setAiInput("");
                    aiChatMut.mutate(msg);
                  }}
                >
                  Send
                </Button>
              </div>
            </Card>

            <Card className="p-5 space-y-4">
              <h2 className="font-semibold flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 text-amber-600" /> HITL Approval Queue
              </h2>
              {permissions["procurement:read"]&&<Link href="/pharmacy?view=reorders" className="block border rounded-lg p-3 text-sm text-teal-700"><strong>{replenishmentsQ.data?.filter(r=>r.status==="pending_review").length??0}</strong> replenishment requests awaiting staff review. Open stock approval queue.</Link>}
              <div className="space-y-2.5 max-h-96 overflow-y-auto">
                {approvalsQ.data?.map((req) => (
                  <div key={req.id} className="p-3 rounded-lg border space-y-2 text-xs">
                    <div className="flex justify-between">
                      <strong>{req.request_type}</strong>
                      <Badge variant={req.status === "approved" ? "teal" : req.status === "pending" ? "warning" : "danger"}>
                        {req.status}
                      </Badge>
                    </div>
                    <div className="text-slate-500">{req.reason}</div>
                    {req.status === "pending" && permissions["approvals:approve"] && (
                      <div className="flex gap-2">
                        <Button
                          variant="teal"
                          className="py-1 px-2.5 text-xs"
                          onClick={() => decideApprovalMut.mutate({ id: req.id, decision: "approved" })}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                        </Button>
                        <Button
                          variant="danger"
                          className="py-1 px-2.5 text-xs"
                          onClick={() => decideApprovalMut.mutate({ id: req.id, decision: "rejected" })}
                        >
                          Reject
                        </Button>
                      </div>
                    )}
                  </div>
                ))}
                {roleCardsQ.data && (
                  <div className="pt-2 border-t text-xs text-slate-500">
                    Registered Role Cards: <strong>{roleCardsQ.data.total_agents}</strong> coordinated agents active.
                  </div>
                )}
              </div>
            </Card>
          </div>
        )}

        {/* PLATFORM SUPER ADMIN TAB */}
        {tab === "platform" && isSuperAdmin && (
          <div className="space-y-6">
            <Card className="p-4 border-amber-300 bg-amber-50/70 dark:bg-amber-950/20 text-xs text-amber-900 dark:text-amber-200">
              <strong>PHI Privacy Boundary:</strong> {String(platformOverviewQ.data?.phi_access_policy || "Super Admins cannot inspect clinical PHI without logged support authorization.")}
            </Card>
            <Card className="p-5 space-y-3">
              <h2 className="font-semibold text-[#0F2942] dark:text-white">Registered Healthcare Organizations</h2>
              <div className="space-y-2">
                {platformOrgsQ.data?.map((o) => (
                  <div key={String(o.id)} className="p-3 rounded-lg border flex items-center justify-between text-sm">
                    <div>
                      <div className="font-semibold">{String(o.name)}</div>
                      <div className="text-xs text-slate-500">{String(o.organization_type)} • {String(o.city)}, {String(o.state)}</div>
                    </div>
                    <Badge variant={o.status === "active" ? "teal" : "danger"}>{String(o.status)}</Badge>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        )}
      </div></WorkspaceShell>;
}
