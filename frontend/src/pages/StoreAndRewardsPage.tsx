import React, { useCallback, useEffect, useState } from 'react';
import { Award, Bot, Package, Scale, Search, ShoppingCart, Sparkles, Trash2 } from 'lucide-react';

import { DocDownloadPill } from '../components/common/DocDownloadPill';
import { RoleBanner } from '../components/common/RoleBanner';
import { SimulationBadge } from '../components/common/SimulationBadge';
import { LiveRouteMap } from '../components/maps/LiveRouteMap';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface Product {
  id: number;
  name: string;
  category: string;
  description: string;
  price: number;
  weight_kg: number;
  sponsor_name?: string;
  discount_percent: number;
  discounted_price: number;
  max_points_redeemable: number;
  image_url: string;
  drone_eligible: boolean;
}

interface CartItem {
  product_id: number;
  name: string;
  quantity: number;
  unit_price: number;
  discount_percent: number;
  weight_kg: number;
}

interface OrderRow {
  id: number;
  tracking_code: string;
  total_paid: number;
  points_used: number;
  drone_eligible: boolean;
  status: string;
}

interface RewardsData {
  points_balance: number;
  loyalty_policy: string;
  history: { id: number; points_delta: number; balance_after: number; description: string; created_at: string }[];
}

interface DroneFlight {
  id: number;
  cargo_label: string;
  flight_status: string;
  current_lat: number;
  current_lng: number;
  pickup_lat: number;
  pickup_lng: number;
  drop_lat: number;
  drop_lng: number;
}

