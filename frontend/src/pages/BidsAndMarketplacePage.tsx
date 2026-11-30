import React, { useCallback, useEffect, useState } from 'react';
import { Check, Clock, Gavel, MapPin, Search, Timer, XCircle } from 'lucide-react';

import { DocDownloadPill } from '../components/common/DocDownloadPill';
import { RoleBanner } from '../components/common/RoleBanner';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface BidRow {
  id: number;
  buyer_id: number;
  buyer_name: string;
  amount_per_unit: number;
  quantity: number;
  total_amount: number;
  is_bulk_bid: boolean;
  status: string;
  created_at: string;
}

interface CropListingItem {
  id: number;
  farmer_id: number;
  farmer_name: string;
  crop_name: string;
  category: string;
  quantity: number;
  unit: string;
  grade: string;
  harvest_date: string;
  days_to_harvest: number;
  expected_price: number;
  minimum_price: number;
  current_highest_bid: number | null;
  location_name: string;
  description?: string;
  is_perishable: boolean;
  prebooked_quantity: number;
  remaining_early_order_qty: number;
  auction_ends_at: string;
  status: string;
  images: { id: number; url: string }[];
  bids: BidRow[];
}

interface TradeTx {
  id: number;
  crop_name: string;
  unit: string;
  buyer_name: string;
  farmer_name: string;
  quantity: number;
  unit_price: number;
  gross_amount: number;
  platform_fee: number;
  payment_status: string;
  receipt_code: string;
}

