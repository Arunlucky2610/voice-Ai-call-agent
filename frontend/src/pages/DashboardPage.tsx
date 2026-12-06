import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Clock,
  PhoneCall,
  PhoneMissed,
  Plus,
  Settings,
  Users,
} from 'lucide-react';
import { dashboardService } from '@/services/endpoints';
import { formatDateTime, formatDuration } from '@/lib/utils';
import { CallModeBadge, CallStatusBadge } from '@/components/StatusBadge';
import { EmptyState } from '@/components/EmptyState';
import { CallConfirmModal } from '@/components/CallConfirmModal';
import { ContactsCallingWorkspace } from '@/components/ContactsCallingWorkspace';
import type { Customer } from '@/types';

export function DashboardPage() {
  const [callTarget, setCallTarget] = useState<Customer | null>(null);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['dashboard-overview'],
    queryFn: dashboardService.getOverview,
    refetchInterval: 15_000,
  });

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {[1, 2, 3, 4, 5].map((i) => (
            <div
              key={i}
              className="h-28 animate-pulse rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900"
            />
          ))}
        </div>
        <div className="h-64 animate-pulse rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900" />
      </div>
    );
  }

  if (isError || !data) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
        Failed to load dashboard metrics from the backend.{' '}
        <button onClick={() => refetch()} className="underline font-medium">
          Retry
        </button>
      </div>
    );
  }

  const { stats, recent_calls, recent_customers } = data;
  const maxDaily = Math.max(1, ...stats.daily_activity.map((d) => d.total));

  const statCards = [
    {
      label: 'Total Customers',
      value: stats.total_customers,
      sub: `${stats.eligible_customers} eligible for calls`,
      icon: Users,
      accent: 'text-indigo-600 dark:text-indigo-400',
    },
    {
      label: 'Total Calls',
      value: stats.total_calls,
      sub: `${stats.mock_calls_count} mock • ${stats.live_calls_count} live`,
      icon: PhoneCall,
      accent: 'text-zinc-700 dark:text-zinc-300',
    },
    {
      label: 'Successful Calls',
      value: stats.successful_calls,
      sub:
        stats.total_calls > 0
          ? `${Math.round((stats.successful_calls / stats.total_calls) * 100)}% completion rate`
          : 'No completed calls yet',
      icon: CheckCircle2,
      accent: 'text-emerald-600 dark:text-emerald-400',
    },
    {
      label: 'Failed / Missed',
      value: stats.failed_calls,
      sub: `${stats.active_calls} currently active`,
      icon: PhoneMissed,
      accent: 'text-rose-600 dark:text-rose-400',
    },
    {
      label: 'Total Call Duration',
      value: formatDuration(stats.total_duration_seconds),
      sub: 'Cumulative talk time',
      icon: Clock,
      accent: 'text-sky-600 dark:text-sky-400',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Quick Actions Banner */}
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113] sm:flex-row sm:items-center">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
            AI Outbound Voice Operations
          </h2>
          <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
            Place bilingual Telugu & English outbound AI voice calls directly to verified customers.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/customers?add=1"
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-zinc-800 dark:bg-indigo-600 dark:hover:bg-indigo-500"
          >
            <Plus className="h-3.5 w-3.5" /> Add Customer
          </Link>
          <Link
            to="/calls"
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3.5 py-2 text-xs font-medium text-zinc-700 transition hover:bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
          >
            Call History
          </Link>
          <Link
            to="/settings"
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3.5 py-2 text-xs font-medium text-zinc-700 transition hover:bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
          >
            <Settings className="h-3.5 w-3.5" /> Agent Setup
          </Link>
        </div>
      </div>

      {/* Contacts & AI Voice Calling Workspace */}
      <ContactsCallingWorkspace />

      {/* Stats Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {statCards.map((card) => (
          <div
            key={card.label}
            className="rounded-xl border border-zinc-200 bg-white p-4 shadow-subtle transition hover:border-zinc-300 dark:border-zinc-800 dark:bg-[#111113] dark:hover:border-zinc-700"
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
                {card.label}
              </span>
              <card.icon className={`h-4 w-4 ${card.accent}`} />
            </div>
            <p className="mt-2.5 text-2xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-100">
              {card.value}
            </p>
            <p className="mt-1 text-[11px] text-zinc-500 dark:text-zinc-400">{card.sub}</p>
          </div>
        ))}
      </div>

      {/* Activity Overview + Status Breakdown */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113] lg:col-span-2">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                Call Activity (Last 7 Days)
              </h3>
              <p className="text-xs text-zinc-500 dark:text-zinc-400">
                Real database call volume across completed and failed calls
              </p>
            </div>
            <Activity className="h-4 w-4 text-zinc-400" />
          </div>

          <div className="mt-6 flex h-44 items-end gap-3">
            {stats.daily_activity.map((point) => {
              const totalHeight = Math.max(4, Math.round((point.total / maxDaily) * 100));
              const compHeight =
                point.total > 0 ? Math.round((point.completed / point.total) * totalHeight) : 0;
              return (
                <div key={point.date} className="flex flex-1 flex-col items-center gap-2">
                  <div className="flex h-36 w-full max-w-[38px] flex-col justify-end rounded-lg bg-zinc-100 p-1 dark:bg-zinc-900">
                    {point.total > 0 && (
                      <div
                        className="flex w-full flex-col justify-end overflow-hidden rounded-md bg-indigo-500/80 transition-all"
                        style={{ height: `${totalHeight}%` }}
                        title={`${point.date}: ${point.total} total, ${point.completed} completed, ${point.failed} failed`}
                      >
                        {compHeight > 0 && (
                          <div
                            className="w-full bg-emerald-500"
                            style={{ height: `${Math.round((compHeight / totalHeight) * 100)}%` }}
                          />
                        )}
                      </div>
                    )}
                  </div>
                  <div className="text-center">
                    <p className="font-mono text-[11px] font-medium text-zinc-700 dark:text-zinc-300">
                      {point.total}
                    </p>
                    <p className="text-[10px] text-zinc-400">{point.date.slice(5)}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
            Call Status Breakdown
          </h3>
          <p className="text-xs text-zinc-500 dark:text-zinc-400">
            Distribution across all recorded calls
          </p>

          <div className="mt-4 space-y-2.5">
            {stats.status_breakdown.length === 0 ? (
              <p className="py-8 text-center text-xs text-zinc-500">
                No call activity recorded yet.
              </p>
            ) : (
              stats.status_breakdown.map((item) => (
                <div
                  key={item.status}
                  className="flex items-center justify-between rounded-lg border border-zinc-100 px-3 py-2 dark:border-zinc-800/80"
                >
                  <CallStatusBadge status={item.status} />
                  <span className="font-mono text-xs font-semibold text-zinc-900 dark:text-zinc-100">
                    {item.count}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Recent Calls & Recent Customers */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Recent Calls */}
        <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
              Recent Calls
            </h3>
            <Link
              to="/calls"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
            >
              View all <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          {recent_calls.length === 0 ? (
            <EmptyState
              icon={PhoneCall}
              title="No calls recorded yet"
              description="Add a customer and click Voice Call to initiate a mock or live outbound AI voice call."
            />
          ) : (
            <div className="space-y-2.5">
              {recent_calls.map((call) => (
                <Link
                  key={call.id}
                  to={`/calls/${call.id}`}
                  className="flex items-center justify-between rounded-xl border border-zinc-200 p-3 transition hover:border-zinc-300 hover:bg-zinc-50 dark:border-zinc-800 dark:hover:border-zinc-700 dark:hover:bg-zinc-900"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <p className="truncate text-sm font-medium text-zinc-900 dark:text-zinc-100">
                        {call.customer?.first_name || 'Customer'}
                      </p>
                      <CallModeBadge isMock={call.is_mock} provider={call.provider_name} />
                    </div>
                    <p className="mt-0.5 text-[11px] text-zinc-500">
                      {formatDateTime(call.created_at)} • {formatDuration(call.duration_seconds)}
                    </p>
                  </div>
                  <CallStatusBadge status={call.status} />
                </Link>
              ))}
            </div>
          )}
        </div>

        {/* Recent Customers */}
        <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
              Recent Customers
            </h3>
            <Link
              to="/customers"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
            >
              Manage all <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          {recent_customers.length === 0 ? (
            <EmptyState
              icon={Users}
              title="No customers added yet"
              description="Create your first customer record with their Indian or international mobile number."
              action={
                <Link
                  to="/customers?add=1"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white dark:bg-indigo-600"
                >
                  <Plus className="h-3.5 w-3.5" /> Add Customer
                </Link>
              }
            />
          ) : (
            <div className="space-y-2.5">
              {recent_customers.map((c) => (
                <div
                  key={c.id}
                  className="flex items-center justify-between rounded-xl border border-zinc-200 p-3 dark:border-zinc-800"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-zinc-900 dark:text-zinc-100">
                      {c.first_name}
                    </p>
                    <p className="font-mono text-xs text-zinc-500">{c.mobile_number}</p>
                  </div>
                  <button
                    onClick={() => setCallTarget(c)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100 dark:bg-indigo-950/60 dark:text-indigo-300 dark:hover:bg-indigo-950"
                  >
                    <PhoneCall className="h-3.5 w-3.5" />
                    Voice Call
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <CallConfirmModal customer={callTarget} onClose={() => setCallTarget(null)} />
    </div>
  );
}
