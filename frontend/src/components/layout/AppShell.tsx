import React, { useRef, useState } from 'react';
import {
  Award,
  BarChart3,
  Bell,
  Bot,
  ChevronLeft,
  ChevronRight,
  FileSpreadsheet,
  FileText,
  FlaskConical,
  Gavel,
  Globe2,
  LayoutDashboard,
  LogOut,
  Menu,
  Mic,
  Moon,
  PackagePlus,
  ShieldAlert,
  ShoppingBag,
  Sprout,
  Star,
  Store,
  Sun,
  Timer,
  Truck,
  Wallet,
  X,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { NavLink } from 'react-router-dom';

import { useAuth } from '../../context/AuthContext';
import { useNotifications } from '../../context/NotificationContext';
import { useTheme } from '../../context/ThemeContext';
import { ACTIVE_LANGUAGES } from '../../i18n/languages';
import { UserRole } from '../../types/auth';

interface NavItem {
  to: string;
  labelKey: string;
  icon: React.ReactNode;
}

const ROLE_NAV: Record<UserRole, NavItem[]> = {
  farmer: [
    { to: '/app', labelKey: 'nav.dashboard', icon: <LayoutDashboard className="h-5 w-5" /> },
    { to: '/app/add-crop', labelKey: 'nav.addCrop', icon: <PackagePlus className="h-5 w-5" /> },
    { to: '/app/bids', labelKey: 'nav.bids', icon: <Gavel className="h-5 w-5" /> },
    { to: '/app/early-orders', labelKey: 'nav.earlyOrders', icon: <Timer className="h-5 w-5" /> },
    { to: '/app/earnings', labelKey: 'nav.earnings', icon: <Wallet className="h-5 w-5" /> },
    { to: '/app/market-intel', labelKey: 'nav.marketIntel', icon: <BarChart3 className="h-5 w-5" /> },
    { to: '/app/ai-voice', labelKey: 'nav.aiVoice', icon: <Bot className="h-5 w-5" /> },
    { to: '/app/logistics', labelKey: 'nav.logistics', icon: <Truck className="h-5 w-5" /> },
    { to: '/app/rewards', labelKey: 'nav.rewards', icon: <Award className="h-5 w-5" /> },
    { to: '/app/store', labelKey: 'nav.store', icon: <Store className="h-5 w-5" /> },
    { to: '/app/invoices', labelKey: 'nav.invoices', icon: <FileText className="h-5 w-5" /> },
    { to: '/app/reports', labelKey: 'nav.reports', icon: <FileSpreadsheet className="h-5 w-5" /> },
    { to: '/app/reviews', labelKey: 'nav.reviews', icon: <Star className="h-5 w-5" /> },
  ],
  buyer: [
    { to: '/app', labelKey: 'nav.dashboard', icon: <LayoutDashboard className="h-5 w-5" /> },
    { to: '/app/marketplace', labelKey: 'nav.marketplace', icon: <ShoppingBag className="h-5 w-5" /> },
    { to: '/app/early-orders', labelKey: 'nav.earlyOrders', icon: <Timer className="h-5 w-5" /> },
    { to: '/app/wallet', labelKey: 'nav.wallet', icon: <Wallet className="h-5 w-5" /> },
    { to: '/app/market-intel', labelKey: 'nav.marketIntel', icon: <BarChart3 className="h-5 w-5" /> },
    { to: '/app/logistics', labelKey: 'nav.logistics', icon: <Truck className="h-5 w-5" /> },
    { to: '/app/store', labelKey: 'nav.store', icon: <Store className="h-5 w-5" /> },
    { to: '/app/invoices', labelKey: 'nav.invoices', icon: <FileText className="h-5 w-5" /> },
    { to: '/app/reports', labelKey: 'nav.reports', icon: <FileSpreadsheet className="h-5 w-5" /> },
    { to: '/app/ai-voice', labelKey: 'nav.aiVoice', icon: <Bot className="h-5 w-5" /> },
    { to: '/app/reviews', labelKey: 'nav.reviews', icon: <Star className="h-5 w-5" /> },
  ],
  logistics: [
    { to: '/app', labelKey: 'nav.dashboard', icon: <LayoutDashboard className="h-5 w-5" /> },
    { to: '/app/logistics', labelKey: 'nav.logistics', icon: <Truck className="h-5 w-5" /> },
    { to: '/app/freight-intel', labelKey: 'nav.freightIntel', icon: <BarChart3 className="h-5 w-5" /> },
    { to: '/app/invoices', labelKey: 'nav.invoices', icon: <FileText className="h-5 w-5" /> },
    { to: '/app/reports', labelKey: 'nav.reports', icon: <FileSpreadsheet className="h-5 w-5" /> },
    { to: '/app/reviews', labelKey: 'nav.reviews', icon: <Star className="h-5 w-5" /> },
    { to: '/app/ai-voice', labelKey: 'nav.aiVoice', icon: <Bot className="h-5 w-5" /> },
  ],
  trading_centre: [
    { to: '/app', labelKey: 'nav.dashboard', icon: <LayoutDashboard className="h-5 w-5" /> },
    { to: '/app/trading-centre', labelKey: 'nav.tradingHub', icon: <Sprout className="h-5 w-5" /> },
    { to: '/app/bids', labelKey: 'nav.bids', icon: <Gavel className="h-5 w-5" /> },
    { to: '/app/early-orders', labelKey: 'nav.earlyOrders', icon: <Timer className="h-5 w-5" /> },
    { to: '/app/market-intel', labelKey: 'nav.marketIntel', icon: <BarChart3 className="h-5 w-5" /> },
    { to: '/app/wallet', labelKey: 'nav.wallet', icon: <Wallet className="h-5 w-5" /> },
    { to: '/app/invoices', labelKey: 'nav.invoices', icon: <FileText className="h-5 w-5" /> },
    { to: '/app/reports', labelKey: 'nav.reports', icon: <FileSpreadsheet className="h-5 w-5" /> },
    { to: '/app/reviews', labelKey: 'nav.reviews', icon: <Star className="h-5 w-5" /> },
  ],
  admin: [
    { to: '/app', labelKey: 'nav.dashboard', icon: <LayoutDashboard className="h-5 w-5" /> },
    { to: '/app/admin', labelKey: 'nav.admin', icon: <ShieldAlert className="h-5 w-5" /> },
    { to: '/app/admin/datasets-testlab', labelKey: 'nav.datasetsTestLab', icon: <FlaskConical className="h-5 w-5" /> },
    { to: '/app/admin/language-matrix', labelKey: 'nav.languageMatrix', icon: <Globe2 className="h-5 w-5" /> },
    { to: '/app/invoices', labelKey: 'nav.invoices', icon: <FileText className="h-5 w-5" /> },
    { to: '/app/reports', labelKey: 'nav.reports', icon: <FileSpreadsheet className="h-5 w-5" /> },
    { to: '/app/market-intel', labelKey: 'nav.marketIntel', icon: <BarChart3 className="h-5 w-5" /> },
    { to: '/app/logistics', labelKey: 'nav.logistics', icon: <Truck className="h-5 w-5" /> },
    { to: '/app/reviews', labelKey: 'nav.reviews', icon: <Star className="h-5 w-5" /> },
  ],
};

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { t, i18n } = useTranslation();
  const { user, logout, setAppLanguage } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { notifications, unreadCount, markAllRead } = useNotifications();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const navStripRef = useRef<HTMLDivElement | null>(null);

  if (!user) return null;

  const navItems = ROLE_NAV[user.role];

  const renderLinks = (onSelect?: () => void) => (
    <nav className="space-y-1.5 px-3 py-4">
      {navItems.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.to === '/app'}
          onClick={onSelect}
          className={({ isActive }) =>
            `flex min-h-[48px] items-center gap-3 rounded-xl px-4 py-2.5 text-sm font-medium transition-all ${
              isActive
                ? 'bg-[#e8b24a] font-bold text-[#1c2b1f] shadow-md'
                : 'text-[#efe9d6]/85 hover:bg-white/10 hover:text-white'
            }`
          }
        >
          {item.icon}
          <span>{t(item.labelKey)}</span>
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-agri-bg text-agri-ink">
      <aside className="hidden w-68 shrink-0 flex-col bg-agri-chrome text-[#efe9d6] lg:flex">
        <div className="flex items-center gap-3 border-b border-white/10 px-5 py-5">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#e8b24a] text-[#1c2b1f] shadow">
            <Sprout className="h-6 w-6" />
          </div>
          <div>
            <p className="font-display text-lg font-bold leading-tight text-white">{t('app.name')}</p>
            <p className="text-[11px] text-[#e8b24a]">{t(`roles.${user.role}.label`)}</p>
          </div>
        </div>
        <div className="flex-1 overflow-y-auto">{renderLinks()}</div>
        <div className="border-t border-white/10 p-4 text-xs text-[#efe9d6]/70">
          <p className="font-semibold text-[#e8b24a]">JNNCE Shivamogga</p>
          <p className="mt-0.5">{t('app.tagline')}</p>
        </div>
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/50" onClick={() => setDrawerOpen(false)} />
          <aside className="relative z-10 flex w-72 flex-col bg-agri-chrome text-[#efe9d6]">
            <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
              <div className="flex items-center gap-2.5">
                <Sprout className="h-6 w-6 text-[#e8b24a]" />
                <span className="font-display text-lg font-bold text-white">{t('app.name')}</span>
              </div>
              <button
                type="button"
                aria-label="Close menu"
                onClick={() => setDrawerOpen(false)}
                className="flex h-10 w-10 items-center justify-center rounded-lg bg-white/10 text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">{renderLinks(() => setDrawerOpen(false))}</div>
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-white/10 bg-agri-chrome px-4 py-3 text-[#efe9d6] shadow-sm sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <button
                type="button"
                aria-label="Open menu"
                onClick={() => setDrawerOpen(true)}
                className="flex h-11 w-11 items-center justify-center rounded-xl bg-white/10 text-white lg:hidden"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div className="hidden sm:block">
                <p className="font-display text-base font-bold text-white">{t('app.name')}</p>
                <p className="text-xs text-[#e8b24a]">{t('app.hackathon')}</p>
              </div>
            </div>

            <div className="relative flex flex-wrap items-center gap-2">
              <div className="flex min-h-[44px] items-center gap-1.5 rounded-full bg-white/10 px-3 py-1">
                <Globe2 className="h-4 w-4 text-[#e8b24a]" />
                <select
                  aria-label={t('app.language')}
                  value={i18n.language}
                  onChange={(e) => setAppLanguage(e.target.value)}
                  className="bg-transparent text-xs font-semibold text-white focus:outline-none"
                >
                  {ACTIVE_LANGUAGES.map((lang) => (
                    <option key={lang.code} value={lang.code} className="bg-[#14392a] text-white">
                      {lang.nativeName}
                    </option>
                  ))}
                </select>
              </div>

              <button
                type="button"
                onClick={toggleTheme}
                className="flex min-h-[44px] items-center gap-1.5 rounded-full bg-white/10 px-3.5 text-xs font-semibold text-white hover:bg-white/20"
              >
                {theme === 'light' ? (
                  <>
                    <Moon className="h-4 w-4 text-[#e8b24a]" />
                    <span className="hidden sm:inline">{t('app.themeDark')}</span>
                  </>
                ) : (
                  <>
                    <Sun className="h-4 w-4 text-[#e8b24a]" />
                    <span className="hidden sm:inline">{t('app.themeLight')}</span>
                  </>
                )}
              </button>

              <NavLink
                to="/app/ai-voice"
                className="flex min-h-[44px] items-center gap-1.5 rounded-full bg-[#e8b24a] px-3.5 text-xs font-bold text-[#1c2b1f] shadow"
              >
                <Mic className="h-4 w-4" />
                <span className="hidden md:inline">{t('app.voiceAccess')}</span>
              </NavLink>

              <button
                type="button"
                aria-label={t('app.notifications')}
                onClick={() => setNotifOpen((o) => !o)}
                className="relative flex h-11 w-11 items-center justify-center rounded-full bg-white/10 text-white hover:bg-white/20"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-0.5 -top-0.5 flex h-5 min-w-[20px] items-center justify-center rounded-full bg-[#e8b24a] px-1 text-[10px] font-bold text-[#1c2b1f]">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="agri-card absolute right-0 top-14 z-50 w-80 p-4 text-agri-ink shadow-2xl">
                  <div className="flex items-center justify-between border-b border-agri-border pb-2">
                    <span className="font-display text-sm font-bold">Notifications</span>
                    <button type="button" onClick={markAllRead} className="text-xs font-semibold text-agri-emerald">
                      Mark all read
                    </button>
                  </div>
                  <div className="mt-2 max-h-72 space-y-2 overflow-y-auto">
                    {notifications.map((n) => (
                      <div key={n.id} className="rounded-xl border border-agri-border bg-agri-bg/50 p-2.5 text-xs">
                        <p className="font-bold">{n.title}</p>
                        <p className="text-agri-muted">{n.message}</p>
                      </div>
                    ))}
                    {notifications.length === 0 && (
                      <p className="py-4 text-center text-xs text-agri-muted">No notifications yet.</p>
                    )}
                  </div>
                </div>
              )}

              <button
                type="button"
                onClick={logout}
                className="flex min-h-[44px] items-center gap-1.5 rounded-full border border-white/20 px-3.5 text-xs font-semibold text-white hover:bg-[#b23a2b]"
              >
                <LogOut className="h-4 w-4" />
                <span className="hidden sm:inline">{t('app.signOut')}</span>
              </button>
            </div>
          </div>

          {/* Mobile: horizontal scroll with visible left/right arrows; Tablet/Desktop (<lg): wrap onto two rows */}
          <div className="mt-2.5 lg:hidden">
            <div className="flex items-center gap-1.5 md:hidden">
              <button
                type="button"
                aria-label="Scroll menu left"
                onClick={() => navStripRef.current?.scrollBy({ left: -220, behavior: 'smooth' })}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/15 text-white hover:bg-white/25"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <div ref={navStripRef} className="no-scrollbar flex flex-1 gap-2 overflow-x-auto pb-1">
                {navItems.map((item) => (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === '/app'}
                    className={({ isActive }) =>
                      `flex shrink-0 items-center gap-1.5 rounded-full px-3.5 py-2 text-xs font-semibold ${
                        isActive ? 'bg-[#e8b24a] text-[#1c2b1f]' : 'bg-white/10 text-[#efe9d6]'
                      }`
                    }
                  >
                    {item.icon}
                    <span>{t(item.labelKey)}</span>
                  </NavLink>
                ))}
              </div>
              <button
                type="button"
                aria-label="Scroll menu right"
                onClick={() => navStripRef.current?.scrollBy({ left: 220, behavior: 'smooth' })}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/15 text-white hover:bg-white/25"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
            <div className="hidden flex-wrap gap-2 pb-1 md:flex">
              {navItems.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === '/app'}
                  className={({ isActive }) =>
                    `flex shrink-0 items-center gap-1.5 rounded-full px-3.5 py-2 text-xs font-semibold ${
                      isActive ? 'bg-[#e8b24a] text-[#1c2b1f]' : 'bg-white/10 text-[#efe9d6]'
                    }`
                  }
                >
                  {item.icon}
                  <span>{t(item.labelKey)}</span>
                </NavLink>
              ))}
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
};
