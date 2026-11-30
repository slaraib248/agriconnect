import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Snowflake, Timer, XCircle } from 'lucide-react';

import { DocDownloadPill } from '../components/common/DocDownloadPill';
import { RoleBanner } from '../components/common/RoleBanner';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface EarlyOrderItem {
  id: number;
  listing_id: number;
  crop_name: string;
  unit: string;
  location_name: string;
  buyer_name: string;
  farmer_name: string;
  quantity: number;
  locked_price_per_unit: number;
  total_amount: number;
  advance_amount: number;
  harvest_date: string;
  days_to_harvest: number;
  status: string;
}

interface AggregatedDemand {
  crop_name: string;
  total_prebooked_kg: number;
  confirmed_kg: number;
  order_count: number;
}

export const EarlyOrdersPage: React.FC = () => {
  const { user } = useAuth();
  const [orders, setOrders] = useState<EarlyOrderItem[]>([]);
  const [tcDemand, setTcDemand] = useState<AggregatedDemand[]>([]);
  const [message, setMessage] = useState('');

  const load = useCallback(async () => {
    if (!user) return;
    const res = await api.get<EarlyOrderItem[]>('/early-orders');
    setOrders(res.data);
    if (user.role === 'trading_centre' || user.role === 'admin') {
      const tc = await api.get('/trading-centre/overview');
      setTcDemand(tc.data.aggregated_early_order_demand || []);
    }
  }, [user]);

  useEffect(() => {
    load();
  }, [load]);

  if (!user) return null;

  const act = async (id: number, action: 'confirm' | 'reject' | 'harvest-failed' | 'cancel') => {
    const res = await api.post(`/early-orders/${id}/${action}`);
    setMessage(
      action === 'confirm'
        ? `Early order #${id} confirmed (+${res.data.points_awarded} loyalty points)!`
        : `Early order #${id} cancelled & ₹${res.data.refunded_amount} advance refunded (${res.data.receipt_no}).`
    );
    load();
  };

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Perishable Early Orders"
        subtitle="Pre-book upcoming perishable harvests with 20% wallet escrow and automatic failure refunds."
      />

      {message && (
        <div className="rounded-xl border border-agri-emerald/40 bg-agri-emerald/15 p-3 text-sm font-semibold">
          {message}
        </div>
      )}

      {tcDemand.length > 0 && (
        <div className="agri-card p-5">
          <h2 className="flex items-center gap-2 font-display text-xl font-bold">
            <Snowflake className="h-5 w-5 text-agri-gold" /> Aggregated Early-Order Cold-Storage Demand
          </h2>
          <div className="mt-3 grid gap-3 sm:grid-cols-3">
            {tcDemand.map((d) => (
              <div key={d.crop_name} className="rounded-xl border border-agri-border bg-agri-bg/50 p-4">
                <p className="font-display text-lg font-bold">{d.crop_name}</p>
                <p className="text-sm font-semibold text-agri-emerald">{d.total_prebooked_kg} kg total pre-booked</p>
                <p className="text-xs text-agri-muted">
                  Confirmed: {d.confirmed_kg} kg across {d.order_count} order(s)
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid gap-4">
        {orders.map((eo) => (
          <div key={eo.id} className="agri-card flex flex-wrap items-center justify-between gap-4 p-5">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <Timer className="h-4 w-4 text-agri-gold" />
                <span className="font-display text-lg font-bold">
                  #{eo.id} {eo.crop_name} ({eo.quantity} {eo.unit})
                </span>
                <span className="rounded-full bg-agri-gold/20 px-2.5 py-0.5 text-xs font-bold uppercase">
                  {eo.status}
                </span>
              </div>
              <p className="mt-1 text-xs text-agri-muted">
                Farmer: {eo.farmer_name} • Buyer: {eo.buyer_name} • Harvest: {eo.harvest_date} ({eo.days_to_harvest}d)
              </p>
              <p className="mt-1 text-sm font-semibold">
                Locked ₹{eo.locked_price_per_unit}/{eo.unit} • Total ₹{eo.total_amount} • 20% Escrow Held: ₹{eo.advance_amount}
              </p>
              <div className="mt-2">
                <DocDownloadPill label="Advance / Credit Note PDF" queryParams={{ early_order_id: eo.id }} />
              </div>
            </div>

            {user.role === 'farmer' && eo.status === 'pending_farmer' && (
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => act(eo.id, 'confirm')}
                  className="agri-btn-pill text-xs"
                >
                  <CheckCircle2 className="h-4 w-4" /> Confirm (+30 pts)
                </button>
                <button
                  type="button"
                  onClick={() => act(eo.id, 'reject')}
                  className="inline-flex min-h-[48px] items-center gap-1 rounded-full bg-[#b23a2b] px-4 text-xs font-bold text-white"
                >
                  <XCircle className="h-4 w-4" /> Reject & Refund
                </button>
              </div>
            )}

            {user.role === 'farmer' && eo.status === 'confirmed' && (
              <button
                type="button"
                onClick={() => act(eo.id, 'harvest-failed')}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-agri-danger px-4 text-xs font-semibold text-agri-danger"
              >
                <AlertTriangle className="h-4 w-4" /> Report Harvest Failure (Refund 20%)
              </button>
            )}

            {user.role === 'buyer' && eo.status === 'pending_farmer' && (
              <button
                type="button"
                onClick={() => act(eo.id, 'cancel')}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-agri-danger px-4 text-xs font-semibold text-agri-danger"
              >
                <XCircle className="h-4 w-4" /> Cancel & Refund 20%
              </button>
            )}
          </div>
        ))}
        {orders.length === 0 && (
          <div className="agri-card p-6 text-center text-sm text-agri-muted">
            No perishable early orders yet. Pre-book any perishable listing from the Marketplace.
          </div>
        )}
      </div>
    </div>
  );
};
