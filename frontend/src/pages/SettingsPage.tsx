import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bot,
  CheckCircle2,
  PhoneCall,
  RefreshCw,
  Save,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { toast } from 'sonner';
import { settingsService } from '@/services/endpoints';
import { ApiError } from '@/services/api';

export function SettingsPage() {
  const queryClient = useQueryClient();

  const { data: agentConfig, isLoading: loadingAgent } = useQuery({
    queryKey: ['agent-config'],
    queryFn: settingsService.getAgentConfig,
  });

  const {
    data: integrations,
    isFetching: verifyingLyzr,
    refetch: refetchIntegrations,
  } = useQuery({
    queryKey: ['integrations-status'],
    queryFn: () => settingsService.getIntegrations(true),
  });

  const [name, setName] = useState('');
  const [businessName, setBusinessName] = useState('');
  const [callPurpose, setCallPurpose] = useState('');
  const [defaultLanguage, setDefaultLanguage] = useState('te-IN / en-IN');
  const [lyzrAgentId, setLyzrAgentId] = useState('');
  const [systemPrompt, setSystemPrompt] = useState('');

  useEffect(() => {
    if (agentConfig) {
      setName(agentConfig.name);
      setBusinessName(agentConfig.business_name);
      setCallPurpose(agentConfig.call_purpose);
      setDefaultLanguage(agentConfig.default_language);
      setLyzrAgentId(agentConfig.lyzr_agent_id || '');
      setSystemPrompt(agentConfig.system_prompt);
    }
  }, [agentConfig]);

  const saveMutation = useMutation({
    mutationFn: () =>
      settingsService.updateAgentConfig({
        name: name.trim(),
        business_name: businessName.trim(),
        call_purpose: callPurpose.trim(),
        default_language: defaultLanguage.trim(),
        lyzr_agent_id: lyzrAgentId.trim() || null,
        system_prompt: systemPrompt.trim(),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['agent-config'] });
      queryClient.invalidateQueries({ queryKey: ['integrations-status'] });
      toast.success('AI Voice Agent configuration saved');
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.detail : 'Failed to save configuration');
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    saveMutation.mutate();
  };

  return (
    <div className="space-y-6">
      {/* 12-Item Real Calling Readiness Panel */}
      {integrations?.readiness && (
        <div className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
                Real Calling Integration Readiness
              </h2>
              <p className="text-xs text-zinc-500 dark:text-zinc-400">
                Live status across Lyzr, Exotel, LiveKit SIP, Public HTTPS/WSS, and STT/TTS.
              </p>
            </div>
            <button
              type="button"
              onClick={() => refetchIntegrations()}
              disabled={verifyingLyzr}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50 dark:border-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-900"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${verifyingLyzr ? 'animate-spin' : ''}`} />
              Run Safe Health Check
            </button>
          </div>

          {integrations.readiness.blocking_reasons.length > 0 && (
            <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 text-xs text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">
              <p className="font-semibold">Why Real Outbound Calling Is Currently Blocked:</p>
              <ul className="mt-1.5 list-disc space-y-0.5 pl-4">
                {integrations.readiness.blocking_reasons.map((reason, idx) => (
                  <li key={idx}>{reason}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            {integrations.readiness.items.map((item) => {
              const badgeClass =
                item.status === 'Connected' || item.status === 'Tested'
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800'
                  : item.status === 'Configured'
                    ? 'bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:border-sky-800'
                    : item.status === 'Failed'
                      ? 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800'
                      : 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800';
              return (
                <div
                  key={item.key}
                  className="flex items-center justify-between rounded-xl border border-zinc-200 px-3 py-2.5 text-xs dark:border-zinc-800"
                >
                  <span className="font-medium text-zinc-700 dark:text-zinc-300">
                    {item.label}
                  </span>
                  <span className={`whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-medium ${badgeClass}`}>
                    {item.status}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Integration Health Cards */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Lyzr AI Integration Status */}
        <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Bot className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              <div>
                <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                  Lyzr AI Voice Integration
                </h3>
                <p className="text-xs text-zinc-500">
                  AI reasoning, multilingual conversation & summaries
                </p>
              </div>
            </div>
            <button
              onClick={() => refetchIntegrations()}
              disabled={verifyingLyzr}
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 px-2.5 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-50 dark:border-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-900"
            >
              <RefreshCw className={`h-3 w-3 ${verifyingLyzr ? 'animate-spin' : ''}`} />
              Verify
            </button>
          </div>

          <div className="mt-4 space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-zinc-500">Credentials Status</span>
              {integrations?.lyzr.configured ? (
                <span className="inline-flex items-center gap-1 font-medium text-emerald-600 dark:text-emerald-400">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Configured
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 font-medium text-amber-600 dark:text-amber-400">
                  <XCircle className="h-3.5 w-3.5" /> Missing{' '}
                  {integrations?.lyzr.missing_requirements.join(', ')}
                </span>
              )}
            </div>
            <div className="flex items-center justify-between">
              <span className="text-zinc-500">Voice API Endpoint</span>
              <span className="font-mono text-[11px] text-zinc-700 dark:text-zinc-300">
                {integrations?.lyzr.voice_base_url || 'https://voice-livekit.studio.lyzr.ai'}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-zinc-500">Inference API Endpoint</span>
              <span className="font-mono text-[11px] text-zinc-700 dark:text-zinc-300">
                {integrations?.lyzr.inference_base_url || 'https://agent-prod.studio.lyzr.ai'}
              </span>
            </div>
            {integrations?.lyzr.verification && (
              <div className="mt-2 rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-[11px] dark:border-zinc-800 dark:bg-zinc-900">
                {integrations.lyzr.verification.reachable ? (
                  <span className="text-emerald-600 dark:text-emerald-400">
                    Verified Agent: {integrations.lyzr.verification.agent_name || integrations.lyzr.verification.agent_id}
                  </span>
                ) : (
                  <span className="text-amber-600 dark:text-amber-400">
                    {integrations.lyzr.verification.error_message}
                  </span>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Indian Telephony & Compliance Status */}
        <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <div className="flex items-center gap-2.5">
            <PhoneCall className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
            <div>
              <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                Telephony Provider (India Outbound)
              </h3>
              <p className="text-xs text-zinc-500">
                Exotel Connect Voice AI + Mock safe mode
              </p>
            </div>
          </div>

          <div className="mt-4 space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-zinc-500">Active Provider</span>
              <span className="rounded-md bg-zinc-100 px-2 py-0.5 font-mono font-medium uppercase text-zinc-800 dark:bg-zinc-800 dark:text-zinc-200">
                {integrations?.telephony.active_provider || 'mock'}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-zinc-500">Live Outbound Calling</span>
              <span className="font-medium text-zinc-900 dark:text-zinc-100">
                {integrations?.telephony.allow_live_calls ? 'Enabled' : 'Disabled (Safe Mode)'}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-zinc-500">Exotel Credentials</span>
              <span className="font-medium text-zinc-900 dark:text-zinc-100">
                {integrations?.telephony.exotel_configured
                  ? `Configured (${integrations.telephony.exotel_caller_id_masked})`
                  : 'Not Configured'}
              </span>
            </div>
            <div className="flex items-center justify-between pt-1">
              <span className="flex items-center gap-1 text-zinc-500">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" /> TRAI / DND Guard
              </span>
              <span className="text-[11px] text-zinc-600 dark:text-zinc-300">
                Consent:{' '}
                {integrations?.telephony.india_compliance.require_call_consent ? 'Required' : 'Off'}{' '}
                • DND Block:{' '}
                {integrations?.telephony.india_compliance.block_dnd_numbers ? 'Active' : 'Off'}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Bilingual AI Agent Configuration Form */}
      <form
        onSubmit={handleSubmit}
        className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]"
      >
        <div className="mb-5 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
              AI Calling Behavior & Business Context
            </h2>
            <p className="text-xs text-zinc-500 dark:text-zinc-400">
              Customize business name, call purpose, and multilingual instructions without code changes.
            </p>
          </div>
          <button
            type="submit"
            disabled={saveMutation.isPending || loadingAgent}
            className="inline-flex items-center gap-2 rounded-xl bg-zinc-900 px-4 py-2 text-xs font-semibold text-white transition hover:bg-zinc-800 disabled:opacity-50 dark:bg-indigo-600 dark:hover:bg-indigo-500"
          >
            <Save className="h-3.5 w-3.5" />
            {saveMutation.isPending ? 'Saving...' : 'Save Configuration'}
          </button>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
              Agent Display Name
            </label>
            <input
              required
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
              Business Name (Spoken on Call)
            </label>
            <input
              required
              type="text"
              value={businessName}
              onChange={(e) => setBusinessName(e.target.value)}
              className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
              Default Languages
            </label>
            <input
              required
              type="text"
              value={defaultLanguage}
              onChange={(e) => setDefaultLanguage(e.target.value)}
              className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
              Lyzr Voice Agent ID (Optional Override)
            </label>
            <input
              type="text"
              value={lyzrAgentId}
              onChange={(e) => setLyzrAgentId(e.target.value)}
              placeholder="Overrides LYZR_AGENT_ID from .env if set"
              className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 font-mono text-sm text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
            />
          </div>
        </div>

        <div className="mt-4">
          <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
            Call Purpose
          </label>
          <input
            required
            type="text"
            value={callPurpose}
            onChange={(e) => setCallPurpose(e.target.value)}
            className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
          />
        </div>

        <div className="mt-4">
          <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
            AI Voice System Instructions
          </label>
          <textarea
            required
            rows={12}
            value={systemPrompt}
            onChange={(e) => setSystemPrompt(e.target.value)}
            className="mt-1 w-full rounded-xl border border-zinc-200 bg-white p-3 font-mono text-xs leading-relaxed text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
          />
        </div>
      </form>
      {/* Multilingual Speech & Verification Matrix */}
      {integrations?.audio_pipeline?.supported_languages && (
        <div className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
            Multilingual AI Voice Support Matrix
          </h3>
          <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
            Configured languages, STT/TTS pipeline providers, and real-audio verification status.
          </p>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-zinc-200 text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:border-zinc-800 whitespace-nowrap">
                  <th className="py-2 pr-4">Language</th>
                  <th className="py-2 pr-4">STT Provider/Model</th>
                  <th className="py-2 pr-4">STT Verified</th>
                  <th className="py-2 pr-4">TTS Provider/Model</th>
                  <th className="py-2 pr-4">TTS Verified</th>
                  <th className="py-2 pr-4">Real Audio Tested</th>
                  <th className="py-2 pr-4">Switching Tested</th>
                  <th className="py-2 pr-4">Final Status</th>
                  <th className="py-2">Failure Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800/80">
                {integrations.audio_pipeline.supported_languages.map((lang) => (
                  <tr key={lang.code}>
                    <td className="py-2.5 pr-4 whitespace-nowrap font-medium text-zinc-900 dark:text-zinc-100">
                      {lang.name} <span className="font-mono text-zinc-400">({lang.code})</span>
                    </td>
                    <td className="py-2.5 pr-4 text-zinc-500 dark:text-zinc-400">
                      {lang.stt_provider}
                    </td>
                    <td className="py-2.5 pr-4 whitespace-nowrap">
                      <span className={lang.stt_verified ? 'text-emerald-600' : 'text-zinc-500'}>
                        {lang.stt_verified ? 'Yes' : 'No'}
                      </span>
                    </td>
                    <td className="py-2.5 pr-4 text-zinc-500 dark:text-zinc-400">
                      {lang.tts_provider}
                    </td>
                    <td className="py-2.5 pr-4 whitespace-nowrap">
                      <span className={lang.tts_verified ? 'text-emerald-600' : 'text-zinc-500'}>
                        {lang.tts_verified ? 'Yes' : 'No'}
                      </span>
                    </td>
                    <td className="py-2.5 pr-4 whitespace-nowrap">
                      {lang.real_audio_tested ? 'Yes' : 'No'}
                    </td>
                    <td className="py-2.5 pr-4 whitespace-nowrap">
                      {lang.language_switching_tested ? 'Yes (Audio)' : 'Mock Only'}
                    </td>
                    <td className="py-2.5 pr-4 whitespace-nowrap">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          lang.verified_real_audio
                            ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                            : 'bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300'
                        }`}
                      >
                        {lang.final_status}
                      </span>
                    </td>
                    <td className="py-2.5 text-[11px] text-zinc-500 dark:text-zinc-400">
                      {lang.failure_reason}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
