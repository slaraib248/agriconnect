import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, ShieldCheck, Sprout } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';

import { SimulationBadge } from '../components/common/SimulationBadge';
import api from '../services/api';

interface VerifyPayload {
  authentic: boolean;
  number: string;
  doc_type: string;
  doc_type_label: string;
  financial_year: string;
  status: string;
  issued_at: string;
  issuer_masked: string;
  recipient_masked: string;
  grand_total: string;
  currency: string;
  sha256_prefix: string;
  sha256: string;
  is_simulated: boolean;
  sandbox_stamp?: string;
}

export const VerifyDocumentPage: React.FC = () => {
  const params = useParams();
  const rawNumber = params['*'] || params.invoiceNo || '';
  const decoded = decodeURIComponent(rawNumber);
  const [data, setData] = useState<VerifyPayload | null>(null);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (!decoded) return;
    api
      .get<VerifyPayload>(`/verify/${decoded}`)
      .then((res) => setData(res.data))
      .catch(() => setErr('Document number not found or verification unavailable.'));
  }, [decoded]);

  return (
    <div className="min-h-screen bg-agri-bg px-4 py-12 text-agri-ink">
      <div className="mx-auto max-w-xl space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-agri-chrome text-[#e8b24a]">
              <Sprout className="h-5 w-5" />
            </div>
            <div>
              <p className="font-display text-lg font-bold">AgriConnect AI</p>
              <p className="text-xs text-agri-muted">Public Document Authenticity Registry</p>
            </div>
          </div>
          <Link to="/login" className="agri-btn-gold px-4 py-2 text-xs">
            Portal Login
          </Link>
        </div>

        {err ? (
          <div className="agri-card space-y-2 border-l-4 border-l-agri-danger p-6">
            <div className="flex items-center gap-2 text-agri-danger">
              <AlertTriangle className="h-5 w-5" />
              <h1 className="font-display text-xl font-bold">Verification Failed</h1>
            </div>
            <p className="text-sm text-agri-muted">{err}</p>
          </div>
        ) : data ? (
          <div className="agri-card space-y-4 border-t-4 border-t-agri-emerald p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-agri-emerald">
                <CheckCircle2 className="h-6 w-6" />
                <h1 className="font-display text-2xl font-bold">Authentic Document</h1>
              </div>
              {data.sandbox_stamp && <SimulationBadge label={data.sandbox_stamp} />}
            </div>

            <dl className="space-y-2 rounded-xl border border-agri-border bg-agri-bg/50 p-4 text-sm">
              <div className="flex justify-between"><dt className="text-agri-muted">Document Number</dt><dd className="font-bold">{data.number}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Document Type</dt><dd className="font-semibold">{data.doc_type_label}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Financial Year</dt><dd>{data.financial_year}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Issued At</dt><dd>{new Date(data.issued_at).toLocaleString()}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Status</dt><dd className="font-bold uppercase text-agri-emerald">{data.status}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Issuer (Masked)</dt><dd>{data.issuer_masked}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Recipient (Masked)</dt><dd>{data.recipient_masked}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Grand Total</dt><dd className="font-display text-lg font-bold text-agri-emerald">₹{data.grand_total}</dd></div>
            </dl>

            <div className="rounded-xl border border-agri-border p-3 text-xs text-agri-muted">
              <p className="flex items-center gap-1.5 font-bold text-agri-ink">
                <ShieldCheck className="h-4 w-4 text-agri-emerald" /> SHA-256 Digest Verified
              </p>
              <p className="mt-1 break-all font-mono text-[11px]">{data.sha256}</p>
              <p className="mt-1">Only limited non-sensitive verification details are displayed publicly.</p>
            </div>
          </div>
        ) : (
          <div className="agri-card p-6 text-center text-sm text-agri-muted">Verifying document authenticity...</div>
        )}
      </div>
    </div>
  );
};
