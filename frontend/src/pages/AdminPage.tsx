import React, { useCallback, useEffect, useState } from 'react';
import { Bot, CheckCircle2, Eye, EyeOff, ShieldAlert, Trash2, Users } from 'lucide-react';

import { RoleBanner } from '../components/common/RoleBanner';
import { SimulationBadge } from '../components/common/SimulationBadge';
import { StatCard } from '../components/common/StatCard';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface AdminOverview {
  metrics: {
    total_users: number;
    pending_verifications: number;
    active_listings: number;
    total_bids: number;
    total_transactions: number;
    gross_trade_volume: number;
    total_shipments: number;
    total_wallet_liquidity: number;
  };
  users: { id: number; full_name: string; mobile: string; role: string; is_verified: boolean }[];
  fraud_indicators: { type: string; target: string; detail: string }[];
  recent_bids: { id: number; listing_id: number; buyer_id: number; amount_per_unit: number; quantity: number; status: string }[];
  recent_transactions: { id: number; receipt_code: string; gross_amount: number; platform_fee: number; payment_status: string }[];
  recent_wallet_activity: { id: number; tx_type: string; amount: number; receipt_no: string; notes: string }[];
  recent_shipments: { id: number; product_summary: string; route: string; status: string; estimated_charge: number }[];
  reviews: { id: number; reviewer_id: number; reviewee_role: string; rating: number; comment: string; is_hidden: boolean }[];
  admin_records: { id: number; action_type: string; notes: string; status: string }[];
}

interface DroneRow {
  id: number;
  drone_code: string;
  model_name: string;
  base_hub: string;
  battery_percent: number;
  max_payload_kg: number;
  status: string;
  geofence_zone: string;
  weather_ok: boolean;
  dgca_sim_note: string;
}

interface TaxRow {
  id: number;
  category: string;
  hsn_code: string;
  rate: string;
  exempt: boolean;
  notes?: string;
}

interface AdminDocRow {
  id: number;
  number: string;
  doc_type_label: string;
  grand_total: string;
  status: string;
}

interface DocAuditRow {
  id: number;
  document_number: string;
  user_name: string;
  action: string;
  created_at: string;
}

