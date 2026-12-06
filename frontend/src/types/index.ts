export type CallStatus =
  | 'Pending'
  | 'Initiating'
  | 'Ringing'
  | 'In Progress'
  | 'Completed'
  | 'Failed'
  | 'No Answer'
  | 'Busy'
  | 'Cancelled';

export interface AdminUser {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_superuser: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: AdminUser;
}

export interface Customer {
  id: string;
  first_name: string;
  mobile_number: string;
  masked_mobile_number: string;
  email: string | null;
  notes: string | null;
  preferred_language: string | null;
  call_consent_given: boolean;
  consent_updated_at: string | null;
  dnd_status: boolean;
  is_eligible_for_calls: boolean;
  created_at: string;
  updated_at: string;
  total_calls: number;
  last_call_at: string | null;
  last_call_status: CallStatus | null;
}

export interface CustomerListResponse {
  items: Customer[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface CustomerCreatePayload {
  first_name: string;
  mobile_number: string;
  email?: string;
  notes?: string;
  preferred_language?: string;
  call_consent_given: boolean;
  dnd_status: boolean;
  is_eligible_for_calls: boolean;
}

export interface CustomerUpdatePayload extends Partial<CustomerCreatePayload> {}

export interface CallCustomerSummary {
  id: string;
  first_name: string;
  mobile_number: string;
  masked_mobile_number: string;
  email: string | null;
}

export interface CallRecord {
  id: string;
  customer_id: string;
  customer: CallCustomerSummary | null;
  agent_config_id: string | null;
  provider_name: string;
  provider_call_id: string | null;
  is_mock: boolean;
  status: CallStatus;
  started_at: string | null;
  ended_at: string | null;
  duration_seconds: number | null;
  recording_url: string | null;
  transcript: string | null;
  ai_summary: string | null;
  call_outcome: string | null;
  error_message: string | null;
  metadata_json: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
  has_transcript: boolean;
  has_recording: boolean;
}

export interface CallListResponse {
  items: CallRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface StatusCount {
  status: string;
  count: number;
}

export interface DailyCallPoint {
  date: string;
  total: number;
  completed: number;
  failed: number;
}

export interface DashboardStats {
  total_customers: number;
  eligible_customers: number;
  total_calls: number;
  successful_calls: number;
  failed_calls: number;
  active_calls: number;
  total_duration_seconds: number;
  mock_calls_count: number;
  live_calls_count: number;
  status_breakdown: StatusCount[];
  daily_activity: DailyCallPoint[];
  telephony_mode: string;
  allow_live_calls: boolean;
  lyzr_configured: boolean;
  exotel_configured: boolean;
}

export interface DashboardOverviewResponse {
  stats: DashboardStats;
  recent_calls: CallRecord[];
  recent_customers: Customer[];
}

export interface AgentConfig {
  id: string;
  name: string;
  business_name: string;
  call_purpose: string;
  system_prompt: string;
  default_language: string;
  lyzr_agent_id: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface IntegrationStatus {
  telephony: {
    active_provider: string;
    allow_live_calls: boolean;
    exotel_configured: boolean;
    exotel_subdomain: string;
    exotel_caller_id_masked: string | null;
    livekit_sip_configured?: boolean;
    asterisk_configured?: boolean;
    india_compliance: {
      require_call_consent: boolean;
      block_dnd_numbers: boolean;
      rate_limit_per_minute: number;
      cooldown_seconds: number;
    };
  };
  lyzr: {
    configured: boolean;
    agent_id: string | null;
    voice_base_url: string;
    inference_base_url: string;
    verification: {
      configured: boolean;
      reachable: boolean;
      agent_id: string | null;
      agent_name: string | null;
      error_message: string | null;
    } | null;
    missing_requirements: string[];
  };
  audio_pipeline?: {
    recommended_architecture: string;
    fallback_architecture: string;
    default_language_mode: string;
    stt_provider: string;
    tts_provider: string;
    supported_languages: Array<{
      code: string;
      name: string;
      native_name: string;
      stt_provider: string;
      stt_verified: boolean;
      tts_provider: string;
      tts_verified: boolean;
      mock_tested: boolean;
      real_audio_tested: boolean;
      language_switching_tested: boolean;
      verified_real_audio: boolean;
      final_status: string;
      failure_reason: string;
    }>;
    livekit_sip_ready: boolean;
    exotel_ws_ready: boolean;
  };
  readiness?: {
    overall_status: string;
    real_calling_ready: boolean;
    blocking_reasons: string[];
    items: Array<{
      key: string;
      label: string;
      status: string;
    }>;
  };
}
