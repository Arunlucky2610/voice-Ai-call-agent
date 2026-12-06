import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileText,
  History,
  Mic,
  Search,
} from 'lucide-react';
import { callService } from '@/services/endpoints';
import { formatDateOnly, formatDuration, formatTimeOnly } from '@/lib/utils';
import { CallModeBadge, CallStatusBadge } from '@/components/StatusBadge';
import { EmptyState } from '@/components/EmptyState';

const STATUS_OPTIONS = [
  'All',
  'Pending',
  'Initiating',
  'Ringing',
  'In Progress',
  'Completed',
  'Failed',
  'No Answer',
  'Busy',
  'Cancelled',
];

export function CallHistoryPage() {
  const [searchInput, setSearchInput] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 15;

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setPage(1);
    }, 250);
    return () => clearTimeout(t);
  }, [searchInput]);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['calls', { debouncedSearch, statusFilter, dateFrom, dateTo, page, pageSize }],
    queryFn: () =>
      callService.list({
        search: debouncedSearch || undefined,
        status: statusFilter,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        page,
        page_size: pageSize,
      }),
    refetchInterval: 10_000,
  });

  return (
    <div className="space-y-5">
      {/* Filters Bar */}
      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-zinc-200 bg-white p-4 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zinc-400" />
          <input
            type="text"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search customer, phone, call ID, or summary..."
            className="w-full rounded-lg border border-zinc-200 bg-white py-2 pl-9 pr-3 text-xs text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
        >
          {STATUS_OPTIONS.map((opt) => (
            <option key={opt} value={opt}>
              Status: {opt}
            </option>
          ))}
        </select>

        <div className="flex items-center gap-2 text-xs text-zinc-500">
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => {
              setDateFrom(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
          />
          <span>to</span>
          <input
            type="date"
            value={dateTo}
            onChange={(e) => {
              setDateTo(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
          />
        </div>
      </div>

      {/* Table */}
      {isLoading ? (
        <div className="space-y-2">
          {[1, 2, 3, 4].map((i) => (
            <div
              key={i}
              className="h-14 animate-pulse rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900"
            />
          ))}
        </div>
      ) : isError ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-5 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
          Failed to load call history.{' '}
          <button onClick={() => refetch()} className="font-medium underline">
            Retry
          </button>
        </div>
      ) : !data?.items.length ? (
        <EmptyState
          icon={History}
          title="No matching calls found"
          description="Calls initiated from the Customers page will appear here with real status, duration, transcripts, and AI summaries."
        />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-zinc-200 bg-zinc-50/70 text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:border-zinc-800 dark:bg-zinc-900/60 dark:text-zinc-400">
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3">Date & Time</th>
                  <th className="px-4 py-3">Duration</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">AI Summary</th>
                  <th className="px-4 py-3">Artifacts</th>
                  <th className="px-4 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800/80">
                {data.items.map((call) => (
                  <tr
                    key={call.id}
                    className="transition hover:bg-zinc-50/80 dark:hover:bg-zinc-900/40"
                  >
                    <td className="px-4 py-3.5">
                      <p className="font-medium text-zinc-900 dark:text-zinc-100">
                        {call.customer?.first_name || 'Customer'}
                      </p>
                      <div className="mt-0.5 flex items-center gap-2">
                        <span className="font-mono text-[11px] text-zinc-500">
                          {call.customer?.mobile_number || '—'}
                        </span>
                        <CallModeBadge isMock={call.is_mock} provider={call.provider_name} />
                      </div>
                    </td>
                    <td className="px-4 py-3.5 whitespace-nowrap text-zinc-600 dark:text-zinc-300">
                      <p>{formatDateOnly(call.started_at || call.created_at)}</p>
                      <p className="font-mono text-[11px] text-zinc-400">
                        {formatTimeOnly(call.started_at || call.created_at)}
                      </p>
                    </td>
                    <td className="px-4 py-3.5 font-mono text-zinc-700 dark:text-zinc-300">
                      {formatDuration(call.duration_seconds)}
                    </td>
                    <td className="px-4 py-3.5">
                      <CallStatusBadge status={call.status} />
                    </td>
                    <td className="max-w-xs px-4 py-3.5">
                      <p className="line-clamp-2 text-zinc-600 dark:text-zinc-400">
                        {call.ai_summary || (
                          <span className="italic text-zinc-400">No summary available</span>
                        )}
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-1.5">
                        <span
                          title={
                            call.has_transcript ? 'Transcript available' : 'No transcript'
                          }
                          className={`inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-2 py-0.5 text-[11px] ${
                            call.has_transcript
                              ? 'border-indigo-200 bg-indigo-50 text-indigo-700 dark:border-indigo-900 dark:bg-indigo-950/50 dark:text-indigo-300'
                              : 'border-zinc-200 text-zinc-400 dark:border-zinc-800'
                          }`}
                        >
                          <FileText className="h-3 w-3" />
                          {call.has_transcript ? 'Transcript' : 'None'}
                        </span>
                        <span
                          title={
                            call.has_recording ? 'Recording available' : 'No recording'
                          }
                          className={`inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-2 py-0.5 text-[11px] ${
                            call.has_recording
                              ? 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300'
                              : 'border-zinc-200 text-zinc-400 dark:border-zinc-800'
                          }`}
                        >
                          <Mic className="h-3 w-3" />
                          {call.has_recording ? 'Audio' : 'No Audio'}
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-right">
                      <Link
                        to={`/calls/${call.id}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 px-2.5 py-1.5 text-xs font-medium text-zinc-700 transition hover:bg-zinc-100 dark:border-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-800"
                      >
                        View <ExternalLink className="h-3 w-3" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between border-t border-zinc-200 px-4 py-3 text-xs text-zinc-500 dark:border-zinc-800">
            <span>
              Page {data.page} of {data.total_pages} ({data.total} {data.total === 1 ? 'call' : 'calls'})
            </span>
            <div className="flex items-center gap-1.5">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 px-2.5 py-1 font-medium text-zinc-700 disabled:opacity-40 dark:border-zinc-800 dark:text-zinc-300"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <button
                disabled={page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 px-2.5 py-1 font-medium text-zinc-700 disabled:opacity-40 dark:border-zinc-800 dark:text-zinc-300"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
