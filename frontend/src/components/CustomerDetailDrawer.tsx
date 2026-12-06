import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Mail, Phone, PhoneCall, ShieldAlert, ShieldCheck, X } from 'lucide-react';
import { callService } from '@/services/endpoints';
import { formatDateTime, formatDuration } from '@/lib/utils';
import { CallStatusBadge } from './StatusBadge';
import type { Customer } from '@/types';

interface CustomerDetailDrawerProps {
  customer: Customer | null;
  onClose: () => void;
  onCallClick: (customer: Customer) => void;
}

export function CustomerDetailDrawer({
  customer,
  onClose,
  onCallClick,
}: CustomerDetailDrawerProps) {
  const { data: callsData, isLoading } = useQuery({
    queryKey: ['customer-calls', customer?.id],
    queryFn: () => callService.list({ customer_id: customer!.id, page_size: 10 }),
    enabled: Boolean(customer),
  });

  if (!customer) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-sm">
      <div className="flex h-full w-full max-w-md flex-col border-l border-zinc-200 bg-white shadow-2xl dark:border-zinc-800 dark:bg-zinc-950">
        <div className="flex items-center justify-between border-b border-zinc-200 px-6 py-4 dark:border-zinc-800">
          <div>
            <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
              {customer.first_name}
            </h2>
            <p className="font-mono text-xs text-zinc-500">{customer.mobile_number}</p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-900"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-6">
          <div className="rounded-xl border border-zinc-200 bg-zinc-50/60 p-4 dark:border-zinc-800 dark:bg-zinc-900/50">
            <div className="space-y-2.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-zinc-500">
                  <Phone className="h-3.5 w-3.5" /> Mobile
                </span>
                <span className="font-mono font-medium text-zinc-900 dark:text-zinc-100">
                  {customer.mobile_number}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-zinc-500">
                  <Mail className="h-3.5 w-3.5" /> Email
                </span>
                <span className="text-zinc-800 dark:text-zinc-200">
                  {customer.email || '—'}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-zinc-500">Added</span>
                <span className="text-zinc-800 dark:text-zinc-200">
                  {formatDateTime(customer.created_at)}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-zinc-500">Consent & Eligibility</span>
                {customer.call_consent_given && !customer.dnd_status && customer.is_eligible_for_calls ? (
                  <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
                    <ShieldCheck className="h-3.5 w-3.5" /> Eligible
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-rose-600 dark:text-rose-400">
                    <ShieldAlert className="h-3.5 w-3.5" /> Blocked / No Consent
                  </span>
                )}
              </div>
            </div>

            {customer.notes && (
              <div className="mt-3 border-t border-zinc-200 pt-3 dark:border-zinc-800">
                <p className="text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                  Notes
                </p>
                <p className="mt-1 text-xs text-zinc-700 dark:text-zinc-300">
                  {customer.notes}
                </p>
              </div>
            )}
          </div>

          <div>
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                Recent Calls ({customer.total_calls})
              </h3>
            </div>
            {isLoading ? (
              <div className="space-y-2">
                {[1, 2].map((i) => (
                  <div
                    key={i}
                    className="h-16 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-900"
                  />
                ))}
              </div>
            ) : !callsData?.items.length ? (
              <p className="rounded-xl border border-dashed border-zinc-200 p-4 text-center text-xs text-zinc-500 dark:border-zinc-800">
                No calls placed to {customer.first_name} yet.
              </p>
            ) : (
              <div className="space-y-2.5">
                {callsData.items.map((call) => (
                  <Link
                    key={call.id}
                    to={`/calls/${call.id}`}
                    onClick={onClose}
                    className="block rounded-xl border border-zinc-200 p-3 transition hover:border-zinc-300 hover:bg-zinc-50 dark:border-zinc-800 dark:hover:border-zinc-700 dark:hover:bg-zinc-900"
                  >
                    <div className="flex items-center justify-between">
                      <CallStatusBadge status={call.status} />
                      <span className="font-mono text-[11px] text-zinc-500">
                        {formatDuration(call.duration_seconds)}
                      </span>
                    </div>
                    <p className="mt-1.5 line-clamp-2 text-xs text-zinc-600 dark:text-zinc-400">
                      {call.ai_summary || 'No summary generated for this call.'}
                    </p>
                    <p className="mt-1 text-[11px] text-zinc-400">
                      {formatDateTime(call.created_at)} • {call.is_mock ? 'Mock' : call.provider_name}
                    </p>
                  </Link>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="border-t border-zinc-200 p-4 dark:border-zinc-800">
          <button
            onClick={() => {
              onClose();
              onCallClick(customer);
            }}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-zinc-900 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-zinc-800 dark:bg-indigo-600 dark:hover:bg-indigo-500"
          >
            <PhoneCall className="h-4 w-4" />
            Voice Call {customer.first_name}
          </button>
        </div>
      </div>
    </div>
  );
}