export const BidsAndMarketplacePage: React.FC = () => {
  const { user } = useAuth();
  const [listings, setListings] = useState<CropListingItem[]>([]);
  const [transactions, setTransactions] = useState<TradeTx[]>([]);
  const [searchCrop, setSearchCrop] = useState('');
  const [filterLocation, setFilterLocation] = useState('');
  const [filterMaxPrice, setFilterMaxPrice] = useState('');
  const [filterMinQty, setFilterMinQty] = useState('');
  const [filterGrade, setFilterGrade] = useState('');
  const [onlyPerishable, setOnlyPerishable] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [bidPrice, setBidPrice] = useState('');
  const [bidQty, setBidQty] = useState('');
  const [earlyQty, setEarlyQty] = useState('50');
  const [feedback, setFeedback] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const formatTimeRemaining = (iso: string) => {
    const diffMs = new Date(iso).getTime() - Date.now();
    if (diffMs <= 0) return 'Ended';
    const hrs = Math.floor(diffMs / 3600000);
    const mins = Math.floor((diffMs % 3600000) / 60000);
    return `${hrs}h ${mins}m left`;
  };

  const loadData = useCallback(async () => {
    if (!user) return;
    const params: Record<string, string | boolean> = { status_filter: user.role === 'farmer' ? 'all' : 'active' };
    if (searchCrop) params.crop = searchCrop;
    if (filterLocation) params.location = filterLocation;
    if (filterMaxPrice) params.max_price = filterMaxPrice;
    if (filterMinQty) params.min_qty = filterMinQty;
    if (filterGrade) params.grade = filterGrade;
    if (onlyPerishable) params.perishable = true;
    if (user.role === 'farmer') params.farmer_id = String(user.id);

    const [cropsRes, txRes] = await Promise.all([
      api.get<CropListingItem[]>('/crops', { params }),
      api.get<TradeTx[]>('/transactions'),
    ]);
    setListings(cropsRes.data);
    setTransactions(txRes.data);
    if (!selectedId && cropsRes.data.length > 0) {
      setSelectedId(cropsRes.data[0].id);
      const first = cropsRes.data[0];
      setBidPrice(String((first.current_highest_bid || first.minimum_price) + 1));
      setBidQty(String(first.quantity));
    }
  }, [user, searchCrop, filterLocation, filterMaxPrice, filterMinQty, filterGrade, onlyPerishable, selectedId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Live WebSocket subscription on currently selected listing
  useEffect(() => {
    if (!selectedId) return;
    const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/listings/${selectedId}`);
    ws.onmessage = () => {
      loadData();
    };
    return () => ws.close();
  }, [selectedId, loadData]);

  if (!user) return null;

  const selected = listings.find((l) => l.id === selectedId) || listings[0] || null;
  const isBidder = user.role === 'buyer' || user.role === 'trading_centre';

  const handlePlaceBid = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setFeedback('');
    setErrorMsg('');
    try {
      await api.post(`/crops/${selected.id}/bids`, {
        amount_per_unit: Number(bidPrice),
        quantity: Number(bidQty),
      });
      setFeedback(`Live bid ₹${bidPrice}/${selected.unit} submitted via WebSocket!`);
      loadData();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Could not place bid.');
    }
  };

  const handleEarlyOrder = async () => {
    if (!selected) return;
    setFeedback('');
    setErrorMsg('');
    try {
      const res = await api.post(`/crops/${selected.id}/early-orders`, {
        quantity: Number(earlyQty),
      });
      setFeedback(
        `Early Order #${res.data.id} booked! 20% advance ₹${res.data.advance_amount} held from your wallet.`
      );
      loadData();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Could not place early order.');
    }
  };

  const handleAcceptBid = async (bidId: number) => {
    setFeedback('');
    setErrorMsg('');
    try {
      const res = await api.post(`/bids/${bidId}/accept`);
      setFeedback(
        `Bid accepted! Listing closed, Transaction ${res.data.receipt_code} created (₹0 farmer fee), +${res.data.points_awarded} pts awarded.`
      );
      loadData();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Accept failed.');
    }
  };

  const handleRejectBid = async (bidId: number) => {
    await api.post(`/bids/${bidId}/reject`);
    setFeedback('Bid declined.');
    loadData();
  };

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title={isBidder ? 'Live Marketplace & Bidding Room' : 'My Crop Listings & Incoming Bids'}
        subtitle="Real-time WebSocket auctions with instant outbid notifications and zero farmer fees."
      />

      {/* Search & Filters */}
      <div className="agri-card flex flex-wrap items-center gap-3 p-4">
        <div className="flex min-w-[200px] flex-1 items-center gap-2 rounded-xl border border-agri-border bg-agri-bg/40 px-3">
          <Search className="h-4 w-4 text-agri-muted" />
          <input
            value={searchCrop}
            onChange={(e) => setSearchCrop(e.target.value)}
            placeholder="Search crop (e.g. Tomato)..."
            className="min-h-[44px] w-full bg-transparent text-sm focus:outline-none"
          />
        </div>
        <div className="flex min-w-[160px] items-center gap-2 rounded-xl border border-agri-border bg-agri-bg/40 px-3">
          <MapPin className="h-4 w-4 text-agri-muted" />
          <input
            value={filterLocation}
            onChange={(e) => setFilterLocation(e.target.value)}
            placeholder="Location (Shivamogga...)"
            className="min-h-[44px] w-full bg-transparent text-sm focus:outline-none"
          />
        </div>
        <input
          type="number"
          min="1"
          value={filterMaxPrice}
          onChange={(e) => setFilterMaxPrice(e.target.value)}
          placeholder="Max ₹/kg"
          className="min-h-[44px] w-28 rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm focus:outline-none"
        />
        <input
          type="number"
          min="1"
          value={filterMinQty}
          onChange={(e) => setFilterMinQty(e.target.value)}
          placeholder="Min Qty"
          className="min-h-[44px] w-28 rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm focus:outline-none"
        />
        <select
          value={filterGrade}
          onChange={(e) => setFilterGrade(e.target.value)}
          className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm focus:outline-none"
        >
          <option value="">All Grades</option>
          <option value="A">Grade A</option>
          <option value="Organic">Organic</option>
          <option value="B">Grade B</option>
        </select>
        <label className="flex min-h-[44px] cursor-pointer items-center gap-2 rounded-xl border border-agri-border px-3 text-xs font-semibold">
          <input
            type="checkbox"
            checked={onlyPerishable}
            onChange={(e) => setOnlyPerishable(e.target.checked)}
            className="h-4 w-4 accent-[#16452d]"
          />
          Perishable / Early Order Only
        </label>
      </div>

      {feedback && (
        <div className="rounded-xl border border-agri-emerald/40 bg-agri-emerald/15 p-3 text-sm font-semibold">
          {feedback}
        </div>
      )}
      {errorMsg && (
        <div className="rounded-xl border border-agri-danger/40 bg-agri-danger/10 p-3 text-sm text-agri-danger">
          {errorMsg}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Listing Cards */}
        <div className="space-y-3 lg:col-span-5">
          {listings.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setSelectedId(item.id);
                setBidPrice(String((item.current_highest_bid || item.minimum_price) + 1));
                setBidQty(String(item.quantity));
              }}
              className={`agri-card-hover flex w-full gap-4 p-4 text-left ${
                selected?.id === item.id ? 'ring-2 ring-agri-gold' : ''
              }`}
            >
              {item.images[0] && (
                <img
                  src={item.images[0].url}
                  alt={item.crop_name}
                  className="h-20 w-20 shrink-0 rounded-xl object-cover"
                />
              )}
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center justify-between gap-1">
                  <h3 className="font-display text-lg font-bold">{item.crop_name}</h3>
                  <span className="rounded-full bg-agri-gold/20 px-2.5 py-0.5 text-[11px] font-bold uppercase">
                    {item.status}
                  </span>
                </div>
                <p className="text-xs text-agri-muted">
                  {item.quantity} {item.unit} • Grade {item.grade} • {item.location_name}
                </p>
                <div className="mt-2 flex flex-wrap items-center gap-3 text-xs">
                  <span className="font-semibold text-agri-emerald">
                    Highest: {item.current_highest_bid ? `₹${item.current_highest_bid}/${item.unit}` : 'No bids yet'}
                  </span>
                  <span className="text-agri-muted">Min: ₹{item.minimum_price}</span>
                  {item.is_perishable && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-agri-primary/15 px-2 py-0.5 text-[10px] font-bold text-agri-primary">
                      <Timer className="h-3 w-3" /> {item.days_to_harvest}d to harvest
                    </span>
                  )}
                </div>
              </div>
            </button>
          ))}
          {listings.length === 0 && (
            <div className="agri-card p-6 text-center text-sm text-agri-muted">
              No crop listings match your filter.
            </div>
          )}
        </div>

        {/* Right Live Auction Room */}
        <div className="space-y-5 lg:col-span-7">
          {selected && (
            <div className="agri-card space-y-5 p-6">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-agri-border pb-4">
                <div>
                  <span className="text-xs font-bold uppercase tracking-wider text-agri-emerald">
                    Lot #{selected.id} • Farmer {selected.farmer_name}
                  </span>
                  <h2 className="font-display text-2xl font-bold">
                    {selected.crop_name} ({selected.quantity} {selected.unit})
                  </h2>
                  <p className="mt-1 text-xs text-agri-muted">{selected.description}</p>
                </div>
                <div className="text-right">
                  <p className="text-xs text-agri-muted">Highest Bid</p>
                  <p className="font-display text-2xl font-bold text-agri-emerald">
                    ₹{selected.current_highest_bid ?? selected.minimum_price}/{selected.unit}
                  </p>
                  <p className="flex items-center justify-end gap-1 text-[11px] text-agri-muted">
                    <Clock className="h-3 w-3" /> {formatTimeRemaining(selected.auction_ends_at)} • Harvest: {selected.harvest_date} ({selected.days_to_harvest}d)
                  </p>
                </div>
              </div>

              {/* Bidder Controls */}
              {isBidder && selected.status === 'active' && (
                <div className="grid gap-4 md:grid-cols-2">
                  <form onSubmit={handlePlaceBid} className="space-y-3 rounded-2xl border border-agri-border bg-agri-bg/40 p-4">
                    <p className="flex items-center gap-1.5 text-sm font-bold">
                      <Gavel className="h-4 w-4 text-agri-gold" /> Place Live Bid
                    </p>
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <label className="text-[11px] text-agri-muted">Price (₹/{selected.unit})</label>
                        <input
                          type="number"
                          step="0.5"
                          required
                          value={bidPrice}
                          onChange={(e) => setBidPrice(e.target.value)}
                          className="mt-1 min-h-[44px] w-full rounded-xl border border-agri-border bg-agri-card px-3 text-sm font-bold"
                        />
                      </div>
                      <div>
                        <label className="text-[11px] text-agri-muted">Qty ({selected.unit})</label>
                        <input
                          type="number"
                          required
                          value={bidQty}
                          onChange={(e) => setBidQty(e.target.value)}
                          className="mt-1 min-h-[44px] w-full rounded-xl border border-agri-border bg-agri-card px-3 text-sm"
                        />
                      </div>
                    </div>
                    <button type="submit" className="agri-btn-pill w-full text-xs">
                      Submit Live Bid
                    </button>
                  </form>

                  {selected.is_perishable && user.role === 'buyer' && (
                    <div className="space-y-3 rounded-2xl border border-agri-gold/50 bg-agri-gold/10 p-4">
                      <p className="flex items-center gap-1.5 text-sm font-bold">
                        <Timer className="h-4 w-4 text-agri-gold" /> Perishable Early Order
                      </p>
                      <p className="text-xs text-agri-muted">
                        Lock price at ₹{Math.max(selected.minimum_price, selected.current_highest_bid || 0)}/{selected.unit} with 20% wallet advance. Remaining: {selected.remaining_early_order_qty} {selected.unit}.
                      </p>
                      <div className="flex gap-2">
                        <input
                          type="number"
                          min="1"
                          value={earlyQty}
                          onChange={(e) => setEarlyQty(e.target.value)}
                          className="min-h-[44px] w-24 rounded-xl border border-agri-border bg-agri-card px-3 text-sm"
                        />
                        <button type="button" onClick={handleEarlyOrder} className="agri-btn-gold flex-1 text-xs">
                          Pre-Book (20% Hold)
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Bid History */}
              <div>
                <h3 className="font-display text-lg font-bold">Live Bid History ({selected.bids.length})</h3>
                <div className="mt-2 space-y-2">
                  {selected.bids.map((b) => (
                    <div
                      key={b.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-agri-border bg-agri-bg/30 px-4 py-2.5 text-sm"
                    >
                      <div>
                        <p className="font-semibold">
                          {b.buyer_name} {b.is_bulk_bid ? '(APMC Bulk)' : ''}
                        </p>
                        <p className="text-xs text-agri-muted">
                          {b.quantity} {selected.unit} • Total ₹{b.total_amount} • {b.status} • {new Date(b.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="font-display text-lg font-bold text-agri-emerald">
                          ₹{b.amount_per_unit}
                        </span>
                        {b.status === 'accepted' && (
                          <DocDownloadPill
                            label="Invoice PDF"
                            queryParams={{
                              transaction_id: transactions.find((t) => t.crop_name === selected.crop_name && t.buyer_name === b.buyer_name)?.id,
                              doc_type: 'INV',
                            }}
                          />
                        )}
                        {user.role === 'farmer' && selected.status === 'active' && b.status === 'active' && (
                          <>
                            <button
                              type="button"
                              onClick={() => handleAcceptBid(b.id)}
                              className="inline-flex min-h-[40px] items-center gap-1 rounded-full bg-[#2e8b57] px-3.5 text-xs font-bold text-white"
                            >
                              <Check className="h-4 w-4" /> Accept
                            </button>
                            <button
                              type="button"
                              onClick={() => handleRejectBid(b.id)}
                              className="inline-flex min-h-[40px] items-center gap-1 rounded-full bg-[#b23a2b] px-3 text-xs font-bold text-white"
                            >
                              <XCircle className="h-4 w-4" /> Reject
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                  {selected.bids.length === 0 && (
                    <p className="text-xs text-agri-muted">No bids placed yet on this lot.</p>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Payment / Trade History */}
          <div className="agri-card p-5">
            <h3 className="font-display text-lg font-bold">Recent Trade Transactions</h3>
            <div className="mt-3 space-y-2">
              {transactions.map((tx) => (
                <div
                  key={tx.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-agri-border px-4 py-2.5 text-xs"
                >
                  <div>
                    <p className="font-bold">
                      {tx.receipt_code} • {tx.crop_name} ({tx.quantity} {tx.unit})
                    </p>
                    <p className="text-agri-muted">
                      {tx.farmer_name} → {tx.buyer_name} • Fee: ₹{tx.platform_fee}
                    </p>
                  </div>
                  <div className="flex items-center gap-3 text-right">
                    <div>
                      <p className="font-bold text-agri-emerald">₹{tx.gross_amount}</p>
                      <span className="rounded-full bg-agri-gold/20 px-2 py-0.5 font-semibold uppercase">
                        {tx.payment_status}
                      </span>
                    </div>
                    <DocDownloadPill label="Invoice / Receipt" queryParams={{ transaction_id: tx.id }} />
                  </div>
                </div>
              ))}
              {transactions.length === 0 && (
                <p className="text-xs text-agri-muted">No closed trades yet.</p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
