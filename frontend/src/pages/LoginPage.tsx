import React, { useState } from 'react';
import {
  Building2,
  CheckCircle2,
  Globe2,
  Moon,
  ShieldAlert,
  ShoppingBag,
  Sprout,
  Sun,
  Tractor,
  Truck,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';

import { SimulationBadge } from '../components/common/SimulationBadge';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { ACTIVE_LANGUAGES, SCHEDULED_LANGUAGES } from '../i18n/languages';
import api from '../services/api';
import { DEMO_ACCOUNT_PRESETS, UserRole } from '../types/auth';

const ROLE_CARDS: { role: UserRole; icon: React.ReactNode; badge?: string }[] = [
  { role: 'farmer', icon: <Tractor className="h-6 w-6" />, badge: 'ALWAYS FREE' },
  { role: 'buyer', icon: <ShoppingBag className="h-6 w-6" /> },
  { role: 'logistics', icon: <Truck className="h-6 w-6" /> },
  { role: 'trading_centre', icon: <Building2 className="h-6 w-6" /> },
  { role: 'admin', icon: <ShieldAlert className="h-6 w-6" /> },
];

export const LoginPage: React.FC = () => {
  const { t, i18n } = useTranslation();
  const { loginWithOtp } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const [selectedRole, setSelectedRole] = useState<UserRole>('farmer');
  const [mobile, setMobile] = useState('9845000001');
  const [fullName, setFullName] = useState('Ramesh Gowda');
  const [district, setDistrict] = useState('Shivamogga');
  const [preferredLanguage, setPreferredLanguage] = useState<string>(i18n.language || 'en');
  const [otp, setOtp] = useState('123456');
  const [otpSentMsg, setOtpSentMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleLanguageChange = (code: string) => {
    setPreferredLanguage(code);
    i18n.changeLanguage(code);
    localStorage.setItem('agri_lang', code);
  };

  const applyPreset = (role: UserRole) => {
    setSelectedRole(role);
    const preset = DEMO_ACCOUNT_PRESETS.find((p) => p.role === role);
    if (preset) {
      setMobile(preset.mobile);
      setFullName(preset.fullName);
      handleLanguageChange(preset.language);
    }
    setOtp('123456');
    setOtpSentMsg('');
    setErrorMsg('');
  };

  const handleRequestOtp = async () => {
    setErrorMsg('');
    setOtpSentMsg('');
    try {
      const res = await api.post('/auth/request-otp', { mobile, role: selectedRole });
      setOtpSentMsg(`${res.data.message} (${res.data.demo_otp_hint})`);
      setOtp('123456');
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Could not generate demo OTP. Check 10-digit mobile number.');
    }
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setSubmitting(true);
    try {
      await loginWithOtp({
        mobile,
        role: selectedRole,
        otp,
        fullName,
        preferredLanguage,
        district,
      });
      navigate('/app');
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Verification failed. Use a valid 10-digit mobile and demo OTP 123456.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-[#0a2418] via-[#16452d] to-[#2e8b57] text-[#efe9d6]">
      {/* Top Bar */}
      <header className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#e8b24a] text-[#1c2b1f] shadow-lg">
            <Sprout className="h-6 w-6" />
          </div>
          <div>
            <p className="font-display text-xl font-bold text-white">{t('app.name')}</p>
            <p className="text-xs text-[#e8b24a]">{t('app.tagline')}</p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <div className="flex min-h-[44px] items-center gap-1.5 rounded-full bg-white/10 px-3">
            <Globe2 className="h-4 w-4 text-[#e8b24a]" />
            <select
              aria-label={t('app.language')}
              value={preferredLanguage}
              onChange={(e) => handleLanguageChange(e.target.value)}
              className="bg-transparent text-xs font-semibold text-white focus:outline-none"
            >
              {ACTIVE_LANGUAGES.map((lang) => (
                <option key={lang.code} value={lang.code} className="bg-[#14392a] text-white">
                  {lang.nativeName} ({lang.name})
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            onClick={toggleTheme}
            className="flex min-h-[44px] items-center gap-1.5 rounded-full bg-white/10 px-3.5 text-xs font-semibold text-white hover:bg-white/20"
          >
            {theme === 'light' ? <Moon className="h-4 w-4 text-[#e8b24a]" /> : <Sun className="h-4 w-4 text-[#e8b24a]" />}
            <span>{theme === 'light' ? t('app.themeDark') : t('app.themeLight')}</span>
          </button>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl gap-8 px-4 pb-12 pt-4 sm:px-6 lg:grid-cols-12 lg:items-start">
        {/* Left: Role Cards + Hackathon Context */}
        <section className="space-y-5 lg:col-span-7">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-[#e8b24a] px-3 py-1 text-xs font-bold text-[#1c2b1f]">
                JNNCE Shivamogga
              </span>
              <span className="rounded-full border border-white/25 bg-white/10 px-3 py-1 text-xs font-semibold text-white">
                {t('app.freeFarmerBadge')}
              </span>
            </div>
            <h1 className="font-display text-3xl font-bold leading-tight text-white sm:text-4xl">
              {t('auth.title')}
            </h1>
            <p className="max-w-2xl text-sm text-[#efe9d6]/85">{t('auth.subtitle')}</p>
          </div>

          <div className="grid gap-3.5 sm:grid-cols-2">
            {ROLE_CARDS.map((card) => {
              const active = selectedRole === card.role;
              return (
                <button
                  key={card.role}
                  type="button"
                  onClick={() => applyPreset(card.role)}
                  className={`flex min-h-[110px] flex-col items-start justify-between rounded-2xl border p-4 text-left transition-all ${
                    active
                      ? 'border-[#e8b24a] bg-[#fffef9] text-[#1c2b1f] shadow-xl ring-2 ring-[#e8b24a]/60'
                      : 'border-white/20 bg-white/10 text-white hover:bg-white/15'
                  }`}
                >
                  <div className="flex w-full items-center justify-between gap-2">
                    <div
                      className={`flex h-11 w-11 items-center justify-center rounded-xl ${
                        active ? 'bg-[#16452d] text-[#e8b24a]' : 'bg-white/15 text-[#e8b24a]'
                      }`}
                    >
                      {card.icon}
                    </div>
                    {card.badge && (
                      <span className="rounded-full bg-[#2e8b57] px-2.5 py-0.5 text-[10px] font-bold text-white">
                        {card.badge}
                      </span>
                    )}
                  </div>
                  <div className="mt-3">
                    <p className="font-display text-base font-bold">{t(`roles.${card.role}.label`)}</p>
                    <p className={`mt-1 text-xs ${active ? 'text-[#667060]' : 'text-[#efe9d6]/80'}`}>
                      {t(`roles.${card.role}.desc`)}
                    </p>
                  </div>
                </button>
              );
            })}
          </div>

          <div className="rounded-2xl border border-white/15 bg-black/20 p-4 text-xs text-[#efe9d6]/85">
            <p className="font-semibold text-[#e8b24a]">{t('auth.scheduledNotice')}</p>
            <p className="mt-1 opacity-80">
              {SCHEDULED_LANGUAGES.length} languages registered:{' '}
              {SCHEDULED_LANGUAGES.slice(0, 8)
                .map((l) => l.nativeName)
                .join(' • ')}{' '}
              +{SCHEDULED_LANGUAGES.length - 8} more
            </p>
          </div>
        </section>

        {/* Right: OTP Verification Card */}
        <section className="lg:col-span-5">
          <form
            onSubmit={handleLogin}
            className="agri-card space-y-4 p-6 text-agri-ink shadow-2xl sm:p-7"
          >
            <div className="flex items-center justify-between gap-2 border-b border-agri-border pb-4">
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-agri-emerald">
                  {t(`roles.${selectedRole}.label`)}
                </p>
                <h2 className="font-display text-2xl font-bold text-agri-ink">
                  {t('auth.verifyLogin')}
                </h2>
              </div>
              <SimulationBadge label="Demo OTP" />
            </div>

            <div>
              <label className="block text-xs font-semibold text-agri-muted">
                {t('auth.mobileLabel')}
              </label>
              <div className="mt-1.5 flex gap-2">
                <input
                  type="tel"
                  required
                  value={mobile}
                  onChange={(e) => setMobile(e.target.value)}
                  placeholder={t('auth.mobilePlaceholder')}
                  className="min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-4 text-sm text-agri-ink focus:border-agri-primary focus:outline-none"
                />
                <button
                  type="button"
                  onClick={handleRequestOtp}
                  className="agri-btn-gold shrink-0 px-4 text-xs"
                >
                  {t('auth.sendOtp')}
                </button>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-agri-muted">
                  {t('auth.nameLabel')}
                </label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder={t('auth.namePlaceholder')}
                  className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-4 text-sm text-agri-ink focus:border-agri-primary focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-agri-muted">
                  {t('auth.districtLabel')}
                </label>
                <input
                  type="text"
                  value={district}
                  onChange={(e) => setDistrict(e.target.value)}
                  className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-4 text-sm text-agri-ink focus:border-agri-primary focus:outline-none"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-agri-muted">
                  {t('auth.otpLabel')}
                </label>
                <input
                  type="text"
                  required
                  value={otp}
                  onChange={(e) => setOtp(e.target.value)}
                  className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-4 text-sm font-bold tracking-widest text-agri-ink focus:border-agri-primary focus:outline-none"
                />
                <p className="mt-1 text-[11px] text-agri-muted">{t('auth.otpHint')}</p>
              </div>

              <div>
                <label className="block text-xs font-semibold text-agri-muted">
                  {t('auth.preferredLanguage')}
                </label>
                <select
                  value={preferredLanguage}
                  onChange={(e) => handleLanguageChange(e.target.value)}
                  className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm text-agri-ink focus:border-agri-primary focus:outline-none"
                >
                  {ACTIVE_LANGUAGES.map((lang) => (
                    <option key={lang.code} value={lang.code}>
                      {lang.nativeName} ({lang.name})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {otpSentMsg && (
              <div className="flex items-center gap-2 rounded-xl border border-agri-emerald/40 bg-agri-emerald/10 px-3 py-2 text-xs text-agri-ink">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-agri-emerald" />
                <span>{otpSentMsg}</span>
              </div>
            )}

            {errorMsg && (
              <div className="rounded-xl border border-agri-danger/40 bg-agri-danger/10 px-3 py-2 text-xs font-medium text-agri-danger">
                {errorMsg}
              </div>
            )}

            <button type="submit" disabled={submitting} className="agri-btn-pill w-full text-base">
              {submitting ? 'Verifying...' : t('auth.verifyLogin')}
            </button>

            <div className="border-t border-agri-border pt-4">
              <p className="mb-2 text-xs font-semibold text-agri-muted">{t('auth.quickDemo')}</p>
              <div className="flex flex-wrap gap-1.5">
                {DEMO_ACCOUNT_PRESETS.map((preset) => (
                  <button
                    key={preset.role}
                    type="button"
                    onClick={() => applyPreset(preset.role)}
                    className={`rounded-full border px-3 py-1.5 text-xs font-medium transition ${
                      selectedRole === preset.role
                        ? 'border-agri-gold bg-agri-gold/20 text-agri-ink'
                        : 'border-agri-border hover:border-agri-gold'
                    }`}
                  >
                    {t(`roles.${preset.role}.label`)} • {preset.mobile}
                  </button>
                ))}
              </div>
            </div>
          </form>
        </section>
      </main>
    </div>
  );
};
