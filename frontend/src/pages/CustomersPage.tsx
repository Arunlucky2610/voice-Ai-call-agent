import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  Pencil,
  PhoneCall,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Users,
} from 'lucide-react';
import { toast } from 'sonner';
import { customerService } from '@/services/endpoints';
import { ApiError } from '@/services/api';
import { formatDateOnly, formatDateTime } from '@/lib/utils';
import { CallStatusBadge } from '@/components/StatusBadge';
import { EmptyState } from '@/components/EmptyState';
import { CustomerFormModal } from '@/components/CustomerFormModal';
import { DeleteConfirmModal } from '@/components/DeleteConfirmModal';
import { CustomerDetailDrawer } from '@/components/CustomerDetailDrawer';
import { CallConfirmModal } from '@/components/CallConfirmModal';
import type { Customer, CustomerCreatePayload } from '@/types';

export function CustomersPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();

  const [searchInput, setSearchInput] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 10;

  const [formOpen, setFormOpen] = useState(false);
  const [editingCustomer, setEditingCustomer] = useState<Customer | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [deletingCustomer, setDeletingCustomer] = useState<Customer | null>(null);
  const [viewingCustomer, setViewingCustomer] = useState<Customer | null>(null);
  const [callCustomer, setCallCustomer] = useState<Customer | null>(null);

  useEffect(() => {
    if (searchParams.get('add') === '1') {
      setEditingCustomer(null);
      setFormError(null);
      setFormOpen(true);
      searchParams.delete('add');
      setSearchParams(searchParams, { replace: true });
    }
  }, [searchParams, setSearchParams]);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setPage(1);
    }, 250);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['customers', { search: debouncedSearch, page, pageSize }],
    queryFn: () =>
      customerService.list({
        search: debouncedSearch || undefined,
        page,
        page_size: pageSize,
      }),
  });

  const createMutation = useMutation({
    mutationFn: (payload: CustomerCreatePayload) => customerService.create(payload),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['customers'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-overview'] });
      toast.success(`Added customer ${created.first_name}`);
      setFormOpen(false);
      setFormError(null);
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.detail : 'Failed to create customer';
      setFormError(msg);
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: CustomerCreatePayload }) =>
      customerService.update(id, payload),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ['customers'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-overview'] });
      toast.success(`Updated customer ${updated.first_name}`);
      setFormOpen(false);
      setEditingCustomer(null);
      setFormError(null);
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.detail : 'Failed to update customer';
      setFormError(msg);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => customerService.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['customers'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-overview'] });
      toast.success(`Deleted ${deletingCustomer?.first_name}`);
      setDeletingCustomer(null);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.detail : 'Failed to delete customer');
    },
  });

  const handleFormSubmit = (payload: CustomerCreatePayload) => {
    setFormError(null);
    if (editingCustomer) {
      updateMutation.mutate({ id: editingCustomer.id, payload });
    } else {
      createMutation.mutate(payload);
    }
  };

  return (
    <div className="space-y-5">
      {/* Header & Controls */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 sm:max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zinc-400" />
          <input
            type="text"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search by name or mobile..."
            className="w-full rounded-xl border border-zinc-200 bg-white py-2 pl-9 pr-3 text-xs text-zinc-900 outline-none focus:border-indigo-500 dark:border-zinc-800 dark:bg-[#111113] dark:text-zinc-100"
          />
        </div>

        <button
          onClick={() => {
            setEditingCustomer(null);
            setFormError(null);
            setFormOpen(true);
          }}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-zinc-900 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-zinc-800 dark:bg-indigo-600 dark:hover:bg-indigo-500"
        >
          <Plus className="h-4 w-4" /> Add Customer
        </button>
      </div>

      {/* Customer Table */}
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
          Could not load customers.{' '}
          <button onClick={() => refetch()} className="font-medium underline">
            Try again
          </button>
        </div>
      ) : !data?.items.length ? (
        <EmptyState
          icon={Users}
          title={debouncedSearch ? 'No matching customers' : 'No customers in database yet'}
          description={
            debouncedSearch
              ? 'Try searching with a different first name or phone number.'
              : 'Add a customer with their first name and mobile number to initiate AI voice calls.'
          }
          action={
            !debouncedSearch && (
              <button
                onClick={() => {
                  setEditingCustomer(null);
                  setFormError(null);
                  setFormOpen(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-white dark:bg-indigo-600"
              >
                <Plus className="h-3.5 w-3.5" /> Add First Customer
              </button>
            )
          }
        />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-zinc-200 bg-zinc-50/70 text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:border-zinc-800 dark:bg-zinc-900/60 dark:text-zinc-400 whitespace-nowrap">
                  <th className="px-4 py-3">Customer Name</th>
                  <th className="px-4 py-3">Mobile Number</th>
                  <th className="px-4 py-3">Date Added</th>
                  <th className="px-4 py-3">Last Call</th>
                  <th className="px-4 py-3">Calls</th>
                  <th className="px-4 py-3">Call Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800/80">
                {data.items.map((customer) => {
                  const eligible =
                    customer.is_eligible_for_calls &&
                    customer.call_consent_given &&
                    !customer.dnd_status;
                  return (
                    <tr
                      key={customer.id}
                      className="transition hover:bg-zinc-50/80 dark:hover:bg-zinc-900/40"
                    >
                      <td className="px-4 py-3.5">
                        <div className="flex items-center gap-2.5">
                          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-zinc-100 text-xs font-semibold text-zinc-700 dark:bg-zinc-800 dark:text-zinc-200">
                            {customer.first_name.charAt(0).toUpperCase()}
                          </div>
                          <div>
                            <p className="font-medium text-zinc-900 dark:text-zinc-100">
                              {customer.first_name}
                            </p>
                            <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-zinc-500">
                              {eligible ? (
                                <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
                                  <ShieldCheck className="h-3 w-3" /> Consent OK
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-rose-600 dark:text-rose-400">
                                  <ShieldAlert className="h-3 w-3" />
                                  {customer.dnd_status ? 'DND' : 'No Consent'}
                                </span>
                              )}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap font-mono text-zinc-700 dark:text-zinc-300">
                        {customer.mobile_number}
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap text-zinc-500">
                        {formatDateOnly(customer.created_at)}
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap text-zinc-500">
                        {formatDateTime(customer.last_call_at)}
                      </td>
                      <td className="px-4 py-3.5 font-mono font-medium text-zinc-900 dark:text-zinc-100">
                        {customer.total_calls}
                      </td>
                      <td className="px-4 py-3.5">
                        <CallStatusBadge status={customer.last_call_status} />
                      </td>
                      <td className="px-4 py-3.5">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            onClick={() => setCallCustomer(customer)}
                            className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-500"
                          >
                            <PhoneCall className="h-3.5 w-3.5" />
                            Voice Call
                          </button>
                          <button
                            onClick={() => setViewingCustomer(customer)}
                            title="View Customer"
                            className="rounded-lg border border-zinc-200 p-1.5 text-zinc-500 transition hover:bg-zinc-100 hover:text-zinc-900 dark:border-zinc-800 dark:hover:bg-zinc-800 dark:hover:text-zinc-100"
                          >
                            <Eye className="h-3.5 w-3.5" />
                          </button>
                          <button
                            onClick={() => {
                              setEditingCustomer(customer);
                              setFormError(null);
                              setFormOpen(true);
                            }}
                            title="Edit Customer"
                            className="rounded-lg border border-zinc-200 p-1.5 text-zinc-500 transition hover:bg-zinc-100 hover:text-zinc-900 dark:border-zinc-800 dark:hover:bg-zinc-800 dark:hover:text-zinc-100"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                          <button
                            onClick={() => setDeletingCustomer(customer)}
                            title="Delete Customer"
                            className="rounded-lg border border-zinc-200 p-1.5 text-rose-500 transition hover:bg-rose-50 dark:border-zinc-800 dark:hover:bg-rose-950/50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between border-t border-zinc-200 px-4 py-3 text-xs text-zinc-500 dark:border-zinc-800">
            <span>
              Showing page {data.page} of {data.total_pages} ({data.total} total)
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

      <CustomerFormModal
        open={formOpen}
        initialCustomer={editingCustomer}
        isSubmitting={createMutation.isPending || updateMutation.isPending}
        errorMessage={formError}
        onClose={() => {
          setFormOpen(false);
          setEditingCustomer(null);
          setFormError(null);
        }}
        onSubmit={handleFormSubmit}
      />

      <DeleteConfirmModal
        customer={deletingCustomer}
        isDeleting={deleteMutation.isPending}
        onClose={() => setDeletingCustomer(null)}
        onConfirm={() => deletingCustomer && deleteMutation.mutate(deletingCustomer.id)}
      />

      <CustomerDetailDrawer
        customer={viewingCustomer}
        onClose={() => setViewingCustomer(null)}
        onCallClick={(c) => setCallCustomer(c)}
      />

      <CallConfirmModal customer={callCustomer} onClose={() => setCallCustomer(null)} />
    </div>
  );
}
