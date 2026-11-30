import React from 'react';

interface StatCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon: React.ReactNode;
}

export const StatCard: React.FC<StatCardProps> = ({ title, value, subtitle, icon }) => (
  <div className="agri-stat-card flex items-start justify-between gap-4">
    <div>
      <p className="text-xs font-semibold uppercase tracking-wider text-agri-muted">{title}</p>
      <p className="mt-2 font-display text-2xl font-bold text-agri-ink sm:text-3xl">{value}</p>
      {subtitle && <p className="mt-1 text-xs text-agri-muted">{subtitle}</p>}
    </div>
    <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-agri-gold/15 text-agri-primary">
      {icon}
    </div>
  </div>
);
