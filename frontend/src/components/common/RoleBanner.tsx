import React from 'react';
import { ShieldCheck } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { UserProfile } from '../../types/auth';
import { SimulationBadge } from './SimulationBadge';

interface RoleBannerProps {
  user: UserProfile;
  title: string;
  subtitle: string;
}

export const RoleBanner: React.FC<RoleBannerProps> = ({ user, title, subtitle }) => {
  const { t } = useTranslation();

  return (
    <div className="relative overflow-hidden rounded-2xl border border-agri-gold/30 bg-gradient-to-r from-[#14392a] via-[#16452d] to-[#2e8b57] p-6 text-[#efe9d6] shadow-lg">
      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-[#e8b24a] px-3 py-0.5 text-xs font-bold uppercase tracking-wide text-[#1c2b1f]">
              {t(`roles.${user.role}.label`)}
            </span>
            {user.is_free_tier && (
              <span className="inline-flex items-center gap-1 rounded-full bg-white/15 px-3 py-0.5 text-xs font-semibold text-white">
                <ShieldCheck className="h-3.5 w-3.5 text-[#e8b24a]" />
                {t('app.freeFarmerBadge')}
              </span>
            )}
          </div>
          <h1 className="mt-3 font-display text-2xl font-bold text-white sm:text-3xl">
            {t('banner.welcome')}, {user.full_name}
          </h1>
          <p className="mt-1 text-sm text-[#efe9d6]/90">
            <span className="font-semibold text-[#e8b24a]">{title}:</span> {subtitle}
          </p>
        </div>

        <div className="flex flex-col items-start gap-2 md:items-end">
          <SimulationBadge label={t('app.simulatedBadge')} />
          <p className="text-xs text-[#efe9d6]/75">
            Mobile: +91 {user.mobile} • {user.is_verified ? 'Verified' : 'Verification Pending'}
          </p>
        </div>
      </div>
    </div>
  );
};
