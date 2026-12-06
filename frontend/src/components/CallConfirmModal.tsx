import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2, PhoneCall, ShieldCheck, Sparkles, X } from 'lucide-react';
import { toast } from 'sonner';
import { callService, settingsService } from '@/services/endpoints';
import { ApiError } from '@/services/api';
import type { Customer } from '@/types';

interface CallConfirmModalProps {
  customer: Customer | null;
  onClose: () => void;
}

export function CallConfirmModal({ customer, onClose }: CallConfirmModalProps) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [mockScenario, setMockScenario] = useState('completed_bilingual');
  const [autoSimulate, setAutoSimulate] = useState(true);

  const { data: integrations } = useQuery({
    queryKey: ['integrations-status'],
    queryFn: () => settingsService.getIntegrations(false),
    enabled: Boolean(customer),
  });

  const liveEnabled = Boolean(
    integrations?.telephony.allow_live_calls &&
      integrations?.telephony.active_provider !== 'mock'
  );
  const [selectedMode, setSelectedMode] = useState<'mock' | 'live'>('mock');

  const initiateMutation = useMutation({
    mutationFn: async () => {
      if (!customer) throw new Error('Customer missing');
      const mode = liveEnabled && selectedMode === 'live' ? 'exotel' : 'mock';
      const initiated = await callService.initiate(customer.id, {
        mode,
        mock_scenario: mockScenario,
      });

      if (initiated.is_mock && autoSimulate) {
        return callService.progressMock(initiated.id, {
          scenario: mockScenario,
          auto_complete: true,
        });
      }
      return initiated;
    },
    onSuccess: (callRecord) => {
      queryClient.invalidateQueries({ queryKey: ['customers'] });
      queryClient.invalidateQueries({ queryKey: ['calls'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-overview'] });
      toast.success(
        callRecord.is_mock
          ? `Mock AI call ${callRecord.status.toLowerCase()} for ${customer?.first_name}`
          : `Outbound AI call initiated to ${customer?.first_name}`
      );
      onClose();
      navigate(`/calls/${callRecord.id}`);
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.detail : 'Failed to initiate call';
      toast.error(msg);
    },
  });

  if (!customer) return null;

  const isIneligible =
    !customer.is_eligible_for_calls ||
    !customer.call_consent_given ||
    customer.dnd_status;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-zinc-200 bg-white p-6 shadow-xl dark:border-zinc-800 dark:bg-zinc-950">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-950/70 dark:text-indigo-400">
              <PhoneCall className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
                Confirm Outbound AI Voice Call
              </h2>
              <p className="text-xs text-zinc-500 dark:text-zinc-400">
                The AI agent will speak directly to the customer.
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700 dark:hover:bg-zinc-900 dark:hover:text-zinc-200"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-5 rounded-xl border border-zinc-200 bg-zinc-50/80 p-4 dark:border-zinc-800 dark:bg-zinc-900/60">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
              Customer
            </span>
            <span className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
              {customer.first_name}
            </span>
          </div>
          <div className="mt-2 flex items-center justify-between">
            <span className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
              Verified Mobile Number
            </span>
            <span className="font-mono text-sm font-medium text-zinc-900 dark:text-zinc-100">
              {customer.masked_mobile_number}
            </span>
          </div>
          <div className="mt-2 flex items-center justify-between">
            <span className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
              Languages
            </span>
            <span className="text-xs font-medium text-indigo-600 dark:text-indigo-400">
              Telugu + English (Code-switching)
            </span>
          </div>
        </div>

        {isIneligible ? (
          <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800 dark:border-rose-900/70 dark:bg-rose-950/40 dark:text-rose-300">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-semibold">Customer is ineligible for outbound calling</p>
              <p className="mt-0.5">
                {customer.dnd_status
                  ? 'Number is flagged as DND (Do Not Disturb).'
                  : !customer.call_consent_given
                    ? 'Customer outbound consent is not granted.'
                    : 'Customer calling eligibility is disabled.'}
              </p>
            </div>
          </div>
        ) : (
          <div className="mt-4 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-xs text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-300">
            <ShieldCheck className="h-4 w-4 shrink-0" />
            <span>Consent verified & TRAI/DND check passed. Backend will dial saved number.</span>
          </div>
        )}

        <div className="mt-4 space-y-3">
          <div>
            <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
              Call Mode
            </label>
            <div className="mt-1.5 grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setSelectedMode('mock')}
                className={`flex items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition ${
                  selectedMode === 'mock' || !liveEnabled
                    ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:bg-indigo-950/50 dark:text-indigo-300'
                    : 'border-zinc-200 text-zinc-600 hover:bg-zinc-50 dark:border-zinc-800 dark:text-zinc-400'
                }`}
              >
                <Sparkles className="h-3.5 w-3.5" />
                Mock Simulation
              </button>
              <button
                type="button"
                disabled={!liveEnabled}
                onClick={() => setSelectedMode('live')}
                className={`flex items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition ${
                  liveEnabled && selectedMode === 'live'
                    ? 'border-emerald-500 bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300'
                    : 'border-zinc-200 text-zinc-400 opacity-60 cursor-not-allowed dark:border-zinc-800'
                }`}
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Live Telephony
              </button>
            </div>
            {!liveEnabled && (
              <p className="mt-1 text-[11px] text-zinc-500 dark:text-zinc-400">
                Live calling is disabled (<code className="font-mono">ALLOW_LIVE_CALLS=false</code>). Mock mode safely tests the full flow without spending money.
              </p>
            )}
          </div>

          {(selectedMode === 'mock' || !liveEnabled) && (
            <>
              <div>
                <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  Mock Simulation Scenario
                </label>
                <select
                  value={mockScenario}
                  onChange={(e) => setMockScenario(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
                >
                  <option value="completed_bilingual">Completed (Telugu + English Code-Switching)</option>
                  <option value="completed_english">Completed (English Conversation)</option>
                  <option value="no_answer">No Answer</option>
                  <option value="busy">Line Busy</option>
                  <option value="failed">Simulated Carrier Failure</option>
                </select>
              </div>
              <label className="flex items-center gap-2 text-xs text-zinc-600 dark:text-zinc-400">
                <input
                  type="checkbox"
                  checked={autoSimulate}
                  onChange={(e) => setAutoSimulate(e.target.checked)}
                  className="rounded border-zinc-300 text-indigo-600 focus:ring-indigo-500"
                />
                Automatically complete mock call with transcript & AI summary
              </label>
            </>
          )}
        </div>

        <div className="mt-6 flex items-center justify-end gap-2.5">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-zinc-200 px-4 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50 dark:border-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-900"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={isIneligible || initiateMutation.isPending}
            onClick={() => initiateMutation.mutate()}
            className="inline-flex items-center gap-2 rounded-lg bg-zinc-900 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-indigo-600 dark:hover:bg-indigo-500"
          >
            <PhoneCall className="h-3.5 w-3.5" />
            {initiateMutation.isPending ? 'Initiating Call...' : 'Start AI Voice Call'}
          </button>
        </div>
      </div>
    </div>
  );
}
