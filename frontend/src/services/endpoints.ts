import { apiRequest } from './api';
import type {
  AdminUser,
  AgentConfig,
  CallListResponse,
  CallRecord,
  Customer,
  CustomerCreatePayload,
  CustomerListResponse,
  CustomerUpdatePayload,
  DashboardOverviewResponse,
  DashboardStats,
  IntegrationStatus,
  TokenResponse,
} from '@/types';

export const authService = {
  login: (email: string, password: string) =>
    apiRequest<TokenResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  me: () => apiRequest<AdminUser>('/auth/me'),
};

export const dashboardService = {
  getOverview: () => apiRequest<DashboardOverviewResponse>('/dashboard/overview'),
  getStats: () => apiRequest<DashboardStats>('/dashboard/stats'),
};

export const customerService = {
  list: (params: { search?: string; page?: number; page_size?: number }) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set('search', params.search);
    if (params.page) qs.set('page', String(params.page));
    if (params.page_size) qs.set('page_size', String(params.page_size));
    return apiRequest<CustomerListResponse>(`/customers?${qs.toString()}`);
  },
  get: (id: string) => apiRequest<Customer>(`/customers/${id}`),
  create: (payload: CustomerCreatePayload) =>
    apiRequest<Customer>('/customers', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  update: (id: string, payload: CustomerUpdatePayload) =>
    apiRequest<Customer>(`/customers/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  delete: (id: string) =>
    apiRequest<void>(`/customers/${id}`, {
      method: 'DELETE',
    }),
};

export const callService = {
  list: (params: {
    search?: string;
    status?: string;
    date_from?: string;
    date_to?: string;
    customer_id?: string;
    page?: number;
    page_size?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set('search', params.search);
    if (params.status && params.status !== 'All') qs.set('status', params.status);
    if (params.date_from) qs.set('date_from', params.date_from);
    if (params.date_to) qs.set('date_to', params.date_to);
    if (params.customer_id) qs.set('customer_id', params.customer_id);
    if (params.page) qs.set('page', String(params.page));
    if (params.page_size) qs.set('page_size', String(params.page_size));
    return apiRequest<CallListResponse>(`/calls?${qs.toString()}`);
  },
  get: (id: string) => apiRequest<CallRecord>(`/calls/${id}`),
  initiate: (
    customerId: string,
    payload: { mode?: string; mock_scenario?: string } = {}
  ) =>
    apiRequest<CallRecord>(`/calls/${customerId}/initiate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  progressMock: (
    callId: string,
    payload: { scenario?: string; auto_complete?: boolean } = {}
  ) =>
    apiRequest<CallRecord>(`/calls/${callId}/mock-progress`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  cancel: (callId: string) =>
    apiRequest<CallRecord>(`/calls/${callId}/cancel`, {
      method: 'POST',
    }),
};

export const settingsService = {
  getAgentConfig: () => apiRequest<AgentConfig>('/settings/agent'),
  updateAgentConfig: (payload: Partial<AgentConfig>) =>
    apiRequest<AgentConfig>('/settings/agent', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  getIntegrations: (verifyLyzr = false) =>
    apiRequest<IntegrationStatus>(`/settings/integrations?verify_lyzr=${verifyLyzr}`),
};

export interface AsteriskRtpStatsResponse {
  ari_ws_connected: boolean;
  active_bridges: number;
  rtp: {
    listening: boolean;
    listen_host: string;
    listen_port: number;
    echo_enabled: boolean;
    mode: string;
    lyzr_configured: boolean;
    turns_completed: number;
    lyzr_calls_made: number;
    last_transcript: string | null;
    last_ai_reply: string | null;
    packets_received: number;
    packets_sent: number;
    bytes_received: number;
    last_peer: string | null;
    last_payload_type: number | null;
  };
}

export interface LocalTestCallResponse {
  initiated: boolean;
  extension: string;
  mode: string;
  channel_id: string | null;
  status_code: number;
  detail: string;
}

export const asteriskService = {
  triggerLocalTestCall: (extension: string, mode: 'ai_voice' | 'echo' = 'ai_voice') =>
    apiRequest<LocalTestCallResponse>('/settings/asterisk/local-test-call', {
      method: 'POST',
      body: JSON.stringify({ extension, mode }),
    }),
  getRtpStats: () => apiRequest<AsteriskRtpStatsResponse>('/settings/asterisk/rtp-stats'),
};
