import React, { useCallback, useEffect, useState } from 'react';
import { ExternalLink, FileDown, FileText, Search, ShieldCheck } from 'lucide-react';
import { Link } from 'react-router-dom';

import { RoleBanner } from '../components/common/RoleBanner';
import { SimulationBadge } from '../components/common/SimulationBadge';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface DocumentRow {
  id: number;
  doc_type: string;
  doc_type_label: string;
  number: string;
  financial_year: string;
  issuer: { name: string; role: string };
  recipient: { name: string; role: string };
  grand_total: string;
  status: string;
  language: string;
  is_simulated: boolean;
  sandbox_stamp: boolean;
  issued_at: string;
  signed_pdf_url?: string;
}

const DOC_TYPES = [
  { code: 'all', label: 'All Types' },
  { code: 'INV', label: 'Sales / Final Invoice' },
  { code: 'PINV', label: 'Purchase Invoice' },
  { code: 'RCP', label: 'Payment Receipt' },
  { code: 'ADV', label: 'Early-Order Advance' },
  { code: 'CN', label: 'Credit Note' },
  { code: 'TOP', label: 'Wallet Top-up' },
  { code: 'FRT', label: 'Freight Invoice' },
  { code: 'TAX', label: 'Store Tax Invoice' },
  { code: 'VCH', label: 'Loyalty Voucher' },
];

export const InvoicesPage: React.FC = () => {
  const { user } = useAuth();
  const [docs, setDocs] = useState<DocumentRow[]>([]);
  const [search, setSearch] = useState('');
  const [docType, setDocType] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (docType !== 'all') params.doc_type = docType;
      if (statusFilter !== 'all') params.status_filter = statusFilter;
      if (search.trim()) params.q = search.trim();
      const res = await api.get<DocumentRow[]>('/documents', { params });
      setDocs(res.data);
    } finally {
      setLoading(false);
    }
  }, [docType, statusFilter, search]);

  useEffect(() => {
    load();
  }, [load]);

  if (!user) return null;

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Automated Invoices, Receipts & Credit Notes"
        subtitle="Sequential, immutable, SHA-256 & QR-verified documents generated automatically for every money event."
      />

      {/* Search & Filters */}
      <div className="agri-card space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex min-w-[220px] flex-1 items-center gap-2 rounded-xl border border-agri-border bg-agri-bg/40 px-3">
            <Search className="h-4 w-4 text-agri-muted" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search number (e.g. AGC/INV/2026-27/...)..."
              className="min-h-[44px] w-full bg-transparent text-sm focus:outline-none"
            />
          </div>
          <select
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
            aria-label="Filter by document type"
            className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
          >
            {DOC_TYPES.map((t) => (
              <option key={t.code} value={t.code}>
                {t.label}
              </option>
            ))}
          </select>
          <div className="flex gap-1.5">
            {['all', 'issued', 'credited', 'cancelled'].map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`rounded-full px-3 py-1.5 text-xs font-semibold capitalize ${
                  statusFilter === st ? 'bg-agri-primary text-white' : 'border border-agri-border bg-agri-bg/50'
                }`}
              >
                {st}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Document Cards */}
      <div className="space-y-3">
        {docs.map((d) => (
          <div key={d.id} className="agri-card-hover flex flex-wrap items-center justify-between gap-4 p-5">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <FileText className="h-4 w-4 text-agri-gold" />
                <span className="font-display text-lg font-bold">{d.number}</span>
                <span className="rounded-full bg-agri-primary/15 px-2.5 py-0.5 text-[11px] font-bold text-agri-primary">
                  {d.doc_type_label}
                </span>
                <span className="rounded-full bg-agri-gold/20 px-2.5 py-0.5 text-[10px] font-bold uppercase">
                  {d.status}
                </span>
                {d.sandbox_stamp && <SimulationBadge label="SANDBOX / DEMO" />}
              </div>
              <p className="text-xs text-agri-muted">
                From: <strong>{d.issuer.name}</strong> ({d.issuer.role}) → To: <strong>{d.recipient.name}</strong> ({d.recipient.role}) •{' '}
                {new Date(d.issued_at).toLocaleString()} • Lang: {d.language.toUpperCase()}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <span className="font-display text-xl font-bold text-agri-emerald">₹{d.grand_total}</span>
              <Link
                to={`/verify/${encodeURIComponent(d.number)}`}
                className="inline-flex min-h-[40px] items-center gap-1 rounded-full border border-agri-border px-3 text-xs font-semibold hover:border-agri-gold"
              >
                <ShieldCheck className="h-3.5 w-3.5 text-agri-emerald" /> Verify QR
              </Link>
              <Link
                to={`/app/invoices/${d.id}`}
                className="inline-flex min-h-[40px] items-center gap-1 rounded-full border border-agri-border px-3.5 text-xs font-semibold hover:border-agri-gold"
              >
                <ExternalLink className="h-3.5 w-3.5" /> Preview
              </Link>
              {d.signed_pdf_url && (
                <a
                  href={d.signed_pdf_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="agri-btn-pill min-h-[40px] px-4 py-2 text-xs"
                >
                  <FileDown className="h-4 w-4" /> Download PDF
                </a>
              )}
            </div>
          </div>
        ))}
        {!loading && docs.length === 0 && (
          <div className="agri-card p-8 text-center text-sm text-agri-muted">
            No documents match your filter yet. Complete a trade, early order, wallet top-up, shipment delivery, or store purchase to auto-generate one.
          </div>
        )}
      </div>
    </div>
  );
};
