import React, { useCallback, useEffect, useState } from 'react';
import { ArrowLeft, FileDown, QrCode, Send, ShieldCheck } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';

import { SimulationBadge } from '../components/common/SimulationBadge';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface DocDetail {
  id: number;
  doc_type: string;
  doc_type_label: string;
  number: string;
  financial_year: string;
  issuer: { name: string; role: string; mobile: string; address: string; gstin?: string };
  recipient: { name: string; role: string; mobile: string; address: string; gstin?: string };
  subtotal: string;
  tax_total: string;
  discount: string;
  fee: string;
  advance_adjusted: string;
  round_off: string;
  grand_total: string;
  status: string;
  language: string;
  sandbox_stamp: boolean;
  sha256: string;
  qr_payload: string;
  parent_number?: string;
  issued_at: string;
  signed_pdf_url?: string;
  metadata_json: Record<string, unknown>;
  items: {
    id: number;
    description: string;
    hsn_code: string;
    qty: string;
    unit: string;
    rate: string;
    tax_rate: string;
    tax_amount: string;
    amount: string;
  }[];
}

export const InvoiceDetailPage: React.FC = () => {
  const { id } = useParams();
  const { user } = useAuth();
  const [doc, setDoc] = useState<DocDetail | null>(null);
  const [pdfLang, setPdfLang] = useState('en');
  const [msg, setMsg] = useState('');

  const load = useCallback(async () => {
    if (!id) return;
    const res = await api.get<DocDetail>(`/documents/${id}`);
    setDoc(res.data);
    setPdfLang(res.data.language || 'en');
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  if (!user || !doc) return null;

  const pdfHref = doc.signed_pdf_url ? `${doc.signed_pdf_url}&lang=${pdfLang}` : '#';

  const handleResend = async () => {
    await api.post(`/documents/${doc.id}/resend`);
    setMsg('Notification & optional email hook re-sent to recipient.');
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link to="/app/invoices" className="inline-flex items-center gap-1.5 text-sm font-semibold text-agri-emerald">
          <ArrowLeft className="h-4 w-4" /> Back to Invoices
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={pdfLang}
            onChange={(e) => setPdfLang(e.target.value)}
            aria-label="PDF language"
            className="min-h-[42px] rounded-xl border border-agri-border bg-agri-card px-3 text-xs font-semibold"
          >
            <option value="en">PDF Language: English</option>
            <option value="kn">PDF Language: ಕನ್ನಡ (Kannada)</option>
            <option value="hi">PDF Language: हिन्दी (Hindi)</option>
            <option value="bilingual">Bilingual (English + Regional)</option>
          </select>
          <button type="button" onClick={handleResend} className="agri-btn-gold px-4 py-2 text-xs">
            <Send className="h-3.5 w-3.5" /> Resend Alert
          </button>
          <a href={pdfHref} target="_blank" rel="noopener noreferrer" className="agri-btn-pill px-5 py-2 text-xs">
            <FileDown className="h-4 w-4" /> Download PDF ({pdfLang.toUpperCase()})
          </a>
        </div>
      </div>

      {msg && (
        <div className="rounded-xl border border-agri-emerald/40 bg-agri-emerald/15 p-3 text-sm font-semibold">
          {msg}
        </div>
      )}

      {/* Branded Document Preview Card */}
      <div className="agri-card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b-4 border-b-agri-gold bg-agri-chrome p-6 text-[#efe9d6]">
          <div>
            <p className="font-display text-2xl font-bold text-white">AgriConnect AI</p>
            <p className="text-xs text-[#e8b24a]">From Farm to Market, Smarter and Faster • Immutable Record</p>
          </div>
          <div className="text-right">
            <p className="font-display text-xl font-bold text-white">{doc.doc_type_label}</p>
            <p className="text-sm font-semibold text-[#e8b24a]">{doc.number}</p>
            {doc.sandbox_stamp && (
              <span className="mt-1 inline-block rounded-full border border-[#e06c5c] bg-[#b23a2b]/20 px-3 py-0.5 text-[10px] font-bold text-white">
                SANDBOX / DEMO – NOT A TAX DOCUMENT
              </span>
            )}
          </div>
        </div>

        <div className="space-y-6 p-6">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-xl border border-agri-border bg-agri-bg/50 p-4 text-sm">
              <p className="text-xs font-bold uppercase text-agri-emerald">Issued By (Seller / Issuer)</p>
              <p className="mt-1 font-display text-lg font-bold">{doc.issuer.name}</p>
              <p className="text-xs text-agri-muted">Role: {doc.issuer.role} • +91 {doc.issuer.mobile}</p>
              <p className="text-xs text-agri-muted">{doc.issuer.address}</p>
              {doc.issuer.gstin && <p className="text-xs font-semibold">GSTIN: {doc.issuer.gstin}</p>}
            </div>
            <div className="rounded-xl border border-agri-border bg-agri-bg/50 p-4 text-sm">
              <p className="text-xs font-bold uppercase text-agri-emerald">Billed To (Recipient)</p>
              <p className="mt-1 font-display text-lg font-bold">{doc.recipient.name}</p>
              <p className="text-xs text-agri-muted">Role: {doc.recipient.role} • +91 {doc.recipient.mobile}</p>
              <p className="text-xs text-agri-muted">{doc.recipient.address}</p>
              {doc.recipient.gstin && <p className="text-xs font-semibold">GSTIN: {doc.recipient.gstin}</p>}
            </div>
          </div>

          <div className="flex flex-wrap justify-between gap-2 rounded-xl border border-agri-border px-4 py-3 text-xs">
            <span><strong>FY:</strong> {doc.financial_year}</span>
            <span><strong>Issued:</strong> {new Date(doc.issued_at).toLocaleString()}</span>
            <span><strong>Status:</strong> {doc.status.toUpperCase()}</span>
            {doc.parent_number && <span><strong>Linked Parent:</strong> {doc.parent_number}</span>}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-agri-border text-xs text-agri-muted">
                  <th className="py-2">Description</th>
                  <th className="py-2">HSN</th>
                  <th className="py-2 text-right">Qty</th>
                  <th className="py-2 text-right">Rate</th>
                  <th className="py-2 text-right">Tax %</th>
                  <th className="py-2 text-right">Amount (₹)</th>
                </tr>
              </thead>
              <tbody>
                {doc.items.map((it) => (
                  <tr key={it.id} className="border-b border-agri-border/50">
                    <td className="py-2.5 font-semibold">{it.description}</td>
                    <td className="py-2.5 text-xs text-agri-muted">{it.hsn_code}</td>
                    <td className="py-2.5 text-right">{it.qty} {it.unit}</td>
                    <td className="py-2.5 text-right">₹{it.rate}</td>
                    <td className="py-2.5 text-right">{it.tax_rate}%</td>
                    <td className="py-2.5 text-right font-bold">₹{it.amount}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid gap-6 sm:grid-cols-2">
            <div className="space-y-2 rounded-xl border border-agri-border bg-agri-bg/50 p-4 text-xs">
              <div className="flex items-center gap-2 font-bold text-agri-emerald">
                <QrCode className="h-4 w-4" /> QR & SHA-256 Verification
              </div>
              <p className="break-all font-mono text-[11px] text-agri-muted">SHA-256: {doc.sha256}</p>
              <p className="text-agri-muted">
                <strong>Amount in Words:</strong> {String(doc.metadata_json?.amount_in_words || '')}
              </p>
              <Link
                to={`/verify/${encodeURIComponent(doc.number)}`}
                className="inline-flex items-center gap-1 font-bold text-agri-emerald underline"
              >
                <ShieldCheck className="h-3.5 w-3.5" /> Open Public Verification Page
              </Link>
            </div>

            <div className="space-y-1.5 rounded-xl border border-agri-border p-4 text-sm">
              <div className="flex justify-between"><span>Subtotal</span><span>₹{doc.subtotal}</span></div>
              <div className="flex justify-between"><span>Tax Total</span><span>₹{doc.tax_total}</span></div>
              <div className="flex justify-between"><span>Discount</span><span>-₹{doc.discount}</span></div>
              <div className="flex justify-between"><span>Platform Fee</span><span>₹{doc.fee}</span></div>
              {Number(doc.advance_adjusted) > 0 && (
                <div className="flex justify-between font-semibold text-agri-emerald">
                  <span>Less: Early-Order Advance Paid</span>
                  <span>-₹{doc.advance_adjusted}</span>
                </div>
              )}
              <div className="flex justify-between"><span>Round Off</span><span>₹{doc.round_off}</span></div>
              <div className="flex justify-between border-t border-agri-border pt-2 font-display text-xl font-bold text-agri-emerald">
                <span>Grand Total</span>
                <span>₹{doc.grand_total}</span>
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between text-xs text-agri-muted">
            <span>Farmer registration & marketplace usage fee is always ₹0.00.</span>
            <SimulationBadge label="Immutable Document Record" />
          </div>
        </div>
      </div>
    </div>
  );
};
