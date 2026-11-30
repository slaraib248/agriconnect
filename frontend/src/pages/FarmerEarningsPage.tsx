import React, { useCallback, useEffect, useState } from 'react';
import { ArrowDownLeft, CheckCircle2, Clock, FileText, IndianRupee, ShieldCheck } from 'lucide-react';
import { Link } from 'react-router-dom';

import { DocDownloadPill } from '../components/common/DocDownloadPill';
import { RoleBanner } from '../components/common/RoleBanner';
import { StatCard } from '../components/common/StatCard';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface TradeRecord {
  id: number;
  buyer_id: number;
  farmer_id: number;
  crop_name: string;
  quantity: number;
  unit: string;
  gross_amount: number;
  net_farmer_payout: number;
  platform_fee: number;
  payment_status: string;
  receipt_code: string;
  created_at: string;
}

export const FarmerEarningsPage: React.FC = () => {
  const { user } = useAuth();
  const [trades, setTrades] = useState<TradeRecord[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get<TradeRecord[]>('/transactions');
      setTrades(res.data);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (!user) return null;

  const paidTrades = trades.filter((t) => t.payment_status === 'paid');
  const pendingTrades = trades.filter((t) => t.payment_status !== 'paid');
  const totalReceived = paidTrades.reduce((sum, t) => sum + (t.net_farmer_payout || t.gross_amount), 0);
  const totalPending = pendingTrades.reduce((sum, t) => sum + (t.net_farmer_payout || t.gross_amount), 0);

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Earnings & Payments"
        subtitle="Read-only record of buyer payouts received, pending settlements, and tax/sales invoices. Farmers pay ₹0 platform fees."
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          title="Payments Received"
          value={`₹${totalReceived.toLocaleString('en-IN')}`}
          subtitle={`${paidTrades.length} settled trade(s)`}
          icon={<IndianRupee className="h-6 w-6" />}
        />
        <StatCard
          title="Awaiting Buyer Settlement"
          value={`₹${totalPending.toLocaleString('en-IN')}`}
          subtitle={`${pendingTrades.length} pending trade(s)`}
          icon={<Clock className="h-6 w-6" />}
        />
        <StatCard
          title="Farmer Platform Fee"
          value="₹0 (Always FREE)"
          subtitle="Zero commission or top-up required"
          icon={<ShieldCheck className="h-6 w-6" />}
        />
      </div>

      {/* Pending Buyer Settlements */}
      {pendingTrades.length > 0 && (
        <div className="agri-card p-5">
          <h2 className="font-display text-xl font-bold">Awaiting Buyer Payment</h2>
          <div className="mt-3 space-y-2">
            {pendingTrades.map((t) => (
              <div key={t.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-agri-border p-4 text-sm">
                <div>
                  <p className="font-bold">
                    {t.receipt_code} — {t.crop_name} ({t.quantity} {t.unit})
                  </p>
                  <p className="text-xs text-agri-muted">Payout status: {t.payment_status}</p>
                </div>
                <span className="rounded-full bg-agri-gold/20 px-3 py-1 text-xs font-semibold">
                  Expected Payout: ₹{(t.net_farmer_payout || t.gross_amount).toLocaleString('en-IN')}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Settled Payouts & Invoices */}
      <div className="agri-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-display text-xl font-bold">
            <FileText className="h-5 w-5 text-agri-gold" /> Payout History &amp; Invoices
          </h2>
          <Link to="/app/invoices" className="agri-pill-btn border border-agri-border text-xs font-semibold">
            View All Invoices →
          </Link>
        </div>

        {loading ? (
          <p className="mt-4 text-sm text-agri-muted">Loading earnings...</p>
        ) : paidTrades.length === 0 ? (
          <p className="mt-4 text-sm text-agri-muted">No settled buyer payouts yet. Once a buyer settles an accepted bid, your payout and sales invoice will appear here.</p>
        ) : (
          <div className="mt-3 space-y-2">
            {paidTrades.map((t) => (
              <div key={t.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-agri-border px-4 py-3 text-sm">
                <div className="flex items-center gap-3">
                  <ArrowDownLeft className="h-4 w-4 text-agri-emerald" />
                  <div>
                    <p className="font-semibold">
                      {t.crop_name} ({t.quantity} {t.unit}) • {t.receipt_code}
                    </p>
                    <p className="text-xs text-agri-muted">
                      <CheckCircle2 className="mr-1 inline h-3.5 w-3.5 text-agri-emerald" />
                      Paid • {new Date(t.created_at).toLocaleDateString()}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <span className="font-bold text-agri-emerald">+₹{(t.net_farmer_payout || t.gross_amount).toLocaleString('en-IN')}</span>
                  <DocDownloadPill label="Invoice PDF" queryParams={{ transaction_id: t.id }} />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
