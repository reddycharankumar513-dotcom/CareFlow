import { useAuthStore } from "@/hooks/useAuthStore";
import type { LoginResponse } from "@/types/careflow";

// Browser requests stay on the current deployment; service discovery runs in the API Route Handler.
const API_BASE = "/api/v1";

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { token, activeOrganizationId } = useAuthStore.getState();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (activeOrganizationId) {
    headers.set("X-Organization-Id", activeOrganizationId);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((entry: {loc?: (string | number)[]; msg?: string}) => `${entry.loc?.slice(1).join(".") || "Request"}: ${entry.msg || "Invalid value"}`).join("; ");
    } catch {
      // ignore parse failure
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const CareFlowAPI = {
  login: (email: string, password: string) =>
    apiFetch<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    phone?: string;
    preferred_language: "en" | "te" | "hi";
  }) =>
    apiFetch<LoginResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getDemoDirectory: () =>
    apiFetch<{
      synthetic_demo_only: boolean;
      accounts: Array<{
        email: string;
        full_name: string;
        role_key: string;
        role_name: string;
        organization_name: string;
      }>;
    }>("/auth/demo-directory"),
  getAnalyticsDashboard: () =>
    apiFetch<{ organization_name: string; kpis: import("@/types/careflow").DashboardKPIs }>(
      "/finance/analytics/dashboard"
    ),
  getWardsAndBeds: () =>
    apiFetch<{ wards: Array<{ id: string; name: string; ward_type: string; floor: string }>; beds: import("@/types/careflow").BedItem[] }>(
      "/erp/wards"
    ),
  getPatients: () => apiFetch<import("@/types/careflow").PatientItem[]>("/erp/patients"),
  createPatient: (payload: { full_name: string; phone?: string; blood_group?: string; gender?: string }) =>
    apiFetch<import("@/types/careflow").PatientItem>("/erp/patients", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getPatientQR: (patientId: string) =>
    apiFetch<{ mrn: string; qr_code_token: string; qr_png_base64: string }>(`/erp/patients/${patientId}/qr`),
  getDoctors: () => apiFetch<import("@/types/careflow").DoctorItem[]>("/erp/doctors"),
  getAppointments: () => apiFetch<Array<Record<string, unknown>>>("/erp/appointments"),
  bookAppointment: (payload: Record<string, unknown>) =>
    apiFetch<Record<string, unknown>>("/erp/appointments", { method: "POST", body: JSON.stringify(payload) }),
  getQueues: () => apiFetch<Array<Record<string, unknown>>>("/erp/queues"),
  getPublicQueue: (slug: string) =>
    apiFetch<{ organization_name: string; tokens: Array<{ display_code: string; status: string; estimated_wait_minutes: number }> }>(
      `/erp/public/queue/${slug}`
    ),
  getICUOverview: () => apiFetch<Record<string, unknown>>("/critical-care/icu/overview"),
  getSimulatedTelemetry: () => apiFetch<Record<string, unknown>>("/critical-care/icu/simulated-telemetry"),
  getEmergencies: () => apiFetch<Array<Record<string, unknown>>>("/critical-care/emergencies"),
  registerEmergency: (payload: { chief_complaint: string; triage_level: string }) =>
    apiFetch<Record<string, unknown>>("/critical-care/emergencies", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAmbulances: () => apiFetch<Array<Record<string, unknown>>>("/critical-care/ambulances"),
  getPharmacyInventory: () => apiFetch<Record<string, unknown>>("/ecosystem/pharmacy/inventory"),
  dispenseFefo: (payload: Record<string, unknown>) =>
    apiFetch<Record<string, unknown>>("/ecosystem/pharmacy/dispense", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getDiagnosticsOverview: () => apiFetch<Record<string, unknown>>("/ecosystem/diagnostics/overview"),
  getInvoices: () => apiFetch<Array<Record<string, unknown>>>("/finance/invoices"),
  createInvoice: (payload: Record<string, unknown>) =>
    apiFetch<Record<string, unknown>>("/finance/invoices", { method: "POST", body: JSON.stringify(payload) }),
  getInsuranceClaims: () => apiFetch<Record<string, unknown>>("/finance/insurance/claims"),
  getRoleCards: () =>
    apiFetch<{ total_agents: number; agents: import("@/types/careflow").AgentRoleCard[] }>("/ai/agents/role-cards"),
  aiChat: (payload: { message: string; language: "en" | "te" | "hi" }) =>
    apiFetch<{
      thread_id: string;
      selected_agent: string;
      intent: string;
      is_emergency: boolean;
      injection_detected: boolean;
      requires_approval: boolean;
      approval_request_id: string | null;
      provider_used: string;
      citations: Array<{ title: string; excerpt: string }>;
      response: string;
    }>("/ai/chat", { method: "POST", body: JSON.stringify(payload) }),
  getApprovals: () => apiFetch<import("@/types/careflow").ApprovalItem[]>("/ai/approvals"),
  decideApproval: (id: string, decision: "approved" | "rejected", notes?: string) =>
    apiFetch<import("@/types/careflow").ApprovalItem>(`/ai/approvals/${id}/decide`, {
      method: "POST",
      body: JSON.stringify({ decision, notes }),
    }),
  getKnowledgeBase: () => apiFetch<Array<Record<string, unknown>>>("/ai/knowledge-base"),
  getPlatformPlans: () => apiFetch<Array<Record<string, unknown>>>("/platform/plans"),
  getPlatformOrgs: () => apiFetch<Array<Record<string, unknown>>>("/platform/organizations"),
  getPlatformOverview: () => apiFetch<Record<string, unknown>>("/platform/overview"),
};
