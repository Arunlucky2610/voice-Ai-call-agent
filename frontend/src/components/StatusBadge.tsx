import { cn } from '@/lib/utils';
import type { CallStatus } from '@/types';

const STATUS_STYLES: Record<string, string> = {
  Pending: 'bg-zinc-100 text-zinc-700 border-zinc-200 dark:bg-zinc-800/80 dark:text-zinc-300 dark:border-zinc-700',
  Initiating: 'bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:border-sky-800',
  Ringing: 'bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-950/60 dark:text-indigo-300 dark:border-indigo-800',
  'In Progress': 'bg-violet-50 text-violet-700 border-violet-200 dark:bg-violet-950/60 dark:text-violet-300 dark:border-violet-800',
  Completed: 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800',
  Failed: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800',
  'No Answer': 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800',
  Busy: 'bg-orange-50 text-orange-700 border-orange-200 dark:bg-orange-950/60 dark:text-orange-300 dark:border-orange-800',
  Cancelled: 'bg-zinc-100 text-zinc-600 border-zinc-200 dark:bg-zinc-800/60 dark:text-zinc-400 dark:border-zinc-700',
};

const DOT_STYLES: Record<string, string> = {
  Pending: 'bg-zinc-400',
  Initiating: 'bg-sky-500 animate-pulse',
  Ringing: 'bg-indigo-500 animate-pulse',
  'In Progress': 'bg-violet-500 animate-ping',
  Completed: 'bg-emerald-500',
  Failed: 'bg-rose-500',
  'No Answer': 'bg-amber-500',
  Busy: 'bg-orange-500',
  Cancelled: 'bg-zinc-400',
};

export function CallStatusBadge({ status }: { status: CallStatus | string | null | undefined }) {
  if (!status) {
    return <span className="text-xs text-zinc-400">No calls yet</span>;
  }
  const style = STATUS_STYLES[status] || STATUS_STYLES.Pending;
  const dot = DOT_STYLES[status] || 'bg-zinc-400';

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium',
        style
      )}
    >
      <span className={cn('h-1.5 w-1.5 rounded-full', dot)} />
      {status}
    </span>
  );
}

export function CallModeBadge({ isMock, provider }: { isMock: boolean; provider?: string }) {
  if (isMock) {
    return (
      <span className="inline-flex items-center whitespace-nowrap rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700 dark:border-amber-800/80 dark:bg-amber-950/50 dark:text-amber-300">
        Mock Simulation
      </span>
    );
  }
  return (
    <span className="inline-flex items-center whitespace-nowrap rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:border-emerald-800/80 dark:bg-emerald-950/50 dark:text-emerald-300">
      Live • {provider || 'Telephony'}
    </span>
  );
}
