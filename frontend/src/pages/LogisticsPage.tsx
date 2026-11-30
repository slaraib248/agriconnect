import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, MapPin, Navigation, Snowflake, Truck } from 'lucide-react';

import { DocDownloadPill } from '../components/common/DocDownloadPill';
import { RoleBanner } from '../components/common/RoleBanner';
import { SimulationBadge } from '../components/common/SimulationBadge';
import { LiveRouteMap } from '../components/maps/LiveRouteMap';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface ShipmentItem {
  id: number;
  pickup_address: string;
  pickup_lat: number;
  pickup_lng: number;
  delivery_address: string;
  delivery_lat: number;
  delivery_lng: number;
  product_summary: string;
  weight_kg: number;
  requires_refrigeration: boolean;
  requested_vehicle_type: string;
  estimated_distance_km: number;
  estimated_duration_min: number;
  estimated_charge: number;
  status: string;
  assignment?: {
    partner_name: string;
    vehicle_reg: string;
    vehicle_type: string;
  };
  latest_gps?: {
    latitude: number;
    longitude: number;
    speed_kmh: number;
    source: string;
    is_simulated: boolean;
  };
  route_waypoints: [number, number][];
}

const STATUS_STEPS = [
  'searching',
  'assigned',
  'heading_to_pickup',
  'picked_up',
  'in_transit',
  'near_destination',
  'delivered',
];