export const StoreAndRewardsPage: React.FC<{ initialTab?: 'store' | 'rewards' }> = ({
  initialTab = 'store',
}) => {
  const { user } = useAuth();
  const [tab, setTab] = useState<'store' | 'rewards'>(initialTab);
  const [products, setProducts] = useState<Product[]>([]);
  const [cart, setCart] = useState<CartItem[]>([]);
  const [orders, setOrders] = useState<OrderRow[]>([]);
  const [rewards, setRewards] = useState<RewardsData | null>(null);
  const [category, setCategory] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [compareIds, setCompareIds] = useState<number[]>([]);
  const [usePoints, setUsePoints] = useState('0');
  const [droneFlight, setDroneFlight] = useState<DroneFlight | null>(null);
  const [msg, setMsg] = useState('');

  const load = useCallback(async () => {
    const prodParams: Record<string, string> = {};
    if (category !== 'all') prodParams.category = category;
    if (searchQuery.trim()) prodParams.q = searchQuery.trim();
    const [pRes, cRes, oRes, rRes, dRes] = await Promise.all([
      api.get<Product[]>('/store/products', { params: prodParams }),
      api.get<{ items: CartItem[] }>('/store/cart'),
      api.get<OrderRow[]>('/store/orders'),
      api.get<RewardsData>('/rewards/me'),
      api.get<DroneFlight[]>('/drones/assignments'),
    ]);
    setProducts(pRes.data);
    setCart(cRes.data.items || []);
    setOrders(oRes.data);
    setRewards(rRes.data);
    const activeFlight = dRes.data.find((f) => f.flight_status !== 'completed');
    if (activeFlight && !droneFlight) setDroneFlight(activeFlight);
  }, [category, searchQuery, droneFlight]);

  useEffect(() => {
    load();
  }, [load]);

  if (!user || !rewards) return null;

  const addToCart = async (productId: number) => {
    await api.post('/store/cart', { product_id: productId, quantity: 1 });
    setMsg('Added item to Equipment Store cart.');
    load();
  };

  const removeFromCart = async (productId: number) => {
    await api.delete(`/store/cart/${productId}`);
    load();
  };

  const checkout = async () => {
    try {
      const res = await api.post('/store/checkout', {
        use_points: Number(usePoints) || 0,
        payment_method: user.role === 'farmer' ? 'cod' : 'wallet',
      });
      setMsg(
        `Order ${res.data.tracking_code} placed! Paid ₹${res.data.total_paid} (${res.data.points_used} loyalty pts applied).`
      );
      load();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setMsg(detail || 'Checkout failed.');
    }
  };

  const launchSeedDroneSim = async (orderId?: number) => {
    try {
      const res = await api.post<DroneFlight>('/drones/dispatch', {
        cargo_label: 'Certified Hybrid Tomato Seed Package (1.5 kg)',
        payload_kg: 1.5,
        order_id: orderId,
      });
      setDroneFlight(res.data);
      setMsg('Prototype Drone Simulation launched (weather & geofence cleared in sim).');
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setMsg(detail || 'All prototype drones are currently in flight. Complete or reset flights below.');
    }
  };

  const resetDroneSim = async () => {
    await api.post('/drones/reset-sim');
    setDroneFlight(null);
    setMsg('Prototype drone fleet reset to idle & charged.');
  };

  const stepDroneSim = async () => {
    if (!droneFlight) return;
    const res = await api.post(`/drones/assignments/${droneFlight.id}/step`);
    setDroneFlight((prev) => (prev ? { ...prev, ...res.data } : null));
  };

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Agricultural Equipment Store & Loyalty Rewards"
        subtitle="Redeem non-cash loyalty credits for certified seeds, fertilizers, tools & sponsor discounts."
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setTab('store')}
            className={tab === 'store' ? 'agri-btn-pill text-xs' : 'agri-btn-gold text-xs'}
          >
            <ShoppingCart className="h-4 w-4" /> Equipment Store
          </button>
          <button
            type="button"
            onClick={() => setTab('rewards')}
            className={tab === 'rewards' ? 'agri-btn-pill text-xs' : 'agri-btn-gold text-xs'}
          >
            <Award className="h-4 w-4" /> Rewards ({rewards.points_balance} pts)
          </button>
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => launchSeedDroneSim()} className="agri-btn-gold text-xs">
            <Bot className="h-4 w-4" /> Simulate Seed Drone Delivery (Prototype)
          </button>
          <button
            type="button"
            onClick={resetDroneSim}
            className="rounded-full border border-agri-border px-3.5 py-2 text-xs font-semibold hover:border-agri-gold"
          >
            Reset Sim Fleet
          </button>
        </div>
      </div>

      {msg && (
        <div className="rounded-xl border border-agri-emerald/40 bg-agri-emerald/15 p-3 text-sm font-semibold">
          {msg}
        </div>
      )}

      {droneFlight && (
        <div className="agri-card space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-display text-lg font-bold">
                Drone Mission #{droneFlight.id}: {droneFlight.cargo_label}
              </h3>
              <p className="text-xs text-agri-muted">Flight Status: {droneFlight.flight_status}</p>
            </div>
            <div className="flex items-center gap-2">
              <SimulationBadge label="Prototype Drone Simulation" />
              <button type="button" onClick={stepDroneSim} className="agri-btn-pill text-xs">
                Advance Flight Step
              </button>
            </div>
          </div>
          <LiveRouteMap
            pickup={[droneFlight.pickup_lat, droneFlight.pickup_lng]}
            delivery={[droneFlight.drop_lat, droneFlight.drop_lng]}
            current={[droneFlight.current_lat, droneFlight.current_lng]}
            isDrone
            pickupLabel="Hub Launchpad"
            deliveryLabel="Farm Drop"
            currentLabel={`Prototype Drone (${droneFlight.flight_status})`}
          />
        </div>
      )}

      {tab === 'store' ? (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-8">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-2">
                {['all', 'seeds', 'fertilizers', 'tools', 'cold_packs'].map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setCategory(c)}
                    className={`rounded-full px-3.5 py-1.5 text-xs font-semibold capitalize ${
                      category === c ? 'bg-agri-primary text-white' : 'border border-agri-border bg-agri-card'
                    }`}
                  >
                    {c.replace('_', ' ')}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-2 rounded-xl border border-agri-border bg-agri-card px-3">
                <Search className="h-4 w-4 text-agri-muted" />
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search seeds, tools..."
                  className="min-h-[38px] w-44 bg-transparent text-xs focus:outline-none"
                />
              </div>
            </div>

            {compareIds.length >= 2 && (
              <div className="agri-card space-y-2 p-4">
                <div className="flex items-center justify-between">
                  <h3 className="flex items-center gap-1.5 font-display text-base font-bold">
                    <Scale className="h-4 w-4 text-agri-gold" /> Product Comparison ({compareIds.length})
                  </h3>
                  <button type="button" onClick={() => setCompareIds([])} className="text-xs font-semibold text-agri-danger">
                    Clear
                  </button>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-agri-border text-agri-muted">
                        <th className="py-1.5">Product</th>
                        <th className="py-1.5">Net Price</th>
                        <th className="py-1.5">Discount</th>
                        <th className="py-1.5">Weight</th>
                        <th className="py-1.5">Max Pts</th>
                        <th className="py-1.5">Drone</th>
                      </tr>
                    </thead>
                    <tbody>
                      {products
                        .filter((p) => compareIds.includes(p.id))
                        .map((p) => (
                          <tr key={p.id} className="border-b border-agri-border/50">
                            <td className="py-1.5 font-bold">{p.name}</td>
                            <td className="py-1.5 font-bold text-agri-emerald">₹{p.discounted_price}</td>
                            <td className="py-1.5">{p.discount_percent}%</td>
                            <td className="py-1.5">{p.weight_kg} kg</td>
                            <td className="py-1.5">{p.max_points_redeemable} pts</td>
                            <td className="py-1.5">{p.drone_eligible ? 'Yes' : 'No'}</td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              {products.map((p) => {
                const isCompared = compareIds.includes(p.id);
                return (
                <div key={p.id} className="agri-card-hover flex flex-col justify-between p-4">
                  <div>
                    <img src={p.image_url} alt={p.name} className="h-36 w-full rounded-xl object-cover" />
                    <div className="mt-3 flex items-center justify-between gap-2">
                      <span className="rounded-full bg-agri-gold/20 px-2.5 py-0.5 text-[10px] font-bold uppercase">
                        {p.sponsor_name || p.category}
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setCompareIds((prev) =>
                            prev.includes(p.id) ? prev.filter((id) => id !== p.id) : [...prev.slice(-2), p.id]
                          )
                        }
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                          isCompared ? 'bg-agri-primary text-white' : 'border border-agri-border'
                        }`}
                      >
                        {isCompared ? 'Comparing' : 'Compare'}
                      </button>
                    </div>
                    <h3 className="mt-2 font-display text-base font-bold">{p.name}</h3>
                    <p className="mt-1 text-xs text-agri-muted">{p.description}</p>
                    {p.drone_eligible && (
                      <p className="mt-1 text-[10px] font-bold text-agri-emerald">Drone Eligible ({p.weight_kg} kg)</p>
                    )}
                  </div>

                  <div className="mt-4 flex items-center justify-between border-t border-agri-border pt-3">
                    <div>
                      <span className="font-display text-lg font-bold text-agri-emerald">
                        ₹{p.discounted_price}
                      </span>
                      <span className="ml-2 text-xs text-agri-muted line-through">₹{p.price}</span>
                    </div>
                    <button type="button" onClick={() => addToCart(p.id)} className="agri-btn-pill px-4 text-xs">
                      Add to Cart
                    </button>
                  </div>
                </div>
                );
              })}
            </div>
          </div>

          {/* Cart & Orders */}
          <div className="space-y-4 lg:col-span-4">
            <div className="agri-card space-y-3 p-5">
              <h3 className="font-display text-lg font-bold">Cart ({cart.length})</h3>
              {cart.map((item) => (
                <div key={item.product_id} className="flex items-center justify-between rounded-xl border border-agri-border p-3 text-xs">
                  <div>
                    <p className="font-bold">{item.name}</p>
                    <p className="text-agri-muted">
                      Qty {item.quantity} • ₹{item.unit_price} (-{item.discount_percent}%)
                    </p>
                  </div>
                  <button type="button" onClick={() => removeFromCart(item.product_id)} className="text-agri-danger">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}

              {cart.length > 0 && (
                <>
                  <div>
                    <label className="text-xs font-semibold text-agri-muted">
                      Redeem Loyalty Points (Avail: {rewards.points_balance} pts)
                    </label>
                    <input
                      type="number"
                      min="0"
                      value={usePoints}
                      onChange={(e) => setUsePoints(e.target.value)}
                      className="mt-1 min-h-[42px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
                    />
                  </div>
                  <button type="button" onClick={checkout} className="agri-btn-pill w-full text-xs">
                    Checkout Order
                  </button>
                </>
              )}
            </div>

            <div className="agri-card space-y-2 p-5">
              <h3 className="flex items-center gap-1.5 font-display text-lg font-bold">
                <Package className="h-4 w-4 text-agri-gold" /> My Store Orders & Tracking
              </h3>
              {orders.map((o) => (
                <div key={o.id} className="space-y-1.5 rounded-xl border border-agri-border p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="font-bold">{o.tracking_code}</p>
                      <p className="text-agri-muted">
                        Paid ₹{o.total_paid} • {o.points_used} pts used
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <DocDownloadPill label="Tax Invoice" queryParams={{ order_id: o.id }} />
                      {o.drone_eligible && (
                        <button type="button" onClick={() => launchSeedDroneSim(o.id)} className="agri-btn-gold px-3 py-1 text-[11px]">
                          Drone Sim
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-1 text-[10px] font-bold uppercase text-agri-emerald">
                    <span>placed</span> → <span className={o.status !== 'placed' ? 'text-agri-emerald' : 'text-agri-muted'}>packed</span> → <span className={o.status === 'dispatched' || o.status === 'delivered' ? 'text-agri-emerald' : 'text-agri-muted'}>dispatched</span> → <span className={o.status === 'delivered' ? 'text-agri-emerald' : 'text-agri-muted'}>delivered</span> ({o.status})
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <div className="agri-card space-y-4 p-6">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-agri-border pb-4">
            <div>
              <p className="text-xs font-bold uppercase text-agri-emerald">Non-Cash Loyalty Credits</p>
              <h2 className="font-display text-3xl font-bold">{rewards.points_balance} Points</h2>
              <p className="mt-1 text-xs text-agri-muted">{rewards.loyalty_policy}</p>
            </div>
            <Sparkles className="h-10 w-10 text-agri-gold" />
          </div>
          <div className="space-y-2">
            {rewards.history.map((h) => (
              <div key={h.id} className="flex items-center justify-between rounded-xl border border-agri-border px-4 py-3 text-sm">
                <div>
                  <p className="font-semibold">{h.description}</p>
                  <p className="text-xs text-agri-muted">{new Date(h.created_at).toLocaleString()}</p>
                </div>
                <div className="flex items-center gap-2">
                  {h.points_delta < 0 && <DocDownloadPill label="Voucher PDF" queryParams={{ reward_id: h.id }} />}
                  <span className={`font-bold ${h.points_delta >= 0 ? 'text-agri-emerald' : 'text-agri-danger'}`}>
                    {h.points_delta >= 0 ? `+${h.points_delta}` : h.points_delta} pts
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
