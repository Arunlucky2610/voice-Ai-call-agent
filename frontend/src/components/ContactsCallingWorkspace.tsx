import React, { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Bot,
  CheckCircle2,
  Loader2,
  Mic,
  PhoneCall,
  PhoneOff,
  Plus,
  Radio,
  Sparkles,
  Trash2,
  UserPlus,
  X,
} from 'lucide-react';
import { toast } from 'sonner';
import { asteriskService, customerService } from '@/services/endpoints';

export type DirectoryCallStatus = 'Ready' | 'Ringing' | 'In Progress' | 'Completed';

export interface DirectoryContact {
  id: string;
  fullName: string;
  number: string;
  notes: string;
  callStatus: DirectoryCallStatus;
  lastAiSummary: string;
}

const STORAGE_KEY = 'voicepulse_contacts_directory_v1';

const DEFAULT_DEMO_CONTACTS: DirectoryContact[] = [
  {
    id: 'demo-softphone-1002',
    fullName: 'Demo Softphone',
    number: '1002',
    notes: 'Live AI Voice Test',
    callStatus: 'Ready',
    lastAiSummary: '',
  },
];

function loadContacts(): DirectoryContact[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(DEFAULT_DEMO_CONTACTS));
      return DEFAULT_DEMO_CONTACTS;
    }
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed) && parsed.length > 0) {
      return parsed;
    }
  } catch {
    // ignore storage errors
  }
  return DEFAULT_DEMO_CONTACTS;
}

function resolveExtension(numberInput: string): string {
  const trimmed = numberInput.trim();
  if (/^\d{4}$/.test(trimmed)) {
    return trimmed;
  }
  return '1002';
}

const STATUS_BADGE_STYLES: Record<DirectoryCallStatus, string> = {
  Ready:
    'border-zinc-200 bg-zinc-100 text-zinc-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300',
  Ringing:
    'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-300',
  'In Progress':
    'border-indigo-200 bg-indigo-50 text-indigo-700 dark:border-indigo-900/60 dark:bg-indigo-950/40 dark:text-indigo-300',
  Completed:
    'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-300',
};

