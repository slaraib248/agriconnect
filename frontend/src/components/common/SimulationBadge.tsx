import React from 'react';
import { FlaskConical } from 'lucide-react';

interface SimulationBadgeProps {
  label?: string;
}

export const SimulationBadge: React.FC<SimulationBadgeProps> = ({
  label = 'Prototype Simulation',
}) => (
  <span className="inline-flex items-center gap-1.5 rounded-full border border-agri-gold/50 bg-agri-gold/15 px-3 py-1 text-xs font-semibold text-agri-ink">
    <FlaskConical className="h-3.5 w-3.5 text-agri-gold" />
    {label}
  </span>
);
