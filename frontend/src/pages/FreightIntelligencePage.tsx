import React, { useEffect, useState } from 'react';
import { Snowflake, TrendingUp, Truck } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import { RoleBanner } from '../components/common/RoleBanner';
import { SimulationBadge } from '../components/common/SimulationBadge';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface FreightIntel {
  route_demand: { route: string; distance_km: number; weekly_loads: number; demand_level: string; est_freight_inr: number }[];
  rate_card: { vehicle_type: string; label: string; base_fare: number; rate_per_km: number; capacity_kg: number; refrigerated: boolean }[];
  open_requests_count: number;
  live_open_requests?: { id: number; product_summary: string; pickup_address: string; delivery_address: string; weight_kg: number; requires_refrigeration: boolean; estimated_charge: number; status: string }[];
  perishable_early_order_loads: { early_order_id: number; crop_name: string; origin: string; quantity_kg: number; harvest_date: string; status: string }[];
  four_week_load_forecast: { week: string; projected_loads: number; cold_chain_loads: number; demand_level: string }[];
  recommendations: string[];
  dataset_attribution?: string;
  is_simulated_dataset?: boolean;
}

export const FreightIntelligencePage: React.FC = () => {
  const { user } = useAuth();
  const [data, setData] = useState<FreightIntel | null>(null);

  useEffect(() => {
    api.get<FreightIntel>('/logistics/freight-intelligence').then((res) => setData(res.data));
  }, []);

  if (!user || !data) return null;

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Logistics Freight Intelligence"
        subtitle="Route load demand, per-km rate cards, perishable cold-chain loads, and 4-week fleet positioning."
      />

      <div className="flex justify-end">
        {data.is_simulated_dataset === false && data.dataset_attribution ? (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-agri-emerald/40 bg-agri-emerald/15 px-3 py-1 text-xs font-bold text-agri-forest dark:text-emerald-200">
            {data.dataset_attribution}
          </span>
        ) : (
          <SimulationBadge label={data.dataset_attribution || 'Simulated Freight Analytics'} />
        )}
      </div>

      {/* Recommendations */}
      <div className="agri-card border-l-4 border-l-agri-gold p-5">
        <h2 className="flex items-center gap-2 font-display text-xl font-bold">
          <TrendingUp className="h-5 w-5 text-agri-gold" /> Fleet Positioning Recommendations
        </h2>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm">
          {data.recommendations.map((rec) => (
            <li key={rec}>{rec}</li>
          ))}
        </ul>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* 4-Week Load Forecast */}
        <div className="agri-card p-5">
          <h3 className="font-display text-lg font-bold">4-Week Freight Load Forecast (scikit-learn)</h3>
          <div className="mt-4 h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.four_week_load_forecast}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis dataKey="week" />
                <YAxis />
                <Tooltip />
                <Legend />
                <Bar dataKey="projected_loads" name="Total Loads" fill="#2e8b57" radius={[6, 6, 0, 0]} />
                <Bar dataKey="cold_chain_loads" name="Cold-Chain Loads" fill="#d99a1e" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Route Demand */}
        <div className="agri-card p-5">
          <h3 className="flex items-center gap-2 font-display text-lg font-bold">
            <Truck className="h-5 w-5 text-agri-emerald" /> Corridor Route Demand
          </h3>
          <div className="mt-3 space-y-2.5">
            {data.route_demand.map((r) => (
              <div key={r.route} className="flex items-center justify-between rounded-xl border border-agri-border p-3 text-sm">
                <div>
                  <p className="font-bold">{r.route}</p>
                  <p className="text-xs text-agri-muted">
                    {r.distance_km} km • {r.weekly_loads} loads/wk
                  </p>
                </div>
                <div className="text-right">
                  <p className="font-bold text-agri-emerald">Est. ₹{r.est_freight_inr}</p>
                  <span className="rounded-full bg-agri-gold/20 px-2 py-0.5 text-[11px] font-bold">
                    {r.demand_level}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Live Open Requests */}
      <div className="agri-card p-5">
        <h3 className="font-display text-lg font-bold">
          Live Open Freight Requests ({data.live_open_requests?.length ?? data.open_requests_count})
        </h3>
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {(data.live_open_requests || []).map((req) => (
            <div key={req.id} className="flex items-center justify-between rounded-xl border border-agri-border p-3 text-xs">
              <div>
                <p className="font-bold">Shipment #{req.id} • {req.product_summary}</p>
                <p className="text-agri-muted">
                  {req.pickup_address} → {req.delivery_address} • {req.weight_kg} kg {req.requires_refrigeration ? '• Cold-Chain' : ''}
                </p>
              </div>
              <div className="text-right">
                <p className="font-bold text-agri-emerald">₹{req.estimated_charge}</p>
                <span className="rounded-full bg-agri-gold/20 px-2 py-0.5 font-bold uppercase">{req.status}</span>
              </div>
            </div>
          ))}
          {(data.live_open_requests?.length ?? 0) === 0 && (
            <p className="text-xs text-agri-muted">No open unfulfilled requests right now.</p>
          )}
        </div>
      </div>

      {/* Rate Card + Cold-Chain Early Orders */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="agri-card p-5">
          <h3 className="font-display text-lg font-bold">Per-Km Rate Card by Vehicle Type</h3>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-agri-border text-agri-muted">
                  <th className="py-2">Vehicle</th>
                  <th className="py-2">Capacity</th>
                  <th className="py-2">Base Fare</th>
                  <th className="py-2">Per Km</th>
                </tr>
              </thead>
              <tbody>
                {data.rate_card.map((vc) => (
                  <tr key={vc.vehicle_type} className="border-b border-agri-border/50">
                    <td className="py-2.5 font-semibold">{vc.label}</td>
                    <td className="py-2.5">{vc.capacity_kg} kg</td>
                    <td className="py-2.5">₹{vc.base_fare}</td>
                    <td className="py-2.5 font-bold text-agri-emerald">₹{vc.rate_per_km}/km</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="agri-card p-5">
          <h3 className="flex items-center gap-2 font-display text-lg font-bold">
            <Snowflake className="h-5 w-5 text-agri-gold" /> Perishable Early-Order Cold-Chain Loads
          </h3>
          <div className="mt-3 space-y-2">
            {data.perishable_early_order_loads.map((eo) => (
              <div key={eo.early_order_id} className="flex items-center justify-between rounded-xl border border-agri-border p-3 text-xs">
                <div>
                  <p className="font-bold">
                    EO #{eo.early_order_id}: {eo.crop_name} ({eo.quantity_kg} kg)
                  </p>
                  <p className="text-agri-muted">
                    Origin: {eo.origin} • Harvest: {eo.harvest_date}
                  </p>
                </div>
                <span className="rounded-full bg-agri-primary/15 px-2.5 py-0.5 font-bold text-agri-primary">
                  {eo.status}
                </span>
              </div>
            ))}
            {data.perishable_early_order_loads.length === 0 && (
              <p className="text-xs text-agri-muted">No active perishable early-order loads queued yet.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
