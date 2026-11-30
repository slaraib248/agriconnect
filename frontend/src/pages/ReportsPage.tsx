import React, { useCallback, useEffect, useState } from 'react';
import { CalendarClock, FileDown, FileSpreadsheet, Filter, ShieldAlert } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import { RoleBanner } from '../components/common/RoleBanner';
import { SimulationBadge } from '../components/common/SimulationBadge';
import { StatCard } from '../components/common/StatCard';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface ReportResponse {
  report_run_id: number;
  report_type: string;
  format: string;
  download_url: string;
  is_simulated: boolean;
  data_label: string;
  summary: Record<string, unknown>;
  chart_series: { name: string; value: number }[];
  rows: {
    date: string;
    ref: string;
    type: string;
    crop: string;
    counterparty: string;
    qty: number;
    amount_inr: string;
    fee_inr: string;
    status: string;
  }[];
  reconciliation?: {
    transactions_checked: number;
    matched_count: number;
    mismatch_count: number;
    total_wallet_available: string;
    total_wallet_held: string;
    total_wallet_liability: string;
    mismatches: { transaction_id: number; receipt_code: string; gross_amount: string; wallet_debit: string; payment_status: string; issues: string[] }[];
  };
}

interface ScheduleRow {
  id: number;
  report_type: string;
  frequency: string;
  delivery: string;
  is_active: boolean;
  last_run_at: string | null;
}

