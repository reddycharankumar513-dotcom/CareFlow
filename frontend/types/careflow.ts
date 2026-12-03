export interface MembershipSummary {
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  organization_type: string;
  role_key: string;
  role_name: string;
  branch_id?: string | null;
  is_default: boolean;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  phone?: string | null;
  is_super_admin: boolean;
  mfa_enabled: boolean;
  preferred_language: "en" | "te" | "hi";
  memberships: MembershipSummary[];
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface DashboardKPIs {
  total_patients: number;
  todays_appointments: number;
  current_admissions: number;
  available_beds: number;
  total_beds: number;
  icu_occupancy_percent: number;
  emergency_cases: number;
  total_billed_inr: number;
  total_collected_inr: number;
  pending_bills_inr: number;
  inventory_alerts: number;
}

export interface BedItem {
  id: string;
  ward_id: string;
  bed_number: string;
  bed_type: string;
  status: string;
  has_oxygen: boolean;
  has_ventilator: boolean;
}

export interface PatientItem {
  id: string;
  mrn: string;
  qr_code_token: string;
  full_name: string;
  gender?: string;
  blood_group?: string;
  phone?: string;
  is_temporary_emergency: boolean;
}

export interface DoctorItem {
  id: string;
  full_name: string;
  registration_no: string;
  specialization: string;
  consultation_fee_inr: number;
  is_icu_specialist: boolean;
}

export interface ApprovalItem {
  id: string;
  request_type: string;
  target_resource: string;
  required_role_key: string;
  reason?: string;
  status: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface AgentRoleCard {
  agent_key: string;
  title: string;
  responsibility: string;
  available_tools: string[];
  actions_requiring_approval: string[];
  prohibited_actions: string[];
}
