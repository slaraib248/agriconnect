import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, ArrowDownLeft, ArrowUpRight, PlusCircle, Receipt, Wallet } from 'lucide-react';

import { DocDownloadPill } from '../components/common/DocDownloadPill';
import { RoleBanner } from '../components/common/RoleBanner';
import { SimulationBadge } from '../components/common/SimulationBadge';
import { StatCard } from '../components/common/StatCard';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface WalletData {
  available_balance: number;
  held_balance: number;
  low_balance_threshold: number;
  is_low_balance: boolean;
  transactions: {
    id: number;
    tx_type: string;
    amount: number;
    balance_after: number;
    gateway_label: string;
    receipt_no: string;
    notes: string;
    created_at: string;
  }[];
}

interface PendingTrade {
  id: number;
  buyer_id: number;
  farmer_id: number;
  crop_name: string;
  quantity: number;
  unit: string;
  gross_amount: number;
  payment_status: string;
  receipt_code: string;
}

export const WalletPage: React.FC = () => {
  const { user } = useAuth();
  const [wallet, setWallet] = useState<WalletData | null>(null);
  const [trades, setTrades] = useState<PendingTrade[]>([]);
  const [topupAmt, setTopupAmt] = useState('5000');
  const [txFilter, setTxFilter] = useState<'all' | 'topup' | 'hold' | 'refund' | 'debit' | 'payout'>('all');
  const [selectedReceipt, setSelectedReceipt] = useState<WalletData['transactions'][number] | null>(null);
  const [msg, setMsg] = useState('');

  const load = useCallback(async () => {
    const [wRes, tRes] = await Promise.all([api.get<WalletData>('/wallets/me'), api.get<PendingTrade[]>('/transactions')]);
    setWallet(wRes.data);
    setTrades(tRes.data);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (!user || !wallet) return null;

  const handleTopup = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await api.post('/wallets/topup', { amount: Number(topupAmt) });
    setMsg(`Sandbox top-up ₹${res.data.amount} complete! Receipt: ${res.data.receipt_no}`);
    load();
  };

  const handlePayTrade = async (txId: number) => {
    const res = await api.post(`/wallets/pay-transaction/${txId}`);
    setMsg(`Trade ${res.data.trade_receipt} settled via Sandbox Wallet! Receipt: ${res.data.wallet_receipt}`);
    load();
  };

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Prepaid Sandbox Wallet"
        subtitle="Manage escrow holds, instant settlements, receipts, and simulated gateway top-ups."
      />

      {wallet.is_low_balance && (
        <div className="flex items-center gap-2 rounded-2xl border border-agri-danger/50 bg-agri-danger/10 p-4 text-sm font-semibold text-agri-danger">
          <AlertTriangle className="h-5 w-5" />
          Low-Balance Alert: Available wallet balance is below ₹{wallet.low_balance_threshold}.
        </div>
      )}

      {msg && (
        <div className="rounded-xl border border-agri-emerald/40 bg-agri-emerald/15 p-3 text-sm font-semibold">
          {msg}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          title="Available Balance"
          value={`₹${wallet.available_balance.toLocaleString('en-IN')}`}
          subtitle="Ready for bids & settlements"
          icon={<Wallet className="h-6 w-6" />}
        />
        <StatCard
          title="20% Early-Order Escrow Held"
          value={`₹${wallet.held_balance.toLocaleString('en-IN')}`}
          subtitle="Auto-refunded if harvest fails"
          icon={<ArrowUpRight className="h-6 w-6" />}
        />
        <div className="agri-stat-card flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase text-agri-muted">Sandbox Gateway</span>
            <SimulationBadge label="Simulated" />
          </div>
          <form onSubmit={handleTopup} className="flex gap-2">
            <input
              type="number"
              min="100"
              value={topupAmt}
              onChange={(e) => setTopupAmt(e.target.value)}
              className="min-h-[44px] w-full rounded-xl border border-agri-border bg-agri-bg/50 px-3 text-sm font-bold"
            />
            <button type="submit" className="agri-btn-gold shrink-0 px-4 text-xs">
              <PlusCircle className="h-4 w-4" /> Add Money
            </button>
          </form>
        </div>
      </div>

      {/* Pending Settlements */}
      {trades.some((t) => t.payment_status !== 'paid') && (
        <div className="agri-card p-5">
          <h2 className="font-display text-xl font-bold">Pending Trade Settlements</h2>
          <div className="mt-3 space-y-2">
            {trades
              .filter((t) => t.payment_status !== 'paid')
              .map((t) => (
                <div key={t.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-agri-border p-4">
                  <div>
                    <p className="font-bold">
                      {t.receipt_code} — {t.crop_name} ({t.quantity} {t.unit})
                    </p>
                    <p className="text-xs text-agri-muted">Status: {t.payment_status}</p>
                  </div>
                  {user.id === t.buyer_id ? (
                    <button type="button" onClick={() => handlePayTrade(t.id)} className="agri-btn-pill text-xs">
                      Pay ₹{t.gross_amount} from Wallet
                    </button>
                  ) : (
                    <span className="rounded-full bg-agri-gold/20 px-3 py-1 text-xs font-semibold">
                      Awaiting Buyer Payment (₹{t.gross_amount})
                    </span>
                  )}
                </div>
              ))}
          </div>
        </div>
      )}

      {/* Wallet Ledger */}
      <div className="agri-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-display text-xl font-bold">
            <Receipt className="h-5 w-5 text-agri-gold" /> Wallet Receipts & Ledger
          </h2>
          <div className="flex flex-wrap gap-1.5">
            {(['all', 'topup', 'hold', 'refund', 'debit', 'payout'] as const).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setTxFilter(f)}
                className={`rounded-full px-3 py-1 text-xs font-semibold capitalize ${
                  txFilter === f ? 'bg-agri-primary text-white' : 'border border-agri-border bg-agri-bg/50'
                }`}
              >
                {f}
              </button>
            ))}
          </div>
        </div>
        <div className="mt-3 space-y-2">
          {wallet.transactions
            .filter((tx) => txFilter === 'all' || tx.tx_type === txFilter)
            .map((tx) => (
              <div key={tx.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-agri-border px-4 py-3 text-sm">
                <div className="flex items-center gap-3">
                  <ArrowDownLeft className="h-4 w-4 text-agri-emerald" />
                  <div>
                    <p className="font-semibold">
                      {tx.tx_type.toUpperCase()} • {tx.receipt_no}
                    </p>
                    <p className="text-xs text-agri-muted">
                      {tx.notes} • {tx.gateway_label}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-3 text-right">
                  <div>
                    <p className="font-bold">₹{tx.amount}</p>
                    <p className="text-[11px] text-agri-muted">Bal: ₹{tx.balance_after}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedReceipt(tx)}
                    className="rounded-full border border-agri-border px-3 py-1 text-xs font-semibold hover:border-agri-gold"
                  >
                    Receipt
                  </button>
                  <DocDownloadPill label="PDF" queryParams={{ wallet_transaction_id: tx.id }} />
                </div>
              </div>
            ))}
        </div>
      </div>

      {selectedReceipt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="agri-card w-full max-w-md space-y-3 p-6 shadow-2xl">
            <div className="flex items-center justify-between border-b border-agri-border pb-3">
              <h3 className="font-display text-xl font-bold">Sandbox Wallet Receipt</h3>
              <SimulationBadge label="Simulated Gateway" />
            </div>
            <dl className="space-y-1.5 text-sm">
              <div className="flex justify-between"><dt className="text-agri-muted">Receipt No</dt><dd className="font-bold">{selectedReceipt.receipt_no}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Type</dt><dd className="font-semibold uppercase">{selectedReceipt.tx_type}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Amount</dt><dd className="font-bold text-agri-emerald">₹{selectedReceipt.amount}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Balance After</dt><dd className="font-semibold">₹{selectedReceipt.balance_after}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Channel</dt><dd>{selectedReceipt.gateway_label}</dd></div>
              <div className="flex justify-between"><dt className="text-agri-muted">Date</dt><dd>{new Date(selectedReceipt.created_at).toLocaleString()}</dd></div>
              <div className="pt-1 text-xs text-agri-muted">{selectedReceipt.notes}</div>
            </dl>
            <button type="button" onClick={() => setSelectedReceipt(null)} className="agri-btn-pill w-full text-xs">
              Close Receipt
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