export const ReportsPage: React.FC = () => {
  const { user } = useAuth();
  const defaultType =
    user?.role === 'admin'
      ? 'admin_reconciliation'
      : user?.role === 'logistics'
      ? 'logistics_earnings'
      : user?.role === 'trading_centre'
      ? 'trading_centre_bulk'
      : user?.role === 'buyer'
      ? 'buyer_purchases'
      : 'farmer_sales';

  const [reportType, setReportType] = useState(defaultType);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [crop, setCrop] = useState('');
  const [counterparty, setCounterparty] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [minAmount, setMinAmount] = useState('');
  const [maxAmount, setMaxAmount] = useState('');

  const [report, setReport] = useState<ReportResponse | null>(null);
  const [schedules, setSchedules] = useState<ScheduleRow[]>([]);
  const [schedFreq, setSchedFreq] = useState('monthly');
  const [schedDelivery, setSchedDelivery] = useState('in_app');
  const [schedActive, setSchedActive] = useState(true);
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);

  const buildFilters = useCallback(() => {
    const f: Record<string, unknown> = {};
    if (dateFrom) f.date_from = dateFrom;
    if (dateTo) f.date_to = dateTo;
    if (crop.trim()) f.crop = crop.trim();
    if (counterparty.trim()) f.counterparty = counterparty.trim();
    if (statusFilter !== 'all') f.status = statusFilter;
    if (minAmount) f.min_amount = Number(minAmount);
    if (maxAmount) f.max_amount = Number(maxAmount);
    return f;
  }, [dateFrom, dateTo, crop, counterparty, statusFilter, minAmount, maxAmount]);

  const generate = useCallback(
    async (fmt: 'pdf' | 'csv' | 'xlsx' = 'pdf', triggerDownload = false) => {
      setBusy(true);
      try {
        const res = await api.post<ReportResponse>('/reports/generate', {
          report_type: reportType,
          format: fmt,
          filters: buildFilters(),
        });
        setReport(res.data);
        if (triggerDownload) {
          const dl = await api.get(`/reports/${res.data.report_run_id}/download`, { responseType: 'blob' });
          const url = URL.createObjectURL(dl.data);
          const a = document.createElement('a');
          a.href = url;
          a.download = `${reportType}_${res.data.report_run_id}.${fmt}`;
          a.click();
          URL.revokeObjectURL(url);
          setMsg(`Exported ${fmt.toUpperCase()} report (#${res.data.report_run_id}).`);
        }
      } finally {
        setBusy(false);
      }
    },
    [reportType, buildFilters]
  );

  const loadSchedules = useCallback(async () => {
    const res = await api.get<ScheduleRow[]>('/report-schedules');
    setSchedules(res.data);
  }, []);

  useEffect(() => {
    if (!user) return;
    generate('pdf', false);
    loadSchedules();
  }, [user, generate, loadSchedules]);

  if (!user) return null;

  const saveSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.post('/report-schedules', {
      report_type: reportType,
      frequency: schedFreq,
      delivery: schedDelivery,
      is_active: schedActive,
    });
    setMsg(`Saved ${schedFreq} automated report preference (${schedDelivery}, active=${schedActive}).`);
    loadSchedules();
  };

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Transaction Reports & Automated Statements"
        subtitle="Filter live platform data, preview charts, export PDF/CSV/XLSX, and manage scheduled statements."
      />

      {msg && (
        <div className="rounded-xl border border-agri-emerald/40 bg-agri-emerald/15 p-3 text-sm font-semibold">
          {msg}
        </div>
      )}

      {/* Filter Panel */}
      <div className="agri-card space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-display text-lg font-bold">
            <Filter className="h-4 w-4 text-agri-gold" /> Report Filters & Export
          </h2>
          <SimulationBadge label={report?.data_label || 'Simulated'} />
        </div>

        <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-4">
          <select
            value={reportType}
            onChange={(e) => setReportType(e.target.value)}
            className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs font-semibold"
          >
            {user.role === 'farmer' && <option value="farmer_sales">Farmer Sales & Earnings Statement</option>}
            {user.role === 'buyer' && <option value="buyer_purchases">Buyer Purchase & Wallet Statement</option>}
            {user.role === 'logistics' && <option value="logistics_earnings">Logistics Earnings & Trips Statement</option>}
            {user.role === 'trading_centre' && <option value="trading_centre_bulk">APMC Bulk Purchase & Demand Report</option>}
            {user.role === 'admin' && (
              <>
                <option value="admin_reconciliation">Admin GMV & Reconciliation Report</option>
                <option value="admin_summary">Admin Platform Summary</option>
              </>
            )}
          </select>
          <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} aria-label="Date from" className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs" />
          <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} aria-label="Date to" className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs" />
          <input value={crop} onChange={(e) => setCrop(e.target.value)} placeholder="Filter crop / cargo..." className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs" />
          <input value={counterparty} onChange={(e) => setCounterparty(e.target.value)} placeholder="Counterparty name..." className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs" />
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs">
            <option value="all">All Statuses</option>
            <option value="paid">Paid</option>
            <option value="pending">Pending</option>
            <option value="delivered">Delivered</option>
          </select>
          <input type="number" value={minAmount} onChange={(e) => setMinAmount(e.target.value)} placeholder="Min ₹" className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs" />
          <input type="number" value={maxAmount} onChange={(e) => setMaxAmount(e.target.value)} placeholder="Max ₹" className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs" />
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy} onClick={() => generate('pdf', false)} className="agri-btn-pill text-xs">
            Refresh Preview
          </button>
          <button type="button" disabled={busy} onClick={() => generate('pdf', true)} className="agri-btn-gold text-xs">
            <FileDown className="h-4 w-4" /> Export PDF
          </button>
          <button type="button" disabled={busy} onClick={() => generate('csv', true)} className="agri-btn-gold text-xs">
            <FileSpreadsheet className="h-4 w-4" /> Export CSV
          </button>
          <button type="button" disabled={busy} onClick={() => generate('xlsx', true)} className="agri-btn-gold text-xs">
            <FileSpreadsheet className="h-4 w-4" /> Export XLSX
          </button>
        </div>
      </div>

      {/* Summary KPIs */}
      {report && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {Object.entries(report.summary)
              .filter(([, val]) => typeof val === 'string' || typeof val === 'number')
              .slice(0, 4)
              .map(([k, val]) => (
                <StatCard
                  key={k}
                  title={k.replace(/_/g, ' ')}
                  value={String(val)}
                  subtitle="Simulated demo data"
                  icon={<FileSpreadsheet className="h-5 w-5" />}
                />
              ))}
          </div>

          <div className="grid gap-6 lg:grid-cols-12">
            {/* Chart */}
            <div className="agri-card p-5 lg:col-span-5">
              <h3 className="font-display text-lg font-bold">Breakdown Chart (₹ INR)</h3>
              <div className="mt-4 h-64 w-full">
                {report.chart_series.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={report.chart_series}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                      <XAxis dataKey="name" />
                      <YAxis />
                      <Tooltip />
                      <Bar dataKey="value" fill="#2e8b57" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <p className="py-12 text-center text-xs text-agri-muted">No matching transactions for chart yet.</p>
                )}
              </div>
            </div>

            {/* Table Rows */}
            <div className="agri-card p-5 lg:col-span-7">
              <h3 className="font-display text-lg font-bold">Filtered Statement Rows ({report.rows.length})</h3>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-agri-border text-agri-muted">
                      <th className="py-2">Date</th>
                      <th className="py-2">Ref</th>
                      <th className="py-2">Crop / Cargo</th>
                      <th className="py-2">Counterparty</th>
                      <th className="py-2">Amount</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.rows.map((r, i) => (
                      <tr key={`${r.ref}-${i}`} className="border-b border-agri-border/50">
                        <td className="py-2">{r.date}</td>
                        <td className="py-2 font-semibold">{r.ref}</td>
                        <td className="py-2">{r.crop}</td>
                        <td className="py-2">{r.counterparty}</td>
                        <td className="py-2 font-bold text-agri-emerald">₹{r.amount_inr}</td>
                        <td className="py-2 uppercase">{r.status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Admin Reconciliation Panel */}
          {report.reconciliation && (
            <div className="agri-card space-y-3 border-l-4 border-l-agri-gold p-5">
              <h3 className="flex items-center gap-2 font-display text-xl font-bold">
                <ShieldAlert className="h-5 w-5 text-agri-gold" /> Admin Reconciliation (Wallet Ledger vs Transactions vs Invoices)
              </h3>
              <div className="grid gap-3 text-xs sm:grid-cols-4">
                <div className="rounded-xl border border-agri-border p-3"><strong>Checked:</strong> {report.reconciliation.transactions_checked}</div>
                <div className="rounded-xl border border-agri-border p-3 text-agri-emerald"><strong>Matched:</strong> {report.reconciliation.matched_count}</div>
                <div className="rounded-xl border border-agri-border p-3 text-agri-danger"><strong>Mismatches:</strong> {report.reconciliation.mismatch_count}</div>
                <div className="rounded-xl border border-agri-border p-3"><strong>Wallet Liability:</strong> ₹{report.reconciliation.total_wallet_liability}</div>
              </div>
              {report.reconciliation.mismatches.length > 0 && (
                <div className="space-y-2 text-xs">
                  {report.reconciliation.mismatches.map((m) => (
                    <div key={m.transaction_id} className="rounded-xl border border-agri-danger/40 bg-agri-danger/10 p-3">
                      <strong>{m.receipt_code}</strong> (₹{m.gross_amount}, {m.payment_status}): {m.issues.join(', ')}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </>
      )}

      {/* Scheduled Report Preferences */}
      <form onSubmit={saveSchedule} className="agri-card space-y-3 p-5">
        <h3 className="flex items-center gap-2 font-display text-lg font-bold">
          <CalendarClock className="h-5 w-5 text-agri-emerald" /> Scheduled Automated Reports
        </h3>
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <select value={schedFreq} onChange={(e) => setSchedFreq(e.target.value)} className="min-h-[42px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 font-semibold">
            <option value="monthly">Monthly (1st of Month)</option>
            <option value="weekly">Weekly (Mondays)</option>
            <option value="daily">Daily (Reconciliation)</option>
          </select>
          <select value={schedDelivery} onChange={(e) => setSchedDelivery(e.target.value)} className="min-h-[42px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 font-semibold">
            <option value="in_app">In-App Notification</option>
            <option value="email">Email (SMTP Hook)</option>
            <option value="both">Both In-App & Email</option>
          </select>
          <label className="flex items-center gap-2 font-semibold">
            <input type="checkbox" checked={schedActive} onChange={(e) => setSchedActive(e.target.checked)} className="h-4 w-4 accent-[#16452d]" />
            Opt-in Active
          </label>
          <button type="submit" className="agri-btn-pill px-4 py-2 text-xs">
            Save Schedule
          </button>
        </div>
        {schedules.length > 0 && (
          <div className="flex flex-wrap gap-2 text-xs">
            {schedules.map((s) => (
              <span key={s.id} className="rounded-full border border-agri-border bg-agri-bg/60 px-3 py-1">
                {s.report_type} • {s.frequency} • {s.delivery} • {s.is_active ? 'Active' : 'Paused'}
              </span>
            ))}
          </div>
        )}
      </form>
    </div>
  );
};
