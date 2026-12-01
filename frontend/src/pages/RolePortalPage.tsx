import React, { useEffect, useState } from 'react';
import {
  Award,
  BarChart3,
  Bot,
  Building2,
  Gavel,
  PackageCheck,
  ShieldCheck,
  ShoppingBag,
  Sprout,
  Timer,
  Truck,
  Wallet,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';

import { ReadAloudButton } from '../components/common/ReadAloudButton';
import { RoleBanner } from '../components/common/RoleBanner';
import { StatCard } from '../components/common/StatCard';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

export const RolePortalPage: React.FC = () => {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [summary, setSummary] = useState({
    listingsCount: 0,
    bidsCount: 0,
    highestBid: 0,
    earnings: 0,
    earlyOrdersCount: 0,
    pointsBalance: 0,
    walletBalance: 0,
    shipmentsCount: 0,
    txCount: 0,
  });

  useEffect(() => {
    if (!user) return;
    Promise.allSettled([
      api.get('/crops', { params: user.role === 'farmer' ? { farmer_id: user.id, status_filter: 'all' } : {} }),
      api.get('/early-orders'),
      api.get('/rewards/me'),
      api.get('/wallets/me'),
      api.get('/logistics/shipments'),
      api.get('/transactions'),
    ]).then(([cropsR, eoR, rewR, walR, shipR, txR]) => {
      const crops = cropsR.status === 'fulfilled' ? cropsR.value.data : [];
      const topBid = crops.reduce(
        (max: number, c: { current_highest_bid?: number | null }) =>
          Math.max(max, c.current_highest_bid || 0),
        0
      );
      const totalBids = crops.reduce(
        (sum: number, c: { bids?: unknown[] }) => sum + (c.bids?.length || 0),
        0
      );
      const txs = txR.status === 'fulfilled' ? txR.value.data : [];
      const totalEarnings = txs.reduce(
        (sum: number, tx: { net_farmer_payout?: number; gross_amount?: number }) =>
          sum + (tx.net_farmer_payout ?? tx.gross_amount ?? 0),
        0
      );
      setSummary({
        listingsCount: crops.length,
        bidsCount: totalBids,
        highestBid: topBid,
        earnings: totalEarnings,
        earlyOrdersCount: eoR.status === 'fulfilled' ? eoR.value.data.length : 0,
        pointsBalance: rewR.status === 'fulfilled' ? rewR.value.data.points_balance : 0,
        walletBalance: walR.status === 'fulfilled' ? walR.value.data.available_balance : 0,
        shipmentsCount: shipR.status === 'fulfilled' ? shipR.value.data.length : 0,
        txCount: txs.length,
      });
    });
  }, [user]);

  if (!user) return null;

  const cardsByRole = {
    farmer: [
      { title: 'Crops Listed', value: summary.listingsCount, subtitle: `${summary.bidsCount} live bids • ₹0 fee`, icon: <Sprout className="h-6 w-6" /> },
      { title: 'Highest Live Bid', value: summary.highestBid ? `₹${summary.highestBid}/kg` : '—', subtitle: 'Real-time WebSocket', icon: <Gavel className="h-6 w-6" /> },
      { title: 'Trade Earnings', value: `₹${summary.earnings.toLocaleString('en-IN')}`, subtitle: `${summary.txCount} trades • ${summary.shipmentsCount} shipments`, icon: <Wallet className="h-6 w-6" /> },
      { title: 'Rewards & Early Orders', value: `${summary.pointsBalance} pts`, subtitle: `${summary.earlyOrdersCount} early orders (+30 pts)`, icon: <Award className="h-6 w-6" /> },
    ],
    buyer: [
      { title: 'Open Farm Lots', value: summary.listingsCount, subtitle: 'Live marketplace', icon: <ShoppingBag className="h-6 w-6" /> },
      { title: 'Prepaid Wallet', value: `₹${summary.walletBalance.toLocaleString('en-IN')}`, subtitle: 'Sandbox gateway', icon: <Wallet className="h-6 w-6" /> },
      { title: 'Early Orders', value: summary.earlyOrdersCount, subtitle: '20% advance escrow', icon: <Timer className="h-6 w-6" /> },
      { title: 'Trade History', value: summary.txCount, subtitle: 'Closed purchases', icon: <Gavel className="h-6 w-6" /> },
    ],
    logistics: [
      { title: 'Active / Open Loads', value: summary.shipmentsCount, subtitle: 'Dispatch queue', icon: <Truck className="h-6 w-6" /> },
      { title: 'Cold-Chain Early Loads', value: summary.earlyOrdersCount, subtitle: 'Refrigerated demand', icon: <Timer className="h-6 w-6" /> },
      { title: 'GPS Mode', value: 'Simulated', subtitle: 'Leaflet live tracking', icon: <PackageCheck className="h-6 w-6" /> },
      { title: 'Freight Intelligence', value: '4-Wk ML', subtitle: 'Route demand & rates', icon: <BarChart3 className="h-6 w-6" /> },
    ],
    trading_centre: [
      { title: 'Active Bulk Lots', value: summary.listingsCount, subtitle: 'APMC auction board', icon: <Building2 className="h-6 w-6" /> },
      { title: 'Early-Order Demand', value: summary.earlyOrdersCount, subtitle: 'Cold-storage planning', icon: <Timer className="h-6 w-6" /> },
      { title: 'Price Board', value: 'Shivamogga', subtitle: 'Agmarknet / Simulated', icon: <BarChart3 className="h-6 w-6" /> },
      { title: 'Transport Loads', value: summary.shipmentsCount, subtitle: 'Tracked shipments', icon: <Truck className="h-6 w-6" /> },
    ],
    admin: [
      { title: 'Open Lots', value: summary.listingsCount, subtitle: 'Moderation ready', icon: <ShieldCheck className="h-6 w-6" /> },
      { title: 'Closed Trades', value: summary.txCount, subtitle: 'Audited ledger', icon: <Gavel className="h-6 w-6" /> },
      { title: 'Shipments', value: summary.shipmentsCount, subtitle: 'Live dispatch status', icon: <Truck className="h-6 w-6" /> },
      { title: 'Drone Fleet Sim', value: '3 Units', subtitle: 'Prototype simulation', icon: <Bot className="h-6 w-6" /> },
    ],
  }[user.role];

  const bannerSubtitle =
    user.role === 'buyer' || user.role === 'trading_centre'
      ? 'All modules live — real-time bidding, early orders, sandbox wallet, Leaflet GPS, LangGraph AI & market intelligence.'
      : 'All modules live — real-time bidding, early orders, Leaflet GPS, LangGraph AI & market intelligence.';

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title={t('nav.dashboard')}
        subtitle={bannerSubtitle}
      />

      <div className="flex items-center justify-end">
        <ReadAloudButton
          label="Read Dashboard Cards Aloud"
          text={cardsByRole.map((c) => `${c.title}: ${c.value}. ${c.subtitle}`).join('. ')}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cardsByRole.map((stat) => (
          <StatCard
            key={stat.title}
            title={stat.title}
            value={stat.value}
            subtitle={stat.subtitle}
            icon={stat.icon}
          />
        ))}
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <div className="agri-card p-6">
          <h2 className="font-display text-xl font-bold text-agri-ink">Role Profile & Quick Actions</h2>
          <dl className="mt-4 grid grid-cols-2 gap-3 rounded-xl border border-agri-border bg-agri-bg/50 p-4 text-sm">
            <div>
              <dt className="text-xs text-agri-muted">Account ID</dt>
              <dd className="font-semibold">#{user.id}</dd>
            </div>
            <div>
              <dt className="text-xs text-agri-muted">Language</dt>
              <dd className="font-semibold uppercase">{user.preferred_language}</dd>
            </div>
            {Object.entries(user.role_details).map(([key, value]) => (
              <div key={key}>
                <dt className="text-xs capitalize text-agri-muted">{key.replace(/_/g, ' ')}</dt>
                <dd className="truncate font-semibold">
                  {Array.isArray(value) ? value.join(', ') : String(value)}
                </dd>
              </div>
            ))}
          </dl>
        </div>

        <div className="agri-card flex flex-col justify-between p-6">
          <div>
            <h2 className="font-display text-xl font-bold text-agri-ink">Direct Shortcuts</h2>
            <p className="mt-1 text-sm text-agri-muted">
              Jump straight to live auctions, market intelligence, voice AI, or dispatch tracking.
            </p>
          </div>
          <div className="mt-5 flex flex-wrap gap-3">
            {user.role === 'farmer' && (
              <Link to="/app/add-crop" className="agri-btn-pill text-xs">
                List Crop (+20 pts)
              </Link>
            )}
            {user.role === 'buyer' && (
              <Link to="/app/marketplace" className="agri-btn-pill text-xs">
                Explore Marketplace
              </Link>
            )}
            {user.role === 'logistics' && (
              <Link to="/app/freight-intel" className="agri-btn-pill text-xs">
                Freight Intelligence
              </Link>
            )}
            {user.role === 'admin' && (
              <Link to="/app/admin" className="agri-btn-pill text-xs">
                Admin Governance & Drones
              </Link>
            )}
            <Link to="/app/market-intel" className="agri-btn-gold text-xs">
              Market Intelligence
            </Link>
            <Link to="/app/ai-voice" className="agri-btn-gold text-xs">
              Voice AI Advisor
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};