export function ContactsCallingWorkspace() {
  const [contacts, setContacts] = useState<DirectoryContact[]>(loadContacts);
  const [showAddModal, setShowAddModal] = useState(false);
  const [fullName, setFullName] = useState('');
  const [number, setNumber] = useState('');
  const [notes, setNotes] = useState('');
  const [savingContact, setSavingContact] = useState(false);

  const [activeContactId, setActiveContactId] = useState<string | null>(null);
  const [callingId, setCallingId] = useState<string | null>(null);
  const [resolvedRouteExt, setResolvedRouteExt] = useState<string>('1002');

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(contacts));
    } catch {
      // ignore storage errors
    }
  }, [contacts]);

  const activeContact = contacts.find((c) => c.id === activeContactId) || null;

  const { data: rtpStats } = useQuery({
    queryKey: ['asterisk-rtp-stats', activeContactId],
    queryFn: asteriskService.getRtpStats,
    enabled: Boolean(activeContactId),
    refetchInterval: activeContactId ? 1500 : false,
  });

  useEffect(() => {
    if (!activeContactId || !rtpStats) return;
    if (rtpStats.active_bridges > 0 || rtpStats.rtp.packets_received > 0) {
      setContacts((prev) =>
        prev.map((c) =>
          c.id === activeContactId && c.callStatus === 'Ringing'
            ? { ...c, callStatus: 'In Progress' }
            : c
        )
      );
    }
  }, [activeContactId, rtpStats]);

  const handleAddContact = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanName = fullName.trim();
    const cleanNumber = number.trim();
    if (!cleanName || !cleanNumber) {
      toast.error('Full Name and Phone / Extension Number are required.');
      return;
    }

    setSavingContact(true);
    try {
      // Best-effort sync to backend customers table when valid E.164 phone is supplied
      if (/^\+[1-9]\d{7,14}$/.test(cleanNumber.replace(/\s+/g, ''))) {
        try {
          await customerService.create({
            first_name: cleanName,
            mobile_number: cleanNumber.replace(/\s+/g, ''),
            notes: notes.trim() || undefined,
            call_consent_given: true,
            dnd_status: false,
            is_eligible_for_calls: true,
          });
        } catch {
          // Local directory still persists cleanly even if backend rejects duplicate/local format
        }
      }

      const newContact: DirectoryContact = {
        id: `contact-${Date.now()}`,
        fullName: cleanName,
        number: cleanNumber,
        notes: notes.trim(),
        callStatus: 'Ready',
        lastAiSummary: '',
      };
      setContacts((prev) => [newContact, ...prev]);
      setFullName('');
      setNumber('');
      setNotes('');
      setShowAddModal(false);
      toast.success(`Added ${cleanName} to contacts.`);
    } finally {
      setSavingContact(false);
    }
  };

  const handleCallContact = async (contact: DirectoryContact) => {
    if (activeContactId || callingId) return;
    const ext = resolveExtension(contact.number);
    setCallingId(contact.id);
    setResolvedRouteExt(ext);
    setContacts((prev) =>
      prev.map((c) => (c.id === contact.id ? { ...c, callStatus: 'Ringing' } : c))
    );
    setActiveContactId(contact.id);

    try {
      const res = await asteriskService.triggerLocalTestCall(ext, 'ai_voice');
      if (!res.initiated) {
        toast.error(res.detail || `Failed to ring extension ${ext}`);
        setContacts((prev) =>
          prev.map((c) => (c.id === contact.id ? { ...c, callStatus: 'Ready' } : c))
        );
        setActiveContactId(null);
      } else {
        toast.success(`Calling ${contact.fullName} (routed to SIP ${ext})...`);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to initiate AI voice call.');
      setContacts((prev) =>
        prev.map((c) => (c.id === contact.id ? { ...c, callStatus: 'Ready' } : c))
      );
      setActiveContactId(null);
    } finally {
      setCallingId(null);
    }
  };

  const handleCloseCallView = () => {
    if (!activeContactId) return;
    const reply = rtpStats?.rtp?.last_ai_reply?.trim();
    const transcript = rtpStats?.rtp?.last_transcript?.trim();
    const summaryText =
      reply && transcript
        ? `Caller: "${transcript}" → AI: "${reply}"`
        : reply || transcript || 'Call completed';

    setContacts((prev) =>
      prev.map((c) =>
        c.id === activeContactId
          ? {
              ...c,
              callStatus: 'Completed',
              lastAiSummary: summaryText,
            }
          : c
      )
    );
    setActiveContactId(null);
    toast.success('Call summary saved to contact row.');
  };

  const handleDeleteContact = (id: string) => {
    if (activeContactId === id) return;
    setContacts((prev) => prev.filter((c) => c.id !== id));
  };

  return (
    <div className="space-y-4">
      {/* Live Active Call Panel */}
      {activeContact && (
        <div className="rounded-2xl border border-indigo-200 bg-gradient-to-br from-indigo-50/90 via-white to-sky-50/70 p-5 shadow-subtle dark:border-indigo-900/70 dark:from-indigo-950/40 dark:via-[#111113] dark:to-zinc-900">
          <div className="flex flex-col justify-between gap-4 border-b border-indigo-100 pb-4 dark:border-indigo-900/50 sm:flex-row sm:items-center">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
                <Radio className="h-5 w-5 animate-pulse" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                    Active AI Call — {activeContact.fullName}
                  </h3>
                  <span className="rounded-full border border-indigo-200 bg-white px-2.5 py-0.5 font-mono text-[11px] font-medium text-indigo-700 dark:border-indigo-800 dark:bg-zinc-900 dark:text-indigo-300">
                    {activeContact.number}
                  </span>
                  {activeContact.number.trim() !== resolvedRouteExt && (
                    <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
                      Demo routed via SIP {resolvedRouteExt}
                    </span>
                  )}
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-zinc-600 dark:text-zinc-400">
                  <span className="inline-flex items-center gap-1">
                    <span
                      className={`h-2 w-2 rounded-full ${
                        rtpStats?.ari_ws_connected ? 'bg-emerald-500' : 'bg-amber-500'
                      }`}
                    />
                    ARI Bridge: {rtpStats?.ari_ws_connected ? 'Connected' : 'Connecting...'}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Sparkles
                      className={`h-3.5 w-3.5 ${
                        rtpStats?.rtp?.lyzr_configured ? 'text-indigo-500' : 'text-zinc-400'
                      }`}
                    />
                    Lyzr AI: {rtpStats?.rtp?.lyzr_configured ? 'Configured' : 'Not Configured'}
                  </span>
                  <span className="font-mono text-[11px]">
                    Turns: {rtpStats?.rtp?.turns_completed ?? 0}
                  </span>
                  <span className="font-mono text-[11px]">
                    Lyzr Calls Used: {rtpStats?.rtp?.lyzr_calls_made ?? 0}
                  </span>
                </div>
              </div>
            </div>

            <button
              onClick={handleCloseCallView}
              className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
            >
              <PhoneOff className="h-3.5 w-3.5" /> End / Close Call View
            </button>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-zinc-200/80 bg-white/90 p-3.5 dark:border-zinc-800 dark:bg-zinc-900/70">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                <Mic className="h-3.5 w-3.5 text-sky-500" /> Caller Transcript
              </div>
              <p className="mt-2 min-h-[2.5rem] text-sm text-zinc-800 dark:text-zinc-200">
                {rtpStats?.rtp?.last_transcript || (
                  <span className="italic text-zinc-400">
                    Waiting for caller speech on SIP {resolvedRouteExt}...
                  </span>
                )}
              </p>
            </div>

            <div className="rounded-xl border border-zinc-200/80 bg-white/90 p-3.5 dark:border-zinc-800 dark:bg-zinc-900/70">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                <Bot className="h-3.5 w-3.5 text-indigo-500" /> AI Agent Reply
              </div>
              <p className="mt-2 min-h-[2.5rem] text-sm text-zinc-800 dark:text-zinc-200">
                {rtpStats?.rtp?.last_ai_reply || (
                  <span className="italic text-zinc-400">
                    Greeting &amp; AI responses will stream here live...
                  </span>
                )}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Contacts & AI Calling Directory */}
      <div className="rounded-2xl border border-zinc-200 bg-white shadow-subtle dark:border-zinc-800 dark:bg-[#111113]">
        <div className="flex flex-col justify-between gap-3 border-b border-zinc-200 px-5 py-4 dark:border-zinc-800 sm:flex-row sm:items-center">
          <div>
            <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
              Contacts &amp; AI Voice Calling
            </h2>
            <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
              Add leads or softphone extensions and launch one-click AI voice calls powered by Lyzr &amp; Asterisk.
            </p>
          </div>
          <button
            onClick={() => setShowAddModal(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-zinc-800 dark:bg-indigo-600 dark:hover:bg-indigo-500"
          >
            <UserPlus className="h-3.5 w-3.5" /> Add Contact
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-zinc-200 bg-zinc-50/70 text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:border-zinc-800 dark:bg-zinc-900/50 dark:text-zinc-400">
              <tr>
                <th className="px-5 py-3">Contact Name</th>
                <th className="px-5 py-3">Number</th>
                <th className="px-5 py-3">Notes</th>
                <th className="px-5 py-3">Call Status</th>
                <th className="px-5 py-3">Last AI Summary</th>
                <th className="px-5 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
              {contacts.map((contact) => {
                const isThisActive = activeContactId === contact.id;
                const disableCall = Boolean(activeContactId || callingId);
                return (
                  <tr
                    key={contact.id}
                    className="transition hover:bg-zinc-50/70 dark:hover:bg-zinc-900/40"
                  >
                    <td className="px-5 py-3.5 font-medium text-zinc-900 dark:text-zinc-100">
                      {contact.fullName}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs text-zinc-600 dark:text-zinc-300">
                      {contact.number}
                    </td>
                    <td className="px-5 py-3.5 text-xs text-zinc-500 dark:text-zinc-400">
                      {contact.notes || '—'}
                    </td>
                    <td className="px-5 py-3.5">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                          STATUS_BADGE_STYLES[contact.callStatus]
                        }`}
                      >
                        {contact.callStatus === 'Completed' && (
                          <CheckCircle2 className="h-3 w-3" />
                        )}
                        {(contact.callStatus === 'Ringing' ||
                          contact.callStatus === 'In Progress') && (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        )}
                        {contact.callStatus}
                      </span>
                    </td>
                    <td className="max-w-xs truncate px-5 py-3.5 text-xs text-zinc-500 dark:text-zinc-400">
                      {contact.lastAiSummary || '—'}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          onClick={() => handleCallContact(contact)}
                          disabled={disableCall}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          <PhoneCall className="h-3.5 w-3.5" />
                          {isThisActive ? 'Active' : 'Call'}
                        </button>
                        {contacts.length > 1 && (
                          <button
                            onClick={() => handleDeleteContact(contact.id)}
                            disabled={isThisActive}
                            title="Remove contact"
                            className="rounded-lg p-1.5 text-zinc-400 transition hover:bg-zinc-100 hover:text-rose-600 disabled:opacity-40 dark:hover:bg-zinc-800"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Contact Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-zinc-200 bg-white p-6 shadow-xl dark:border-zinc-800 dark:bg-[#111113]">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Plus className="h-4 w-4 text-indigo-600" />
                <h3 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
                  Add Contact
                </h3>
              </div>
              <button
                onClick={() => setShowAddModal(false)}
                className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-600 dark:hover:bg-zinc-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleAddContact} className="mt-4 space-y-4">
              <div>
                <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  Full Name <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Rahul Sharma"
                  className="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  Phone / Extension Number <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={number}
                  onChange={(e) => setNumber(e.target.value)}
                  placeholder="1002 or +91 98765 43210"
                  className="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  Call Context / Notes
                </label>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Product demo follow-up"
                  className="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="rounded-lg border border-zinc-200 px-3.5 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={savingContact}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
                >
                  {savingContact ? 'Saving...' : 'Save Contact'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
