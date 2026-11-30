import React, { useCallback, useEffect, useState } from 'react';
import { Building2, Gavel, Snowflake, TrendingUp } from 'lucide-react';

import { RoleBanner } from '../components/common/RoleBanner';
import { SimulationBadge } from '../components/common/SimulationBadge';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface CropLot {
  id: number;
  crop_name: string;
  quantity: number;
  unit: string;
  grade: string;
  location_name: string;
  minimum_price: number;
  current_highest_bid: number | null;
  is_perishable: boolean;
  days_to_harvest: number;
}

interface TradingOverview {
  active_bulk_lots_count: number;
  aggregated_early_order_demand: { crop_name: string; total_prebooked_kg: number; confirmed_kg: number; order_count: number }[];
  price_board: { crop_name: string; market_name: string; min_price: number; modal_price: number; max_price: number; unit: string; source_label: string }[];
  cold_storage_utilization_hint: string;
}

export const TradingCentrePage: React.FC = () => {
  const { user } = useAuth();
  const [overview, setOverview] = useState<TradingOverview | null>(null);
  const [lots, setLots] = useState<CropLot[]>([]);
  const [bidPrices, setBidPrices] = useState<Record<number, string>>({});
  const [msg, setMsg] = useState('');

  const load = useCallback(async () => {
    const [ovRes, lotsRes] = await Promise.all([
      api.get<TradingOverview>('/trading-centre/overview'),
      api.get<CropLot[]>('/crops', { params: { status_filter: 'active' } }),
    ]);
    setOverview(ovRes.data);
    setLots(lotsRes.data);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (!user || !overview) return null;

  const placeBulkBid = async (lot: CropLot) => {
    const amount = Number(bidPrices[lot.id] || (lot.current_highest_bid || lot.minimum_price) + 1);
    await api.post(`/crops/${lot.id}/bids`, { amount_per_unit: amount, quantity: lot.quantity });
    setMsg(`APMC Bulk Bid ₹${amount}/${lot.unit} placed on Lot #${lot.id} (${lot.crop_name})!`);
    load();
  };

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="APMC Trading Centre Hub"
        subtitle="Manage bulk farm lots, aggregated perishable cold-storage demand, and regional mandi price boards."
      />

      {msg && (
        <div className="rounded-xl border border-agri-emerald/40 bg-agri-emerald/15 p-3 text-sm font-semibold">
          {msg}
        </div>
      )}

      {/* Aggregated Early-Order Cold-Storage Demand */}
      <div className="agri-card space-y-3 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-display text-xl font-bold">
            <Snowflake className="h-5 w-5 text-agri-gold" /> Aggregated Early-Order Demand (Cold Storage Planning)
          </h2>
          <span className="text-xs text-agri-muted">{overview.cold_storage_utilization_hint}</span>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          {overview.aggregated_early_order_demand.map((d) => (
            <div key={d.crop_name} className="rounded-xl border border-agri-border bg-agri-bg/50 p-4">
              <p className="font-display text-lg font-bold">{d.crop_name}</p>
              <p className="text-sm font-bold text-agri-emerald">{d.total_prebooked_kg} kg total pre-booked</p>
              <p className="text-xs text-agri-muted">
                Confirmed: {d.confirmed_kg} kg • {d.order_count} order(s)
              </p>
            </div>
          ))}
          {overview.aggregated_early_order_demand.length === 0 && (
            <p className="text-xs text-agri-muted">No perishable early orders queued yet.</p>
          )}
        </div>
      </div>

      {/* Active Lots & Bulk Bidding */}
      <div className="agri-card space-y-3 p-5">
        <h2 className="flex items-center gap-2 font-display text-xl font-bold">
          <Building2 className="h-5 w-5 text-agri-emerald" /> Active Farm Lots & APMC Bulk Bidding ({lots.length})
        </h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {lots.map((lot) => {
            const suggested = (lot.current_highest_bid || lot.minimum_price) + 1;
            return (
              <div key={lot.id} className="flex flex-col justify-between gap-3 rounded-xl border border-agri-border p-4">
                <div>
                  <div className="flex items-center justify-between">
                    <span className="font-display text-lg font-bold">#{lot.id} {lot.crop_name}</span>
                    <span className="rounded-full bg-agri-gold/20 px-2.5 py-0.5 text-xs font-bold">
                      {lot.quantity} {lot.unit} • Grade {lot.grade}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-agri-muted">
                    {lot.location_name} • Min ₹{lot.minimum_price}/{lot.unit} • Highest: {lot.current_highest_bid ? `₹${lot.current_highest_bid}` : 'None'}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    step="0.5"
                    value={bidPrices[lot.id] ?? String(suggested)}
                    onChange={(e) => setBidPrices((prev) => ({ ...prev, [lot.id]: e.target.value }))}
                    className="min-h-[42px] w-28 rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm font-bold"
                  />
                  <button type="button" onClick={() => placeBulkBid(lot)} className="agri-btn-pill flex-1 text-xs">
                    <Gavel className="h-4 w-4" /> Place APMC Bulk Bid
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Price Board */}
      <div className="agri-card space-y-3 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-display text-xl font-bold">
            <TrendingUp className="h-5 w-5 text-agri-gold" /> Regional APMC Mandi Price Board
          </h2>
          <SimulationBadge label="Agmarknet / eNAM Simulated" />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-agri-border text-agri-muted">
                <th className="py-2">Crop</th>
                <th className="py-2">Market</th>
                <th className="py-2">Min (₹)</th>
                <th className="py-2">Modal (₹)</th>
                <th className="py-2">Max (₹)</th>
              </tr>
            </thead>
            <tbody>
              {overview.price_board.map((row) => (
                <tr key={`${row.crop_name}-${row.market_name}`} className="border-b border-agri-border/50">
                  <td className="py-2.5 font-bold">{row.crop_name}</td>
                  <td className="py-2.5">{row.market_name}</td>
                  <td className="py-2.5">₹{row.min_price}</td>
                  <td className="py-2.5 font-bold text-agri-emerald">₹{row.modal_price}/{row.unit}</td>
                  <td className="py-2.5">₹{row.max_price}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