export const AdminPage: React.FC = () => {
  const { user } = useAuth();
  const [data, setData] = useState<AdminOverview | null>(null);
  const [drones, setDrones] = useState<DroneRow[]>([]);
  const [listings, setListings] = useState<{ id: number; crop_name: string; farmer_name: string; minimum_price: number }[]>([]);
  const [taxSettings, setTaxSettings] = useState<TaxRow[]>([]);
  const [taxNote, setTaxNote] = useState('Tax treatment configurable; verify with a tax professional');
  const [adminDocs, setAdminDocs] = useState<AdminDocRow[]>([]);
  const [docAudit, setDocAudit] = useState<DocAuditRow[]>([]);
  const [cnDocId, setCnDocId] = useState('');
  const [cnReason, setCnReason] = useState('');
  const [cnAmount, setCnAmount] = useState('');
  const [recon, setRecon] = useState<{ transactions_checked: number; matched_count: number; mismatch_count: number; total_wallet_liability: string; mismatches: { receipt_code: string; issues: string[] }[] } | null>(null);
  const [tab, setTab] = useState<'kyc' | 'trades' | 'wallet_shipments' | 'moderation' | 'tax_docs' | 'drones'>('kyc');
  const [disputeNotes, setDisputeNotes] = useState('');
  const [msg, setMsg] = useState('');

  const load = useCallback(async () => {
    const [ov, dr, cr, txRes, docsRes, audRes, recRes] = await Promise.all([
      api.get<AdminOverview>('/admin/overview'),
      api.get<{ drones: DroneRow[] }>('/drones/fleet'),
      api.get('/crops', { params: { status_filter: 'active' } }),
      api.get<{ advisory_note: string; settings: TaxRow[] }>('/admin/tax-settings'),
      api.get<AdminDocRow[]>('/documents', { params: { limit: 25 } }),
      api.get<DocAuditRow[]>('/admin/documents/audit'),
      api.post('/reports/generate', { report_type: 'admin_reconciliation', format: 'pdf', filters: {} }),
    ]);
    setData(ov.data);
    setDrones(dr.data.drones);
    setListings(cr.data);
    setTaxSettings(txRes.data.settings);
    setTaxNote(txRes.data.advisory_note);
    setAdminDocs(docsRes.data);
    setDocAudit(audRes.data);
    setRecon(recRes.data.reconciliation);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (!user || !data) return null;

  const verifyUser = async (id: number) => {
    await api.patch(`/admin/users/${id}/verify`);
    setMsg(`Verified user #${id}.`);
    load();
  };

  const removeListing = async (id: number) => {
    await api.delete(`/admin/listings/${id}`);
    setMsg(`Removed listing #${id} during moderation.`);
    load();
  };

  const createDispute = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!disputeNotes.trim()) return;
    await api.post('/admin/disputes', { target_type: 'transaction', target_id: 1, severity: 'warning', notes: disputeNotes });
    setDisputeNotes('');
    setMsg('Dispute logged in audit ledger.');
    load();
  };

  const resolveDispute = async (id: number) => {
    await api.patch(`/admin/disputes/${id}/resolve`);
    setMsg(`Resolved dispute record #${id}.`);
    load();
  };

  const toggleReviewModeration = async (id: number, currentlyHidden: boolean) => {
    await api.patch(`/admin/reviews/${id}/moderate`, null, { params: { hide: !currentlyHidden } });
    setMsg(`Review #${id} ${!currentlyHidden ? 'hidden' : 'restored'} by moderation.`);
    load();
  };

  const dispatchDroneTest = async () => {
    const res = await api.post('/drones/dispatch', { cargo_label: 'Admin Demo Seed Kit (1.2 kg)', payload_kg: 1.2 });
    setMsg(`Prototype Drone Flight #${res.data.id} dispatched (${res.data.flight_status})!`);
    load();
  };

  const saveTaxSettings = async () => {
    await api.put(
      '/admin/tax-settings',
      taxSettings.map((t) => ({
        category: t.category,
        hsn_code: t.hsn_code,
        rate: Number(t.rate),
        exempt: t.exempt,
        notes: t.notes,
      }))
    );
    setMsg('Saved configurable tax settings.');
    load();
  };

  const issueCreditNote = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetId = Number(cnDocId || adminDocs[0]?.id);
    if (!targetId || !cnReason.trim()) return;
    const res = await api.post(`/admin/documents/${targetId}/credit-note`, {
      reason: cnReason.trim(),
      amount: cnAmount ? Number(cnAmount) : undefined,
    });
    setCnReason('');
    setCnAmount('');
    setMsg(`Issued Credit Note ${res.data.number} linked to document #${targetId}.`);
    load();
  };

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Admin Governance, Moderation & Drone Fleet"
        subtitle="Verify users/buyers, audit bids, transactions, wallet activity, shipments, disputes, fraud & prototype drones."
      />

      {msg && (
        <div className="rounded-xl border border-agri-emerald/40 bg-agri-emerald/15 p-3 text-sm font-semibold">
          {msg}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Registered Users" value={data.metrics.total_users} subtitle={`${data.metrics.pending_verifications} pending KYC`} icon={<Users className="h-6 w-6" />} />
        <StatCard title="Active Listings / Bids" value={`${data.metrics.active_listings} / ${data.metrics.total_bids}`} subtitle={`${data.metrics.total_transactions} closed trades`} icon={<ShieldAlert className="h-6 w-6" />} />
        <StatCard title="Gross Trade Volume" value={`₹${data.metrics.gross_trade_volume}`} subtitle="₹0 fee for farmers" icon={<CheckCircle2 className="h-6 w-6" />} />
        <StatCard title="Wallet Liquidity (Sim)" value={`₹${data.metrics.total_wallet_liquidity}`} subtitle={`${data.metrics.total_shipments} shipments`} icon={<Bot className="h-6 w-6" />} />
      </div>

      <div className="flex flex-wrap gap-2">
        {[
          { key: 'kyc', label: 'KYC & Listings' },
          { key: 'trades', label: 'Bids & Transactions' },
          { key: 'wallet_shipments', label: 'Wallet & Shipments' },
          { key: 'moderation', label: 'Disputes, Fraud & Reviews' },
          { key: 'tax_docs', label: 'Tax, Reconciliation & Docs' },
          { key: 'drones', label: 'Drone Fleet (Prototype)' },
        ].map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key as typeof tab)}
            className={tab === item.key ? 'agri-btn-pill text-xs' : 'agri-btn-gold text-xs'}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === 'kyc' && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="agri-card p-5">
            <h2 className="font-display text-xl font-bold">User & Buyer Verification</h2>
            <div className="mt-3 space-y-2">
              {data.users.map((u) => (
                <div key={u.id} className="flex items-center justify-between rounded-xl border border-agri-border p-3 text-xs">
                  <div>
                    <p className="font-bold">
                      {u.full_name} ({u.role})
                    </p>
                    <p className="text-agri-muted">+91 {u.mobile}</p>
                  </div>
                  {u.is_verified ? (
                    <span className="rounded-full bg-agri-emerald/15 px-3 py-1 font-bold text-agri-emerald">Verified</span>
                  ) : (
                    <button type="button" onClick={() => verifyUser(u.id)} className="agri-btn-gold px-3 py-1.5 text-xs">
                      Verify KYC
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="agri-card p-5">
            <h3 className="font-display text-xl font-bold">Active Listings Moderation</h3>
            <div className="mt-3 space-y-2">
              {listings.map((l) => (
                <div key={l.id} className="flex items-center justify-between rounded-xl border border-agri-border p-3 text-xs">
                  <span>
                    #{l.id} {l.crop_name} by {l.farmer_name} (Min ₹{l.minimum_price})
                  </span>
                  <button type="button" onClick={() => removeListing(l.id)} className="inline-flex items-center gap-1 font-bold text-agri-danger">
                    <Trash2 className="h-4 w-4" /> Remove
                  </button>
                </div>
              ))}
              {listings.length === 0 && <p className="text-xs text-agri-muted">No active listings.</p>}
            </div>
          </div>
        </div>
      )}

      {tab === 'trades' && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="agri-card p-5">
            <h3 className="font-display text-lg font-bold">Recent Live Bids ({data.recent_bids.length})</h3>
            <div className="mt-3 space-y-2 text-xs">
              {data.recent_bids.map((b) => (
                <div key={b.id} className="flex justify-between rounded-xl border border-agri-border p-3">
                  <span>Bid #{b.id} • Listing #{b.listing_id} • Buyer #{b.buyer_id}</span>
                  <span className="font-bold text-agri-emerald">₹{b.amount_per_unit} ({b.quantity} qty) • {b.status}</span>
                </div>
              ))}
            </div>
          </div>
          <div className="agri-card p-5">
            <h3 className="font-display text-lg font-bold">Closed Trade Transactions ({data.recent_transactions.length})</h3>
            <div className="mt-3 space-y-2 text-xs">
              {data.recent_transactions.map((t) => (
                <div key={t.id} className="flex justify-between rounded-xl border border-agri-border p-3">
                  <span className="font-bold">{t.receipt_code} (Fee: ₹{t.platform_fee})</span>
                  <span className="font-bold text-agri-emerald">₹{t.gross_amount} • {t.payment_status}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'wallet_shipments' && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="agri-card p-5">
            <h3 className="font-display text-lg font-bold">Recent Wallet Activity</h3>
            <div className="mt-3 space-y-2 text-xs">
              {data.recent_wallet_activity.map((w) => (
                <div key={w.id} className="flex justify-between rounded-xl border border-agri-border p-3">
                  <div>
                    <p className="font-bold">{w.tx_type.toUpperCase()} • {w.receipt_no}</p>
                    <p className="text-agri-muted">{w.notes}</p>
                  </div>
                  <span className="font-bold">₹{w.amount}</span>
                </div>
              ))}
            </div>
          </div>
          <div className="agri-card p-5">
            <h3 className="font-display text-lg font-bold">Recent Shipments</h3>
            <div className="mt-3 space-y-2 text-xs">
              {data.recent_shipments.map((s) => (
                <div key={s.id} className="flex justify-between rounded-xl border border-agri-border p-3">
                  <div>
                    <p className="font-bold">#{s.id} {s.product_summary}</p>
                    <p className="text-agri-muted">{s.route}</p>
                  </div>
                  <span className="font-bold text-agri-emerald">₹{s.estimated_charge} • {s.status}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'moderation' && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="agri-card space-y-3 p-5">
            <h3 className="font-display text-lg font-bold">Disputes, Fraud Indicators & Audit Log</h3>
            <form onSubmit={createDispute} className="flex gap-2">
              <input
                value={disputeNotes}
                onChange={(e) => setDisputeNotes(e.target.value)}
                placeholder="Log dispute / audit note..."
                className="min-h-[42px] flex-1 rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs"
              />
              <button type="submit" className="agri-btn-gold px-4 text-xs">Log Dispute</button>
            </form>
            {data.fraud_indicators.length === 0 ? (
              <p className="text-xs font-semibold text-agri-emerald">No anomalous price spikes or high-risk accounts detected.</p>
            ) : (
              data.fraud_indicators.map((f, idx) => (
                <div key={idx} className="rounded-xl border border-agri-danger/40 bg-agri-danger/10 p-2.5 text-xs">
                  <strong>{f.type}:</strong> {f.target} — {f.detail}
                </div>
              ))
            )}
            <div className="space-y-2 text-xs">
              {data.admin_records.map((r) => (
                <div key={r.id} className="flex items-center justify-between rounded-xl border border-agri-border p-2.5">
                  <span>
                    <span className="font-bold uppercase">{r.action_type}:</span> {r.notes} ({r.status})
                  </span>
                  {r.status === 'open' && (
                    <button type="button" onClick={() => resolveDispute(r.id)} className="font-bold text-agri-emerald">
                      Resolve
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="agri-card space-y-3 p-5">
            <h3 className="font-display text-lg font-bold">Review Moderation</h3>
            <div className="space-y-2 text-xs">
              {data.reviews.map((rv) => (
                <div key={rv.id} className="flex items-center justify-between rounded-xl border border-agri-border p-3">
                  <div>
                    <p className="font-bold">#{rv.id} • {rv.reviewee_role} ({rv.rating}★) {rv.is_hidden ? '[HIDDEN]' : ''}</p>
                    <p className="text-agri-muted">{rv.comment}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => toggleReviewModeration(rv.id, rv.is_hidden)}
                    className="inline-flex items-center gap-1 rounded-full border border-agri-border px-3 py-1 font-semibold"
                  >
                    {rv.is_hidden ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
                    {rv.is_hidden ? 'Restore' : 'Hide'}
                  </button>
                </div>
              ))}
              {data.reviews.length === 0 && <p className="text-xs text-agri-muted">No reviews submitted yet.</p>}
            </div>
          </div>
        </div>
      )}

      {tab === 'tax_docs' && (
        <div className="space-y-6">
          <div className="agri-card space-y-3 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-display text-xl font-bold">Configurable Tax Settings</h3>
                <p className="text-xs font-semibold text-agri-gold">{taxNote}</p>
              </div>
              <button type="button" onClick={saveTaxSettings} className="agri-btn-pill px-4 py-2 text-xs">
                Save Tax Rules
              </button>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-agri-border text-agri-muted">
                    <th className="py-2">Category</th>
                    <th className="py-2">HSN Code</th>
                    <th className="py-2">Rate (%)</th>
                    <th className="py-2">Exempt</th>
                  </tr>
                </thead>
                <tbody>
                  {taxSettings.map((row, idx) => (
                    <tr key={row.id} className="border-b border-agri-border/50">
                      <td className="py-2 font-bold">{row.category}</td>
                      <td className="py-2">
                        <input
                          value={row.hsn_code}
                          onChange={(e) => {
                            const next = [...taxSettings];
                            next[idx] = { ...next[idx], hsn_code: e.target.value };
                            setTaxSettings(next);
                          }}
                          className="w-24 rounded-lg border border-agri-border bg-agri-bg/40 px-2 py-1"
                        />
                      </td>
                      <td className="py-2">
                        <input
                          type="number"
                          step="0.5"
                          value={row.rate}
                          onChange={(e) => {
                            const next = [...taxSettings];
                            next[idx] = { ...next[idx], rate: e.target.value };
                            setTaxSettings(next);
                          }}
                          className="w-20 rounded-lg border border-agri-border bg-agri-bg/40 px-2 py-1"
                        />
                      </td>
                      <td className="py-2">
                        <input
                          type="checkbox"
                          checked={row.exempt}
                          onChange={(e) => {
                            const next = [...taxSettings];
                            next[idx] = { ...next[idx], exempt: e.target.checked };
                            setTaxSettings(next);
                          }}
                          className="h-4 w-4 accent-[#16452d]"
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {recon && (
            <div className="agri-card space-y-3 p-5">
              <h3 className="font-display text-xl font-bold">Platform Reconciliation (Wallet vs Transactions vs Invoices)</h3>
              <div className="grid gap-3 text-xs sm:grid-cols-4">
                <div className="rounded-xl border border-agri-border p-3"><strong>Checked:</strong> {recon.transactions_checked}</div>
                <div className="rounded-xl border border-agri-border p-3 text-agri-emerald"><strong>Matched:</strong> {recon.matched_count}</div>
                <div className="rounded-xl border border-agri-border p-3 text-agri-danger"><strong>Mismatches:</strong> {recon.mismatch_count}</div>
                <div className="rounded-xl border border-agri-border p-3"><strong>Wallet Liability:</strong> ₹{recon.total_wallet_liability}</div>
              </div>
            </div>
          )}

          <div className="grid gap-6 lg:grid-cols-2">
            <form onSubmit={issueCreditNote} className="agri-card space-y-3 p-5">
              <h3 className="font-display text-lg font-bold">Issue Credit Note (Immutable Adjustment)</h3>
              <select
                value={cnDocId || String(adminDocs[0]?.id || '')}
                onChange={(e) => setCnDocId(e.target.value)}
                className="min-h-[42px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs"
              >
                {adminDocs.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.number} — {d.doc_type_label} (₹{d.grand_total})
                  </option>
                ))}
              </select>
              <div className="flex gap-2">
                <input
                  value={cnReason}
                  onChange={(e) => setCnReason(e.target.value)}
                  placeholder="Correction / refund reason..."
                  required
                  className="min-h-[42px] flex-1 rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs"
                />
                <input
                  type="number"
                  step="0.01"
                  value={cnAmount}
                  onChange={(e) => setCnAmount(e.target.value)}
                  placeholder="Amount (optional)"
                  className="min-h-[42px] w-32 rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs"
                />
              </div>
              <button type="submit" className="agri-btn-gold px-4 py-2 text-xs">
                Issue Credit Note
              </button>
            </form>

            <div className="agri-card space-y-2 p-5">
              <h3 className="font-display text-lg font-bold">Document Access & Download Audit Log</h3>
              <div className="max-h-56 space-y-1.5 overflow-y-auto text-xs">
                {docAudit.map((a) => (
                  <div key={a.id} className="flex justify-between rounded-lg border border-agri-border px-3 py-2">
                    <span><strong>{a.action.toUpperCase()}</strong> • {a.document_number} ({a.user_name})</span>
                    <span className="text-agri-muted">{new Date(a.created_at).toLocaleTimeString()}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === 'drones' && (
        <div className="agri-card space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-xl font-bold">Drone Fleet Status</h2>
            <div className="flex items-center gap-2">
              <SimulationBadge label="Prototype Simulation — Not Real Authorized Flights" />
              <button type="button" onClick={dispatchDroneTest} className="agri-btn-pill px-4 py-2 text-xs">
                Run Prototype Drone Dispatch
              </button>
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            {drones.map((d) => (
              <div key={d.id} className="rounded-xl border border-agri-border bg-agri-bg/50 p-4 text-xs">
                <p className="font-display text-base font-bold">{d.drone_code}</p>
                <p className="text-agri-muted">{d.model_name}</p>
                <p className="mt-2 font-semibold">
                  Battery: {d.battery_percent}% • Max Payload: {d.max_payload_kg} kg
                </p>
                <p className="mt-1">
                  Zone: {d.geofence_zone} • Weather: {d.weather_ok ? 'Clear' : 'Hold'} • Status: <strong>{d.status}</strong>
                </p>
                <p className="mt-1 text-[11px] text-agri-muted">{d.dgca_sim_note}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
