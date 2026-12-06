import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  Bot,
  Clock,
  FileText,
  Mic,
  Phone,
  Play,
  Sparkles,
  Square,
  User,
} from 'lucide-react';
import { toast } from 'sonner';
import { callService } from '@/services/endpoints';
import { ApiError } from '@/services/api';
import { formatDateTime, formatDuration } from '@/lib/utils';
import { CallModeBadge, CallStatusBadge } from '@/components/StatusBadge';

const TERMINAL_STATUSES = new Set([
  'Completed',
  'Failed',
  'No Answer',
  'Busy',
  'Cancelled',
]);

export function CallDetailPage() {
  const { callId } = useParams<{ callId: string }>();
  const queryClient = useQueryClient();

  const { data: call, isLoading, isError } = useQuery({
    queryKey: ['call-detail', callId],
    queryFn: () => callService.get(callId!),
    enabled: Boolean(callId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && !TERMINAL_STATUSES.has(status) ? 4000 : false;
    },
  });

  const progressMutation = useMutation({
    mutationFn: (autoComplete: boolean) =>
      callService.progressMock(callId!, { auto_complete: autoComplete }),
    onSuccess: (updated) => {
      queryClient.setQueryData(['call-detail', callId], updated);
      queryClient.invalidateQueries({ queryKey: ['calls'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-overview'] });
      toast.success(`Mock call updated to: ${updated.status}`);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.detail : 'Failed to advance simulation');
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => callService.cancel(callId!),
    onSuccess: (updated) => {
      queryClient.setQueryData(['call-detail', callId], updated);
      queryClient.invalidateQueries({ queryKey: ['calls'] });
      toast.success('Call cancelled');
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.detail : 'Unable to cancel call');
    },
  });

  if (isLoading) {
    return (
      <div className="space-y-4">
        <div className="h-24 animate-pulse rounded-2xl bg-white dark:bg-zinc-900" />
        <div className="h-64 animate-pulse rounded-2xl bg-white dark:bg-zinc-900" />
      </div>
    );
  }

  if (isError || !call) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
        Call record not found.{' '}
        <Link to="/calls" className="font-medium underline">
          Back to Call History
        </Link>
      </div>
    );
  }

  const isActive = !TERMINAL_STATUSES.has(call.status);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/calls"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Call History
        </Link>

        <div className="flex flex-wrap items-center gap-2">
          {call.is_mock && isActive && (
            <>
              <button
                onClick={() => progressMutation.mutate(false)}
                disabled={progressMutation.isPending}
                className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 dark:border-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300"
              >
                <Play className="h-3.5 w-3.5" /> Next Lifecycle Step
              </button>
              <button
                onClick={() => progressMutation.mutate(true)}
                disabled={progressMutation.isPending}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
              >
                <Sparkles className="h-3.5 w-3.5" /> Complete Mock Call
              </button>
            </>
          )}
          {isActive && (
            <button
              onClick={() => cancelMutation.mutate()}
              disabled={cancelMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300"
            >
              <Square className="h-3.5 w-3.5" /> Cancel Call
            </button>
          )}
        </div>
      </div>

      {/* Top Overview Cards */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Customer Info */}
        <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-500">
            <User className="h-3.5 w-3.5" /> Customer Information
          </div>
          <p className="mt-3 text-lg font-semibold text-zinc-900 dark:text-zinc-100">
            {call.customer?.first_name || 'Customer'}
          </p>
          <p className="mt-1 flex items-center gap-1.5 font-mono text-xs text-zinc-600 dark:text-zinc-300">
            <Phone className="h-3.5 w-3.5 text-zinc-400" />
            {call.customer?.mobile_number || '—'}
          </p>
          {call.customer?.email && (
            <p className="mt-1 text-xs text-zinc-500">{call.customer.email}</p>
          )}
        </div>

        {/* Call Metadata */}
        <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113] lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <CallStatusBadge status={call.status} />
              <CallModeBadge isMock={call.is_mock} provider={call.provider_name} />
            </div>
            <span className="font-mono text-[11px] text-zinc-400">
              ID: {call.provider_call_id || call.id}
            </span>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-4 text-xs sm:grid-cols-4">
            <div>
              <p className="text-zinc-500">Started At</p>
              <p className="mt-0.5 font-medium text-zinc-900 dark:text-zinc-100">
                {formatDateTime(call.started_at || call.created_at)}
              </p>
            </div>
            <div>
              <p className="text-zinc-500">Ended At</p>
              <p className="mt-0.5 font-medium text-zinc-900 dark:text-zinc-100">
                {formatDateTime(call.ended_at)}
              </p>
            </div>
            <div>
              <p className="text-zinc-500">Duration</p>
              <p className="mt-0.5 flex items-center gap-1 font-mono font-medium text-zinc-900 dark:text-zinc-100">
                <Clock className="h-3.5 w-3.5 text-zinc-400" />
                {formatDuration(call.duration_seconds)}
              </p>
            </div>
            <div>
              <p className="text-zinc-500">Call Outcome</p>
              <p className="mt-0.5 font-medium text-zinc-900 dark:text-zinc-100">
                {call.call_outcome || '—'}
              </p>
            </div>
          </div>

          {call.error_message && (
            <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
              {call.error_message}
            </div>
          )}
        </div>
      </div>

      {/* AI Summary & Recording */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-500">
            <Bot className="h-4 w-4 text-indigo-500" /> AI-Generated Summary
          </div>
          <div className="mt-3 text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">
            {call.ai_summary ? (
              <p>{call.ai_summary}</p>
            ) : (
              <p className="text-xs italic text-zinc-400">
                No AI summary has been recorded for this call yet.
              </p>
            )}
          </div>
        </div>

        <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-500">
            <Mic className="h-4 w-4 text-emerald-500" /> Call Recording
          </div>
          <div className="mt-3">
            {call.recording_url ? (
              <div className="space-y-2">
                <audio controls className="w-full" src={call.recording_url}>
                  Your browser does not support the audio element.
                </audio>
                <p className="truncate font-mono text-[11px] text-zinc-400">
                  {call.recording_url}
                </p>
              </div>
            ) : (
              <p className="rounded-xl border border-dashed border-zinc-200 p-4 text-xs text-zinc-500 dark:border-zinc-800">
                {call.is_mock
                  ? 'Mock simulation calls do not produce real telephony audio recordings.'
                  : 'No authorized recording URL was returned for this call.'}
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Full Conversation Transcript */}
      <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-500">
            <FileText className="h-4 w-4 text-sky-500" /> Conversation Transcript (Telugu & English)
          </div>
        </div>

        {call.transcript ? (
          <div className="mt-4 space-y-2.5 rounded-xl border border-zinc-200 bg-zinc-50/70 p-4 dark:border-zinc-800 dark:bg-zinc-900/50">
            {call.transcript.split('\n').map((line, idx) => {
              const isAI = line.startsWith('AI Assistant:');
              const isMockHeader = line.startsWith('[MOCK');
              if (isMockHeader) {
                return (
                  <p
                    key={idx}
                    className="text-[11px] font-semibold uppercase tracking-wider text-amber-600 dark:text-amber-400"
                  >
                    {line}
                  </p>
                );
              }
              return (
                <div
                  key={idx}
                  className={`rounded-lg px-3 py-2 text-sm leading-relaxed ${
                    isAI
                      ? 'border border-indigo-200/80 bg-indigo-50/70 text-zinc-900 dark:border-indigo-900/60 dark:bg-indigo-950/30 dark:text-zinc-100'
                      : 'border border-zinc-200 bg-white text-zinc-800 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-200'
                  }`}
                >
                  {line}
                </div>
              );
            })}
          </div>
        ) : (
          <p className="mt-3 rounded-xl border border-dashed border-zinc-200 p-6 text-center text-xs text-zinc-500 dark:border-zinc-800">
            No conversation transcript recorded for this call.
          </p>
        )}
      </div>
    </div>
  );
}
