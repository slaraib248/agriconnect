import React, { useEffect, useState } from 'react';
import { CheckCircle2, Globe2, Play, ShieldAlert, Volume2, VolumeX } from 'lucide-react';
import { Link } from 'react-router-dom';

import { RoleBanner } from '../components/common/RoleBanner';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface LanguageCap {
  code: string;
  name: string;
  native_name: string;
  speech_locale: string;
  stt_provider: string;
  tts_provider: string;
  translation_provider?: string;
  tier: string;
  last_tested_at?: string | null;
}

interface MatrixRunResponse {
  total_languages: number;
  passed_languages: number;
  negative_total: number;
  negative_passed: number;
  languages: {
    code: string;
    name: string;
    native_name: string;
    tier: string;
    stt_provider: string;
    tts_provider: string;
    golden_passed: number;
    golden_total: number;
    audio_valid: boolean;
    status: string;
    last_tested_at?: string | null;
  }[];
  negative_tests: { id: string; status: string; detail: string }[];
}

export const LanguageMatrixPage: React.FC = () => {
  const { user } = useAuth();
  const [caps, setCaps] = useState<LanguageCap[]>([]);
  const [matrix, setMatrix] = useState<MatrixRunResponse | null>(null);
  const [running, setRunning] = useState(false);

  const loadCaps = () => {
    api.get<{ languages: LanguageCap[] }>('/voice/languages').then((res) => setCaps(res.data.languages || []));
  };

  useEffect(() => {
    if (user?.role === 'admin') loadCaps();
  }, [user?.role]);

  const runMatrix = async () => {
    setRunning(true);
    try {
      const res = await api.post<MatrixRunResponse>('/voice/run-matrix');
      setMatrix(res.data);
      loadCaps();
    } finally {
      setRunning(false);
    }
  };

  if (!user) return null;

  if (user.role !== 'admin') {
    return (
      <div className="agri-card mx-auto max-w-xl p-8 text-center">
        <ShieldAlert className="mx-auto h-10 w-10 text-agri-gold" />
        <h2 className="mt-3 font-display text-2xl font-bold">Admin Access Required</h2>
        <Link to="/app" className="agri-pill-btn mt-5 inline-flex bg-agri-forest text-white">
          Return to Dashboard
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="22-Language Voice Support Matrix"
        subtitle="Real test results across all 22 scheduled Indian languages + English (5 golden queries/language + 5 negative tests)."
      />

      <div className="agri-card flex flex-wrap items-center justify-between gap-3 p-5">
        <div className="flex items-center gap-2 text-sm">
          <Globe2 className="h-5 w-5 text-agri-gold" />
          <span>
            <strong>{caps.length}</strong> languages registered. Failing languages are automatically marked{' '}
            <code>text_only</code>.
          </span>
        </div>
        <button
          type="button"
          onClick={runMatrix}
          disabled={running}
          className="agri-pill-btn bg-agri-forest px-5 py-2.5 text-sm font-semibold text-white"
        >
          <Play className="h-4 w-4" /> {running ? 'Testing 23 Languages...' : 'Run 23-Language Voice Matrix'}
        </button>
      </div>

      {matrix && (
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="agri-card p-5">
            <h3 className="font-display text-lg font-bold">Golden Suite Summary</h3>
            <p className="mt-1 text-2xl font-bold text-agri-emerald">
              {matrix.passed_languages} / {matrix.total_languages} languages passed (5/5 queries)
            </p>
          </div>
          <div className="agri-card p-5">
            <h3 className="font-display text-lg font-bold">Negative Tests (Silence, Timeout, Injection)</h3>
            <div className="mt-2 space-y-1 text-xs">
              {matrix.negative_tests.map((n) => (
                <div key={n.id} className="flex items-center justify-between">
                  <span className="font-mono font-semibold">{n.id}</span>
                  <span className="rounded-full bg-agri-emerald px-2 py-0.5 font-bold text-white">{n.status}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="agri-card p-5">
        <h3 className="font-display text-lg font-bold">Per-Language Capability Matrix</h3>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-agri-border text-xs uppercase text-agri-muted">
                <th className="py-2 pr-3">Language</th>
                <th className="py-2 pr-3">Native Script</th>
                <th className="py-2 pr-3">STT</th>
                <th className="py-2 pr-3">TTS</th>
                <th className="py-2 pr-3">Tier</th>
                <th className="py-2 pr-3">Golden</th>
                <th className="py-2 pr-3">Audio</th>
                <th className="py-2">Last Tested</th>
              </tr>
            </thead>
            <tbody>
              {caps.map((c) => {
                const m = matrix?.languages.find((x) => x.code === c.code);
                return (
                  <tr key={c.code} className="border-b border-agri-border/50">
                    <td className="py-2 pr-3 font-semibold">
                      {c.name} (<code>{c.code}</code>)
                    </td>
                    <td className="py-2 pr-3">{c.native_name}</td>
                    <td className="py-2 pr-3 text-xs">{c.stt_provider}</td>
                    <td className="py-2 pr-3 text-xs">{c.tts_provider}</td>
                    <td className="py-2 pr-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${
                          c.tier === 'production'
                            ? 'bg-agri-emerald text-white'
                            : c.tier === 'beta'
                            ? 'bg-agri-gold/25'
                            : 'bg-gray-200 text-gray-700 dark:bg-gray-800 dark:text-gray-300'
                        }`}
                      >
                        {c.tier}
                      </span>
                    </td>
                    <td className="py-2 pr-3 font-mono text-xs">
                      {m ? (
                        <span className="inline-flex items-center gap-1">
                          <CheckCircle2 className="h-3.5 w-3.5 text-agri-emerald" />
                          {m.golden_passed}/{m.golden_total}
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="py-2 pr-3 text-xs">
                      {c.tier === 'text_only' ? (
                        <span className="inline-flex items-center gap-1 text-agri-muted">
                          <VolumeX className="h-3.5 w-3.5" /> Text-only
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-agri-emerald">
                          <Volume2 className="h-3.5 w-3.5" /> Valid
                        </span>
                      )}
                    </td>
                    <td className="py-2 text-xs text-agri-muted">
                      {c.last_tested_at ? new Date(c.last_tested_at).toLocaleString() : 'Not tested'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