export const LogisticsPage: React.FC = () => {
  const { user } = useAuth();
  const [shipments, setShipments] = useState<ShipmentItem[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [pickup, setPickup] = useState('Shivamogga');
  const [delivery, setDelivery] = useState('Bengaluru');
  const [product, setProduct] = useState('200 kg Perishable Tomatoes');
  const [weight, setWeight] = useState('200');
  const [vehicleType, setVehicleType] = useState('refrigerated');
  const [pickupTime, setPickupTime] = useState('06:00 AM');
  const [refrigerated, setRefrigerated] = useState(true);
  const [estimate, setEstimate] = useState<{ distance_km: number; duration_min: number; estimated_charge: number } | null>(null);
  const [isAvailable, setIsAvailable] = useState(true);
  const [partnerInfo, setPartnerInfo] = useState<{
    total_earnings: number;
    total_deliveries: number;
    rating_avg: number;
    vehicles: { id: number; vehicle_type: string; registration_no: string; capacity_kg: number; is_refrigerated: boolean; rate_per_km: number }[];
  } | null>(null);
  const [msg, setMsg] = useState('');

  const load = useCallback(async () => {
    if (!user) return;
    const res = await api.get<ShipmentItem[]>('/logistics/shipments');
    setShipments(res.data);
    if (!selectedId && res.data.length > 0) setSelectedId(res.data[0].id);
    if (user.role === 'logistics') {
      const p = await api.get('/logistics/partner/me');
      setIsAvailable(p.data.is_available);
      setPartnerInfo(p.data);
    }
  }, [user, selectedId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!selectedId) return;
    const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/shipments/${selectedId}`);
    ws.onmessage = () => load();
    return () => ws.close();
  }, [selectedId, load]);

  if (!user) return null;

  const selected = shipments.find((s) => s.id === selectedId) || shipments[0] || null;

  const handleEstimate = async () => {
    const res = await api.post('/logistics/estimate', {
      pickup_address: pickup,
      delivery_address: delivery,
      weight_kg: Number(weight),
      vehicle_type: vehicleType,
      requires_refrigeration: refrigerated,
    });
    setEstimate(res.data);
  };

  const handleBook = async (e: React.FormEvent) => {
    e.preventDefault();
    if (vehicleType === 'drone') {
      const w = Number(weight) || 1.5;
      if (w > 5) {
        setMsg('Prototype Drone payload limit is 5 kg max. Select Mini Truck or Refrigerated Van for heavier loads.');
        return;
      }
      const dRes = await api.post('/drones/dispatch', {
        cargo_label: `${product} (${pickup} → ${delivery})`,
        payload_kg: w,
      });
      setMsg(`Prototype Drone #${dRes.data.id} dispatched (Simulation Only — weather & geofence cleared)!`);
      return;
    }
    const res = await api.post<ShipmentItem>('/logistics/shipments', {
      pickup_address: pickup,
      delivery_address: delivery,
      product_summary: `${product} (${pickupTime})`,
      weight_kg: Number(weight),
      requires_refrigeration: refrigerated,
      requested_vehicle_type: vehicleType,
    });
    setSelectedId(res.data.id);
    setMsg(`Shipment #${res.data.id} booked & matched (${res.data.status})!`);
    load();
  };

  const handleRespond = async (shipmentId: number, action: 'accept' | 'reject') => {
    await api.post(`/logistics/shipments/${shipmentId}/respond`, { action });
    setMsg(action === 'accept' ? `Accepted shipment #${shipmentId}!` : `Declined shipment #${shipmentId}; returned to queue.`);
    load();
  };

  const handleShareGps = async (shipmentId: number) => {
    if (typeof navigator !== 'undefined' && navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        async (pos) => {
          await api.post(`/logistics/shipments/${shipmentId}/gps`, {
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
            speed_kmh: 45,
            source: 'device_gps',
          });
          setMsg(`Shared live Device GPS for shipment #${shipmentId}.`);
          load();
        },
        async () => {
          await api.post(`/logistics/shipments/${shipmentId}/gps`, { source: 'simulated_gps' });
          setMsg(`Pushed Simulated GPS ping for shipment #${shipmentId}.`);
          load();
        },
        { timeout: 3000 }
      );
    } else {
      await api.post(`/logistics/shipments/${shipmentId}/gps`, { source: 'simulated_gps' });
      setMsg(`Pushed Simulated GPS ping for shipment #${shipmentId}.`);
      load();
    }
  };

  const handleStepStatus = async (shipmentId: number, nextStatus: string) => {
    await api.patch(`/logistics/shipments/${shipmentId}/status`, { status: nextStatus });
    setMsg(`Shipment #${shipmentId} updated to '${nextStatus}' with Simulated GPS position.`);
    load();
  };

  const togglePartnerAvail = async () => {
    const next = !isAvailable;
    await api.patch(`/logistics/availability?is_available=${next}`);
    setIsAvailable(next);
  };

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Logistics Dispatch & Live Map"
        subtitle="Smart capacity & cold-chain matching with Leaflet route visualization."
      />

      {msg && (
        <div className="flex items-center gap-2 rounded-xl border border-agri-emerald/40 bg-agri-emerald/15 p-3 text-sm font-semibold">
          <CheckCircle2 className="h-4 w-4 text-agri-emerald" /> {msg}
        </div>
      )}

      {/* Booking Form (Farmer / Buyer / TC) */}
      {user.role !== 'logistics' ? (
        <form onSubmit={handleBook} className="agri-card space-y-4 p-5">
          <h2 className="font-display text-xl font-bold">Book Produce Transport</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <input
              value={pickup}
              onChange={(e) => setPickup(e.target.value)}
              placeholder="Pickup (Shivamogga)"
              className="min-h-[46px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
            />
            <input
              value={delivery}
              onChange={(e) => setDelivery(e.target.value)}
              placeholder="Delivery (Bengaluru)"
              className="min-h-[46px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
            />
            <input
              value={product}
              onChange={(e) => setProduct(e.target.value)}
              placeholder="Cargo summary"
              className="min-h-[46px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
            />
            <input
              type="number"
              value={weight}
              onChange={(e) => setWeight(e.target.value)}
              placeholder="Weight kg"
              className="min-h-[46px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
            />
            <select
              value={vehicleType}
              onChange={(e) => {
                setVehicleType(e.target.value);
                setRefrigerated(e.target.value === 'refrigerated');
              }}
              className="min-h-[46px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
            >
              <option value="refrigerated">Refrigerated Cold-Chain Van</option>
              <option value="mini_truck">Mini Truck</option>
              <option value="pickup_van">Pickup Van</option>
              <option value="heavy_truck">Heavy Agri Truck</option>
              <option value="drone">Drone Light Cargo (&lt;= 5 kg, Prototype Sim)</option>
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <select
              value={pickupTime}
              onChange={(e) => setPickupTime(e.target.value)}
              aria-label="Pickup window"
              className="min-h-[40px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-xs font-semibold"
            >
              <option value="06:00 AM">Pickup: 06:00 AM</option>
              <option value="09:00 AM">Pickup: 09:00 AM</option>
              <option value="02:00 PM">Pickup: 02:00 PM</option>
              <option value="06:00 PM">Pickup: 06:00 PM</option>
            </select>
            <label className="flex items-center gap-2 text-xs font-semibold">
              <input
                type="checkbox"
                checked={refrigerated}
                onChange={(e) => setRefrigerated(e.target.checked)}
                className="h-4 w-4 accent-[#16452d]"
              />
              <Snowflake className="h-4 w-4 text-agri-emerald" /> Requires Cold-Chain Refrigeration
            </label>
            <button type="button" onClick={handleEstimate} className="agri-btn-gold text-xs">
              Estimate Distance & Charge
            </button>
            <button type="submit" className="agri-btn-pill text-xs">
              <Truck className="h-4 w-4" /> Book & Auto-Dispatch
            </button>
            {estimate && (
              <span className="text-xs font-bold text-agri-emerald">
                Est. {estimate.distance_km} km • ~{estimate.duration_min} mins • ₹{estimate.estimated_charge}
              </span>
            )}
          </div>
        </form>
      ) : (
        <div className="space-y-4">
          <div className="agri-card flex flex-wrap items-center justify-between gap-3 p-4">
            <div>
              <p className="font-display text-lg font-bold">Partner Availability, Earnings & Fleet</p>
              <p className="text-xs text-agri-muted">
                Completed Deliveries: {partnerInfo?.total_deliveries ?? 0} • Earnings: ₹{partnerInfo?.total_earnings ?? 0} • Rating: {partnerInfo?.rating_avg ?? 5.0}/5
              </p>
            </div>
            <button type="button" onClick={togglePartnerAvail} className="agri-btn-gold text-xs">
              Status: {isAvailable ? 'Available for Dispatch' : 'Offline'}
            </button>
          </div>
          {partnerInfo && partnerInfo.vehicles.length > 0 && (
            <div className="grid gap-3 sm:grid-cols-3">
              {partnerInfo.vehicles.map((v) => (
                <div key={v.id} className="agri-card p-3.5 text-xs">
                  <p className="font-display text-sm font-bold">{v.registration_no}</p>
                  <p className="text-agri-muted capitalize">
                    {v.vehicle_type.replace(/_/g, ' ')} • {v.capacity_kg} kg {v.is_refrigerated ? '• Refrigerated' : ''}
                  </p>
                  <p className="mt-1 font-semibold text-agri-emerald">₹{v.rate_per_km}/km</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-5">
          {shipments.map((s) => (
            <button
              key={s.id}
              type="button"
              onClick={() => setSelectedId(s.id)}
              className={`agri-card-hover w-full p-4 text-left ${
                selected?.id === s.id ? 'ring-2 ring-agri-gold' : ''
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-display text-base font-bold">
                  Shipment #{s.id} • {s.product_summary}
                </span>
                <span className="rounded-full bg-agri-gold/20 px-2.5 py-0.5 text-[11px] font-bold uppercase">
                  {s.status}
                </span>
              </div>
              <p className="mt-1 flex items-center gap-1 text-xs text-agri-muted">
                <MapPin className="h-3.5 w-3.5" /> {s.pickup_address} → {s.delivery_address} ({s.estimated_distance_km} km)
              </p>
              <p className="mt-1 text-xs font-semibold text-agri-emerald">
                ₹{s.estimated_charge} • {s.assignment ? `${s.assignment.partner_name} (${s.assignment.vehicle_reg})` : 'Searching vehicle'}
              </p>
            </button>
          ))}
          {shipments.length === 0 && (
            <div className="agri-card p-6 text-center text-sm text-agri-muted">
              No shipments booked yet. Book transport above to see live dispatch & Leaflet map tracking.
            </div>
          )}
        </div>

        <div className="space-y-4 lg:col-span-7">
          {selected && (
            <div className="agri-card space-y-4 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-display text-xl font-bold">
                    Live Tracking #{selected.id}: {selected.pickup_address} → {selected.delivery_address}
                  </h3>
                  <p className="text-xs text-agri-muted">
                    {selected.assignment
                      ? `Assigned: ${selected.assignment.partner_name} • ${selected.assignment.vehicle_reg}`
                      : 'Awaiting fleet match'}
                  </p>
                </div>
                <SimulationBadge label={selected.latest_gps?.is_simulated !== false ? 'Simulated GPS' : 'Device GPS'} />
              </div>

              <LiveRouteMap
                pickup={[selected.pickup_lat, selected.pickup_lng]}
                delivery={[selected.delivery_lat, selected.delivery_lng]}
                current={
                  selected.latest_gps
                    ? [selected.latest_gps.latitude, selected.latest_gps.longitude]
                    : [selected.pickup_lat, selected.pickup_lng]
                }
                waypoints={selected.route_waypoints}
                pickupLabel={`Pickup: ${selected.pickup_address}`}
                deliveryLabel={`Drop: ${selected.delivery_address}`}
                currentLabel={`Simulated GPS (${selected.status})`}
              />

              {/* Partner Accept / Reject / Share GPS Controls */}
              {(user.role === 'logistics' || user.role === 'admin') && (
                <div className="flex flex-wrap items-center gap-2 border-t border-agri-border pt-3">
                  {(selected.status === 'searching' || selected.status === 'assigned') && (
                    <>
                      <button
                        type="button"
                        onClick={() => handleRespond(selected.id, 'accept')}
                        className="agri-btn-pill px-4 py-2 text-xs"
                      >
                        Accept & Start Delivery
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRespond(selected.id, 'reject')}
                        className="inline-flex min-h-[40px] items-center rounded-full bg-[#b23a2b] px-4 text-xs font-bold text-white"
                      >
                        Reject Request
                      </button>
                    </>
                  )}
                  <button
                    type="button"
                    onClick={() => handleShareGps(selected.id)}
                    className="agri-btn-gold px-4 py-2 text-xs"
                  >
                    Share Live GPS
                  </button>
                  {selected.status !== 'delivered' && (
                    <button
                      type="button"
                      onClick={() => handleStepStatus(selected.id, 'delivered')}
                      className="rounded-full border border-agri-emerald px-3.5 py-2 text-xs font-bold text-agri-emerald hover:bg-agri-emerald/10"
                    >
                      Mark Delivered
                    </button>
                  )}
                  {selected.status === 'delivered' && (
                    <DocDownloadPill label="Freight Invoice PDF" queryParams={{ shipment_id: selected.id }} />
                  )}
                </div>
              )}

              {user.role !== 'logistics' && user.role !== 'admin' && selected.status === 'delivered' && (
                <div>
                  <DocDownloadPill label="Download Freight Invoice PDF" queryParams={{ shipment_id: selected.id }} />
                </div>
              )}

              {/* Status Pipeline */}
              <div className="flex flex-wrap gap-1.5">
                {STATUS_STEPS.map((st) => {
                  const active = selected.status === st;
                  const canClick = user.role === 'logistics' || user.role === 'admin';
                  return (
                    <button
                      key={st}
                      type="button"
                      disabled={!canClick}
                      onClick={() => handleStepStatus(selected.id, st)}
                      className={`flex items-center gap-1 rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                        active
                          ? 'bg-[#e8b24a] text-[#1c2b1f]'
                          : 'border border-agri-border bg-agri-bg/50 text-agri-muted hover:border-agri-gold'
                      }`}
                    >
                      <Navigation className="h-3 w-3" />
                      {st.replace(/_/g, ' ')}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
