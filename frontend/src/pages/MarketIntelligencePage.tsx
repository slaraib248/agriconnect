import React, { useCallback, useEffect, useState } from 'react';
import { BarChart3, TrendingUp } from 'lucide-react';
import { Area, AreaChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import { ReadAloudButton } from '../components/common/ReadAloudButton';
import { RoleBanner } from '../components/common/RoleBanner';
import { SimulationBadge } from '../components/common/SimulationBadge';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface IntelResponse {
  crop: string;
  origin: string;
  quantity_kg: number;
  is_simulated_dataset?: boolean;
  dataset_attribution: string;
  best_live_bid: number | null;
  recommendation: string;
  market_comparison: {
    market_name: string;
    modal_price: number;
    transport_per_kg: number;
    distance_km: number;
    net_price_per_kg: number;
    net_revenue_total: number;
    source_label: string;
  }[];
  forecast: {
    trend: string;
    model_label: string;
    history: { date: string; modal_price: number }[];
    forecast: { week: string; predicted_price: number; low_band: number; high_band: number }[];
  };
}

export const MarketIntelligencePage: React.FC = () => {
  const { user } = useAuth();
  const [crop, setCrop] = useState('Tomato');
  const [origin, setOrigin] = useState('Shivamogga');
  const [qty, setQty] = useState('200');
  const [data, setData] = useState<IntelResponse | null>(null);

  const load = useCallback(async () => {
    const res = await api.get<IntelResponse>('/intelligence/markets', {
      params: { crop, origin, quantity_kg: Number(qty) || 200 },
    });
    setData(res.data);
  }, [crop, origin, qty]);

  useEffect(() => {
    load();
  }, [load]);

  if (!user || !data) return null;

  const chartSeries = [
    ...data.forecast.history.map((h) => ({ label: h.date.slice(5), price: h.modal_price, forecast: null as number | null })),
    ...data.forecast.forecast.map((f) => ({ label: f.week, price: null as number | null, forecast: f.predicted_price })),
  ];

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Market Price & Net-Return Intelligence"
        subtitle="Compare mandi benchmarks minus freight cost against live platform bids + 4-week scikit-learn forecast."
      />

      <div className="agri-card flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={crop}
            onChange={(e) => setCrop(e.target.value)}
            className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm font-semibold"
          >
            <option value="Tomato">Tomato</option>
            <option value="Banana">Banana</option>
            <option value="Arecanut">Arecanut</option>
            <option value="Onion">Onion</option>
          </select>
          <select
            value={origin}
            onChange={(e) => setOrigin(e.target.value)}
            className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
          >
            <option value="Shivamogga">Origin: Shivamogga</option>
            <option value="Davanagere">Origin: Davanagere</option>
            <option value="Sagara">Origin: Sagara</option>
          </select>
          <input
            type="number"
            value={qty}
            onChange={(e) => setQty(e.target.value)}
            className="min-h-[44px] w-28 rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
          />
        </div>
        {data.is_simulated_dataset ? (
          <SimulationBadge label={`Simulated — ${data.dataset_attribution}`} />
        ) : (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-agri-emerald/40 bg-agri-emerald/15 px-3 py-1 text-xs font-bold text-agri-forest dark:text-emerald-200">
            {data.dataset_attribution}
          </span>
        )}
      </div>

      <div className="agri-card border-l-4 border-l-agri-emerald p-5">
        <p className="flex items-center justify-between gap-2 font-display text-lg font-bold text-agri-ink">
          <span className="flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-agri-emerald" /> Smart Selling Recommendation
          </span>
          <ReadAloudButton label="Read Prices Aloud" text={data.recommendation} />
        </p>
        <p className="mt-1 text-sm">{data.recommendation}</p>
        {data.best_live_bid !== null && (
          <p className="mt-1 text-xs font-semibold text-agri-gold">
            Current Highest Live Platform Bid: ₹{data.best_live_bid}/kg
          </p>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="agri-card p-5 lg:col-span-5">
          <h3 className="flex items-center gap-2 font-display text-lg font-bold">
            <BarChart3 className="h-5 w-5 text-agri-gold" /> Net Price After Transport ({qty} kg)
          </h3>
          <div className="mt-3 space-y-2.5">
            {data.market_comparison.map((m) => (
              <div key={m.market_name} className="rounded-xl border border-agri-border bg-agri-bg/40 p-3.5 text-sm">
                <div className="flex items-center justify-between">
                  <span className="font-display text-base font-bold">{m.market_name}</span>
                  <span className="font-bold text-agri-emerald">Net ₹{m.net_price_per_kg}/kg</span>
                </div>
                <p className="mt-1 text-xs text-agri-muted">
                  Gross ₹{m.modal_price}/kg − Freight ₹{m.transport_per_kg}/kg ({m.distance_km} km) • Net Est: ₹{m.net_revenue_total}
                </p>
              </div>
            ))}
          </div>
        </div>

        <div className="agri-card p-5 lg:col-span-7">
          <div className="flex items-center justify-between">
            <h3 className="font-display text-lg font-bold">8-Week History & 4-Week ML Forecast</h3>
            <span className="rounded-full bg-agri-gold/20 px-3 py-0.5 text-xs font-bold uppercase">
              Trend: {data.forecast.trend}
            </span>
          </div>
          <p className="text-xs text-agri-muted">{data.forecast.model_label}</p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartSeries}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis dataKey="label" />
                <YAxis />
                <Tooltip />
                <Legend />
                <Area type="monotone" dataKey="price" name="8-Wk Modal ₹/kg" stroke="#2e8b57" fill="#2e8b57" fillOpacity={0.2} />
                <Area type="monotone" dataKey="forecast" name="4-Wk Forecast ₹/kg" stroke="#d99a1e" fill="#d99a1e" fillOpacity={0.25} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};
