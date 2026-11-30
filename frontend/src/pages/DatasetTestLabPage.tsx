import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Database,
  Download,
  FileSpreadsheet,
  FlaskConical,
  Globe,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Upload,
  XCircle,
} from 'lucide-react';
import { Link } from 'react-router-dom';

import { RoleBanner } from '../components/common/RoleBanner';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface DatasetSummary {
  id: number;
  name: string;
  source_type: string;
  url?: string | null;
  licence: string;
  sha256: string;
  rows_total: number;
  rows_valid: number;
  rows_quarantined: number;
  quality_score: number;
  status: string;
  column_mapping: Record<string, string | null>;
  profile: {
    row_count?: number;
    headers?: string[];
    columns?: Record<string, { non_null: number; nulls: number; unique: number; samples: string[] }>;
  };
  created_at?: string | null;
  approved_at?: string | null;
}

interface DatasetDetail extends DatasetSummary {
  staging_preview: { row_index: number; is_valid: boolean; raw: Record<string, unknown>; normalized: Record<string, unknown> }[];
  quarantine_rows: { row_index: number; reason: string; raw: Record<string, unknown> }[];
}

interface ModelEntry {
  id: number;
  model_name: string;
  version: string;
  dataset_id?: number | null;
  baseline_mae: number;
  model_mae: number;
  model_rmse: number;
  model_mape: number;
  is_promoted: boolean;
  status: string;
  notes: string;
  created_at?: string | null;
}

interface TestCaseMeta {
  id: string;
  category: string;
  name: string;
  source_file?: string;
}

interface TestCaseResult {
  case_id: string;
  category: string;
  name: string;
  status: 'passed' | 'failed';
  duration_ms: number;
  detail: string;
}

interface TestRun {
  run_id: number;
  category: string;
  total_cases: number;
  passed_cases: number;
  failed_cases: number;
  results: TestCaseResult[];
  created_at?: string | null;
}

const CANONICAL_FIELDS = [
  'crop_name',
  'market_name',
  'district',
  'state',
  'min_price',
  'modal_price',
  'max_price',
  'unit',
  'recorded_date',
];

const TEMPLATE_STORAGE_KEY = 'agriconnect_column_mapping_templates_v1';

export const DatasetTestLabPage: React.FC = () => {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState<'datasets' | 'models' | 'testlab'>('datasets');
  const [wizardStep, setWizardStep] = useState<1 | 2 | 3 | 4>(1);
  const [sourceMode, setSourceMode] = useState<'upload' | 'kaggle' | 'url' | 'datagovin' | 'sample'>('upload');

  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [selectedDataset, setSelectedDataset] = useState<DatasetDetail | null>(null);
  const [mappingDraft, setMappingDraft] = useState<Record<string, string | null>>({});
  const [templateName, setTemplateName] = useState('Agmarknet Standard');
  const [savedTemplates, setSavedTemplates] = useState<Record<string, Record<string, string | null>>>(() => {
    try {
      return JSON.parse(localStorage.getItem(TEMPLATE_STORAGE_KEY) || '{}');
    } catch {
      return {};
    }
  });

  // Import form states
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState('');
  const [licence, setLicence] = useState('Open Government Data License - India');
  const [kaggleSlug, setKaggleSlug] = useState('');
  const [csvUrl, setCsvUrl] = useState('');
  const [dataGovId, setDataGovId] = useState('');
  const [sampleName, setSampleName] = useState<'sample_agmarknet.csv' | 'bad_agmarknet.csv'>('sample_agmarknet.csv');

  // Models tab state
  const [models, setModels] = useState<ModelEntry[]>([]);
  const [retrainCropFilter, setRetrainCropFilter] = useState('All Crops / Markets');
  const [retrainMinRows, setRetrainMinRows] = useState(16);
  const [retrainResult, setRetrainResult] = useState<{
    status: string;
    promoted: boolean;
    message: string;
    baseline?: { mae: number; rmse: number; mape: number };
    model?: { mae: number; rmse: number; mape: number };
  } | null>(null);

  // Test Lab tab state
  const [testCases, setTestCases] = useState<TestCaseMeta[]>([]);
  const [testCategory, setTestCategory] = useState('all');
  const [latestRun, setLatestRun] = useState<TestRun | null>(null);
  const [runHistory, setRunHistory] = useState<TestRun[]>([]);

  // UX feedback
  const [loading, setLoading] = useState(false);
  const [progressMsg, setProgressMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [kaggleMissingHint, setKaggleMissingHint] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [dsRes, modRes, caseRes, histRes] = await Promise.all([
        api.get<DatasetSummary[]>('/datasets'),
        api.get<ModelEntry[]>('/models/registry'),
        api.get<TestCaseMeta[]>('/testlab/cases'),
        api.get<TestRun[]>('/testlab/history'),
      ]);
      setDatasets(dsRes.data);
      setModels(modRes.data);
      setTestCases(caseRes.data);
      setRunHistory(histRes.data);
      if (histRes.data.length > 0 && !latestRun) {
        setLatestRun(histRes.data[0]);
      }
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Failed to load Datasets & Test Lab data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (user?.role === 'admin') {
      loadAll();
    }
    return () => {
      wsRef.current?.close();
    };
  }, [user?.role]);

  const inspectDataset = async (datasetId: number, jumpStep: 2 | 3 | 4 = 2) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.get<DatasetDetail>(`/datasets/${datasetId}`);
      setSelectedDataset(res.data);
      setMappingDraft(res.data.column_mapping || {});
      setWizardStep(jumpStep);
      // Connect WS progress listener
      wsRef.current?.close();
      const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const ws = new WebSocket(`${proto}://${window.location.host}/ws/datasets/${datasetId}`);
      ws.onmessage = (ev) => {
        try {
          const payload = JSON.parse(ev.data);
          if (payload.message) setProgressMsg(payload.message);
        } catch {
          // ignore
        }
      };
      wsRef.current = ws;
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Unable to inspect dataset.');
    } finally {
      setLoading(false);
    }
  };

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setErrorMsg(null);
    setKaggleMissingHint(false);
    setProgressMsg('Ingesting dataset, computing SHA-256 & profiling columns...');
    try {
      let resData: DatasetSummary;
      if (sourceMode === 'upload') {
        if (!uploadFile) {
          setErrorMsg('Please select a CSV, XLSX, JSON, or ZIP file.');
          setLoading(false);
          setProgressMsg(null);
          return;
        }
        const fd = new FormData();
        fd.append('file', uploadFile);
        fd.append('name', datasetName || uploadFile.name);
        fd.append('licence', licence);
        const res = await api.post<DatasetSummary>('/datasets/upload', fd, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        resData = res.data;
      } else if (sourceMode === 'kaggle') {
        const res = await api.post<DatasetSummary>('/datasets/import-kaggle', {
          slug: kaggleSlug,
          name: datasetName || undefined,
          licence,
        });
        resData = res.data;
      } else if (sourceMode === 'url') {
        const res = await api.post<DatasetSummary>('/datasets/import-url', {
          url: csvUrl,
          name: datasetName || undefined,
          licence,
        });
        resData = res.data;
      } else if (sourceMode === 'datagovin') {
        const res = await api.post<DatasetSummary>('/datasets/import-datagovin', {
          resource_id: dataGovId,
          name: datasetName || undefined,
          licence,
        });
        resData = res.data;
      } else {
        const res = await api.post<DatasetSummary>('/datasets/import-sample', { sample_name: sampleName });
        resData = res.data;
      }

      setProgressMsg(`Staged & validated ${resData.rows_total} rows (Quality: ${resData.quality_score}%).`);
      await loadAll();
      await inspectDataset(resData.id, 2);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || 'Import failed.';
      setErrorMsg(detail);
      if (detail.includes('KAGGLE_USERNAME') || detail.includes('KAGGLE_KEY')) {
        setKaggleMissingHint(true);
      }
      setProgressMsg(null);
    } finally {
      setLoading(false);
    }
  };

  const handleSaveTemplate = () => {
    if (!templateName.trim()) return;
    const next = { ...savedTemplates, [templateName.trim()]: mappingDraft };
    setSavedTemplates(next);
    localStorage.setItem(TEMPLATE_STORAGE_KEY, JSON.stringify(next));
    setProgressMsg(`Saved column mapping template "${templateName.trim()}".`);
  };

  const handleApplyMapping = async () => {
    if (!selectedDataset) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      await api.post(`/datasets/${selectedDataset.id}/map-validate`, { column_mapping: mappingDraft });
      await loadAll();
      await inspectDataset(selectedDataset.id, 4);
      setProgressMsg('Normalized units/dates & updated quarantine report.');
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Validation failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleApprove = async (datasetId: number) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.post<{ inserted_rows: number; source_label: string }>(`/datasets/${datasetId}/approve`);
      setProgressMsg(`Approved! Upserted ${res.data.inserted_rows} rows (${res.data.source_label}).`);
      await loadAll();
      await inspectDataset(datasetId, 4);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Approval failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleRollback = async (datasetId: number) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.post<{ removed_rows: number }>(`/datasets/${datasetId}/rollback`);
      setProgressMsg(`Rolled back dataset #${datasetId}: removed ${res.data.removed_rows} market price rows.`);
      await loadAll();
      await inspectDataset(datasetId, 4);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Rollback failed.');
    } finally {
      setLoading(false);
    }
  };

  const downloadQuarantineCsv = () => {
    if (!selectedDataset || selectedDataset.quarantine_rows.length === 0) return;
    const headers = ['row_index', 'reason', 'raw_json'];
    const lines = [
      headers.join(','),
      ...selectedDataset.quarantine_rows.map((q) =>
        [q.row_index, `"${q.reason.replace(/"/g, '""')}"`, `"${JSON.stringify(q.raw).replace(/"/g, '""')}"`].join(','),
      ),
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `quarantine_dataset_${selectedDataset.id}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleRetrain = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.post('/models/retrain', {
        dataset_id: selectedDataset?.status === 'approved' ? selectedDataset.id : null,
        min_rows: retrainMinRows,
      });
      setRetrainResult(res.data);
      await loadAll();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Model retraining failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleRunTests = async (cat: string) => {
    setLoading(true);
    setErrorMsg(null);
    setProgressMsg(`Running Test Lab suite (${cat})...`);
    try {
      const res = await api.post<TestRun>('/testlab/run', { category: cat });
      setLatestRun(res.data);
      setProgressMsg(`Completed ${res.data.passed_cases}/${res.data.total_cases} cases.`);
      await loadAll();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Test Lab run failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleExportTestCsv = async () => {
    try {
      const res = await api.get('/testlab/export.csv', { responseType: 'blob' });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'testlab_history.csv';
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setErrorMsg('Failed to export Test Lab CSV.');
    }
  };

  const dateRangeText = useMemo(() => {
    if (!selectedDataset?.staging_preview?.length) return 'N/A';
    const dates = selectedDataset.staging_preview
      .map((s) => String(s.normalized?.recorded_date || s.raw?.Arrival_Date || s.raw?.recorded_date || ''))
      .filter(Boolean)
      .sort();
    if (!dates.length) return 'N/A';
    return `${dates[0]} → ${dates[dates.length - 1]}`;
  }, [selectedDataset]);

  if (!user) return null;

  if (user.role !== 'admin') {
    return (
      <div className="agri-card mx-auto max-w-xl p-8 text-center">
        <ShieldAlert className="mx-auto h-10 w-10 text-agri-gold" />
        <h2 className="mt-3 font-display text-2xl font-bold">Admin Access Required</h2>
        <p className="mt-2 text-sm text-agri-muted">
          Dataset Import, Model Retraining, and Test Lab controls are restricted to Admin users.
        </p>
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
        title="Dataset Import & Test Lab"
        subtitle="Import Agmarknet/Kaggle/URL datasets, quarantine bad rows, retrain Ridge price models, and run YAML verification suites."
      />

      {/* Licence & Security Reminder */}
      <div className="agri-card flex flex-wrap items-center justify-between gap-3 border-l-4 border-l-agri-gold p-4 text-sm">
        <div className="flex items-center gap-2.5">
          <AlertTriangle className="h-5 w-5 shrink-0 text-agri-gold" />
          <span>
            <strong>Licence & Attribution Check:</strong> Always verify each dataset&apos;s licence before approving into live{' '}
            <code>market_prices</code>. Approved datasets automatically label charts with <code>Source: &lt;name&gt; (&lt;licence&gt;)</code>.
          </span>
        </div>
        <button
          onClick={loadAll}
          disabled={loading}
          className="agri-pill-btn border border-agri-border bg-agri-ivory text-xs font-semibold dark:bg-agri-card"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {/* Top Navigation Pills */}
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => setActiveTab('datasets')}
          className={`agri-pill-btn text-sm font-semibold ${
            activeTab === 'datasets' ? 'bg-agri-forest text-white' : 'border border-agri-border bg-agri-card'
          }`}
        >
          <Database className="h-4 w-4" /> Datasets ({datasets.length})
        </button>
        <button
          onClick={() => setActiveTab('models')}
          className={`agri-pill-btn text-sm font-semibold ${
            activeTab === 'models' ? 'bg-agri-forest text-white' : 'border border-agri-border bg-agri-card'
          }`}
        >
          <Cpu className="h-4 w-4" /> Models ({models.length})
        </button>
        <button
          onClick={() => setActiveTab('testlab')}
          className={`agri-pill-btn text-sm font-semibold ${
            activeTab === 'testlab' ? 'bg-agri-forest text-white' : 'border border-agri-border bg-agri-card'
          }`}
        >
          <FlaskConical className="h-4 w-4" /> Test Lab ({testCases.length} cases)
        </button>
      </div>

      {/* Live Progress / Error Banners */}
      {progressMsg && (
        <div className="rounded-2xl border border-agri-emerald/40 bg-agri-emerald/10 px-4 py-3 text-sm text-agri-forest dark:text-emerald-200">
          <Sparkles className="mr-2 inline h-4 w-4" />
          {progressMsg}
        </div>
      )}
      {errorMsg && (
        <div className="rounded-2xl border border-red-400/50 bg-red-50 px-4 py-3 text-sm text-red-800 dark:bg-red-950/40 dark:text-red-200">
          <XCircle className="mr-2 inline h-4 w-4" />
          {errorMsg}
          {kaggleMissingHint && (
            <button
              type="button"
              onClick={() => {
                setSourceMode('upload');
                setErrorMsg(null);
              }}
              className="ml-3 underline font-semibold"
            >
              Switch to Manual File Upload →
            </button>
          )}
        </div>
      )}

      {/* ==================== TAB 1: DATASETS ==================== */}
      {activeTab === 'datasets' && (
        <div className="space-y-6">
          {/* Wizard Stepper */}
          <div className="agri-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-agri-border pb-4">
              <div>
                <h2 className="font-display text-xl font-bold">Dataset Ingestion Wizard</h2>
                <p className="text-xs text-agri-muted">Source → Profile → Column Mapping → Validation &amp; Approval</p>
              </div>
              <div className="flex flex-wrap gap-2 text-xs font-semibold">
                {[
                  { n: 1, label: '1. Source' },
                  { n: 2, label: '2. Profile' },
                  { n: 3, label: '3. Mapping' },
                  { n: 4, label: '4. Validation' },
                ].map((s) => (
                  <button
                    key={s.n}
                    disabled={s.n > 1 && !selectedDataset}
                    onClick={() => setWizardStep(s.n as 1 | 2 | 3 | 4)}
                    className={`rounded-full px-3 py-1 transition ${
                      wizardStep === s.n
                        ? 'bg-agri-gold text-agri-forest font-bold'
                        : 'bg-agri-ivory text-agri-muted disabled:opacity-40 dark:bg-black/20'
                    }`}
                  >
                    {s.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Step 1: Source */}
            {wizardStep === 1 && (
              <form onSubmit={handleImport} className="mt-5 space-y-4">
                <div className="flex flex-wrap gap-2">
                  {[
                    { id: 'upload', label: 'File Upload (CSV/XLSX/JSON/ZIP)', icon: <Upload className="h-3.5 w-3.5" /> },
                    { id: 'kaggle', label: 'Kaggle Slug', icon: <Database className="h-3.5 w-3.5" /> },
                    { id: 'url', label: 'CSV URL (Allowlist)', icon: <Globe className="h-3.5 w-3.5" /> },
                    { id: 'datagovin', label: 'data.gov.in API', icon: <FileSpreadsheet className="h-3.5 w-3.5" /> },
                    { id: 'sample', label: 'Agmarknet Sample', icon: <Sparkles className="h-3.5 w-3.5" /> },
                  ].map((m) => (
                    <button
                      type="button"
                      key={m.id}
                      onClick={() => setSourceMode(m.id as typeof sourceMode)}
                      className={`agri-pill-btn text-xs font-semibold ${
                        sourceMode === m.id ? 'bg-agri-forest text-white' : 'border border-agri-border'
                      }`}
                    >
                      {m.icon} {m.label}
                    </button>
                  ))}
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wide text-agri-muted">
                      Dataset Display Name
                    </label>
                    <input
                      type="text"
                      value={datasetName}
                      onChange={(e) => setDatasetName(e.target.value)}
                      placeholder="e.g. Karnataka Agmarknet Mandi Prices 2026"
                      className="mt-1 w-full rounded-xl border border-agri-border bg-transparent px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wide text-agri-muted">
                      Licence (Required for attribution)
                    </label>
                    <input
                      type="text"
                      value={licence}
                      onChange={(e) => setLicence(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-agri-border bg-transparent px-3 py-2 text-sm"
                    />
                  </div>
                </div>

                {sourceMode === 'upload' && (
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wide text-agri-muted">
                      Select Dataset File (.csv, .xlsx, .json, .zip)
                    </label>
                    <input
                      type="file"
                      accept=".csv,.xlsx,.json,.zip"
                      onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                      className="mt-1 w-full rounded-xl border border-dashed border-agri-border p-3 text-sm"
                    />
                  </div>
                )}

                {sourceMode === 'kaggle' && (
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wide text-agri-muted">
                      Kaggle Dataset Slug (owner/dataset-name)
                    </label>
                    <input
                      type="text"
                      value={kaggleSlug}
                      onChange={(e) => setKaggleSlug(e.target.value)}
                      placeholder="e.g. arjun/agmarknet-commodity-prices"
                      className="mt-1 w-full rounded-xl border border-agri-border bg-transparent px-3 py-2 text-sm"
                    />
                    <p className="mt-1 text-xs text-agri-muted">
                      Uses <code>KAGGLE_USERNAME</code> &amp; <code>KAGGLE_KEY</code> from backend <code>.env</code> only.
                    </p>
                  </div>
                )}

                {sourceMode === 'url' && (
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wide text-agri-muted">
                      Public CSV / JSON URL (Domain Allowlisted)
                    </label>
                    <input
                      type="url"
                      value={csvUrl}
                      onChange={(e) => setCsvUrl(e.target.value)}
                      placeholder="https://raw.githubusercontent.com/..."
                      className="mt-1 w-full rounded-xl border border-agri-border bg-transparent px-3 py-2 text-sm"
                    />
                  </div>
                )}

                {sourceMode === 'datagovin' && (
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wide text-agri-muted">
                      data.gov.in Resource ID
                    </label>
                    <input
                      type="text"
                      value={dataGovId}
                      onChange={(e) => setDataGovId(e.target.value)}
                      placeholder="e.g. 9ef84268-d588-465a-a308-a864a43d0070"
                      className="mt-1 w-full rounded-xl border border-agri-border bg-transparent px-3 py-2 text-sm"
                    />
                  </div>
                )}

                {sourceMode === 'sample' && (
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wide text-agri-muted">
                      Built-in Demo Fixture
                    </label>
                    <select
                      value={sampleName}
                      onChange={(e) => setSampleName(e.target.value as 'sample_agmarknet.csv' | 'bad_agmarknet.csv')}
                      className="mt-1 w-full rounded-xl border border-agri-border bg-agri-card px-3 py-2 text-sm"
                    >
                      <option value="sample_agmarknet.csv">sample_agmarknet.csv (Quintal→kg + mixed sample)</option>
                      <option value="bad_agmarknet.csv">bad_agmarknet.csv (Deliberate errors for quarantine demo)</option>
                    </select>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={loading}
                  className="agri-pill-btn bg-agri-forest px-5 py-2.5 text-sm font-semibold text-white"
                >
                  <Upload className="h-4 w-4" /> {loading ? 'Ingesting...' : 'Stage & Profile Dataset'}
                </button>
              </form>
            )}

            {/* Step 2: Profile */}
            {wizardStep === 2 && selectedDataset && (
              <div className="mt-5 space-y-4">
                <div className="grid gap-3 sm:grid-cols-4">
                  <div className="rounded-xl border border-agri-border p-3">
                    <p className="text-xs text-agri-muted">Total Staged Rows</p>
                    <p className="font-display text-2xl font-bold">{selectedDataset.rows_total}</p>
                  </div>
                  <div className="rounded-xl border border-agri-border p-3">
                    <p className="text-xs text-agri-muted">Valid Rows</p>
                    <p className="font-display text-2xl font-bold text-agri-emerald">{selectedDataset.rows_valid}</p>
                  </div>
                  <div className="rounded-xl border border-agri-border p-3">
                    <p className="text-xs text-agri-muted">Quarantined</p>
                    <p className="font-display text-2xl font-bold text-amber-600">{selectedDataset.rows_quarantined}</p>
                  </div>
                  <div className="rounded-xl border border-agri-border p-3">
                    <p className="text-xs text-agri-muted">Date Range</p>
                    <p className="mt-1 text-sm font-bold">{dateRangeText}</p>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-agri-border text-agri-muted">
                        <th className="py-2 pr-3">Column</th>
                        <th className="py-2 pr-3">Non-Null</th>
                        <th className="py-2 pr-3">Nulls</th>
                        <th className="py-2 pr-3">Unique</th>
                        <th className="py-2">Samples</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(selectedDataset.profile?.columns || {}).map(([col, stats]) => (
                        <tr key={col} className="border-b border-agri-border/50">
                          <td className="py-2 pr-3 font-semibold">{col}</td>
                          <td className="py-2 pr-3">{stats.non_null}</td>
                          <td className="py-2 pr-3">{stats.nulls}</td>
                          <td className="py-2 pr-3">{stats.unique}</td>
                          <td className="py-2 text-agri-muted">{stats.samples.join(', ')}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="flex justify-end">
                  <button
                    onClick={() => setWizardStep(3)}
                    className="agri-pill-btn bg-agri-forest text-sm font-semibold text-white"
                  >
                    Next: Column Mapping →
                  </button>
                </div>
              </div>
            )}

            {/* Step 3: Column Mapping */}
            {wizardStep === 3 && selectedDataset && (
              <div className="mt-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm text-agri-muted">
                    Auto-suggested column mappings for <strong>{selectedDataset.name}</strong>. Adjust if needed or apply a saved template.
                  </p>
                  <div className="flex flex-wrap items-center gap-2">
                    {Object.keys(savedTemplates).length > 0 && (
                      <select
                        onChange={(e) => {
                          if (e.target.value && savedTemplates[e.target.value]) {
                            setMappingDraft(savedTemplates[e.target.value]);
                          }
                        }}
                        defaultValue=""
                        className="rounded-xl border border-agri-border bg-agri-card px-2.5 py-1.5 text-xs"
                      >
                        <option value="">Load saved template...</option>
                        {Object.keys(savedTemplates).map((t) => (
                          <option key={t} value={t}>
                            {t}
                          </option>
                        ))}
                      </select>
                    )}
                    <input
                      type="text"
                      value={templateName}
                      onChange={(e) => setTemplateName(e.target.value)}
                      className="rounded-xl border border-agri-border bg-transparent px-2.5 py-1.5 text-xs"
                      placeholder="Template name"
                    />
                    <button
                      type="button"
                      onClick={handleSaveTemplate}
                      className="agri-pill-btn border border-agri-border text-xs font-semibold"
                    >
                      Save Template
                    </button>
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-3">
                  {CANONICAL_FIELDS.map((field) => (
                    <div key={field} className="rounded-xl border border-agri-border p-3">
                      <label className="block text-xs font-bold uppercase text-agri-muted">{field}</label>
                      <select
                        value={mappingDraft[field] || ''}
                        onChange={(e) => setMappingDraft({ ...mappingDraft, [field]: e.target.value || null })}
                        className="mt-1.5 w-full rounded-lg border border-agri-border bg-agri-card px-2 py-1.5 text-sm"
                      >
                        <option value="">(Unmapped)</option>
                        {(selectedDataset.profile?.headers || []).map((h) => (
                          <option key={h} value={h}>
                            {h}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>

                <div className="flex justify-end gap-2">
                  <button
                    onClick={() => setWizardStep(4)}
                    className="agri-pill-btn border border-agri-border text-sm font-semibold"
                  >
                    Skip to Validation Report
                  </button>
                  <button
                    onClick={handleApplyMapping}
                    disabled={loading}
                    className="agri-pill-btn bg-agri-forest text-sm font-semibold text-white"
                  >
                    Normalize &amp; Validate →
                  </button>
                </div>
              </div>
            )}

            {/* Step 4: Validation Report & Quarantine */}
            {wizardStep === 4 && selectedDataset && (
              <div className="mt-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-agri-border bg-agri-ivory/60 p-4 dark:bg-black/20">
                  <div>
                    <p className="text-xs font-semibold uppercase text-agri-muted">Validation Quality Score</p>
                    <p className="font-display text-3xl font-bold text-agri-forest dark:text-agri-gold">
                      {selectedDataset.quality_score}%
                    </p>
                    <p className="text-xs text-agri-muted">
                      Before: {selectedDataset.rows_total} rows → Valid: {selectedDataset.rows_valid} | Quarantined:{' '}
                      {selectedDataset.rows_quarantined} • Status: <strong>{selectedDataset.status}</strong>
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {selectedDataset.quarantine_rows.length > 0 && (
                      <button
                        onClick={downloadQuarantineCsv}
                        className="agri-pill-btn border border-agri-border text-xs font-semibold"
                      >
                        <Download className="h-3.5 w-3.5" /> Quarantine CSV
                      </button>
                    )}
                    <button
                      onClick={() => handleApprove(selectedDataset.id)}
                      disabled={loading || selectedDataset.rows_valid === 0}
                      className="agri-pill-btn bg-agri-forest text-xs font-semibold text-white disabled:opacity-40"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Approve &amp; Upsert
                    </button>
                    <button
                      onClick={() => handleRollback(selectedDataset.id)}
                      disabled={loading}
                      className="agri-pill-btn border border-red-400 text-xs font-semibold text-red-700 dark:text-red-300"
                    >
                      <RotateCcw className="h-3.5 w-3.5" /> Rollback
                    </button>
                  </div>
                </div>

                {selectedDataset.quarantine_rows.length > 0 ? (
                  <div>
                    <h4 className="mb-2 text-sm font-bold text-amber-700 dark:text-amber-300">
                      Quarantined Rows ({selectedDataset.quarantine_rows.length})
                    </h4>
                    <div className="max-h-64 overflow-y-auto rounded-xl border border-agri-border">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-agri-ivory dark:bg-black/30">
                          <tr>
                            <th className="p-2">Row #</th>
                            <th className="p-2">Reason Code</th>
                            <th className="p-2">Raw Row</th>
                          </tr>
                        </thead>
                        <tbody>
                          {selectedDataset.quarantine_rows.map((q) => (
                            <tr key={q.row_index} className="border-t border-agri-border/50">
                              <td className="p-2 font-mono">{q.row_index}</td>
                              <td className="p-2 font-semibold text-red-700 dark:text-red-300">{q.reason}</td>
                              <td className="p-2 font-mono text-[11px] text-agri-muted">{JSON.stringify(q.raw)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ) : (
                  <p className="text-sm text-agri-emerald">All rows passed validation with zero quarantined records.</p>
                )}
              </div>
            )}
          </div>

          {/* Dataset Provenance List */}
          <div className="agri-card p-5">
            <h3 className="font-display text-lg font-bold">Imported Dataset Registry</h3>
            {datasets.length === 0 ? (
              <p className="mt-3 text-sm text-agri-muted">No datasets imported yet. Use the wizard above to import a CSV or sample.</p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-agri-border text-xs uppercase text-agri-muted">
                      <th className="py-2 pr-3">Name</th>
                      <th className="py-2 pr-3">Source</th>
                      <th className="py-2 pr-3">Licence</th>
                      <th className="py-2 pr-3">Rows (Valid/Total)</th>
                      <th className="py-2 pr-3">Quality</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {datasets.map((d) => (
                      <tr key={d.id} className="border-b border-agri-border/50">
                        <td className="py-2.5 pr-3 font-semibold">{d.name}</td>
                        <td className="py-2.5 pr-3 text-xs">{d.source_type}</td>
                        <td className="py-2.5 pr-3 text-xs text-agri-muted">{d.licence}</td>
                        <td className="py-2.5 pr-3 text-xs">
                          {d.rows_valid} / {d.rows_total}
                        </td>
                        <td className="py-2.5 pr-3 font-bold">{d.quality_score}%</td>
                        <td className="py-2.5 pr-3">
                          <span className="rounded-full bg-agri-gold/20 px-2.5 py-0.5 text-xs font-bold">{d.status}</span>
                        </td>
                        <td className="py-2.5 flex flex-wrap gap-1.5">
                          <button
                            onClick={() => inspectDataset(d.id, 4)}
                            className="rounded-full border border-agri-border px-2.5 py-1 text-xs font-semibold"
                          >
                            Inspect
                          </button>
                          {d.status !== 'approved' && d.rows_valid > 0 && (
                            <button
                              onClick={() => handleApprove(d.id)}
                              className="rounded-full bg-agri-forest px-2.5 py-1 text-xs font-semibold text-white"
                            >
                              Approve
                            </button>
                          )}
                          {d.status === 'approved' && (
                            <button
                              onClick={() => handleRollback(d.id)}
                              className="rounded-full border border-red-400 px-2.5 py-1 text-xs font-semibold text-red-700 dark:text-red-300"
                            >
                              Rollback
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ==================== TAB 2: MODELS ==================== */}
      {activeTab === 'models' && (
        <div className="space-y-6">
          <div className="agri-card p-5">
            <h2 className="font-display text-xl font-bold">Price Forecast Model Retraining</h2>
            <p className="mt-1 text-sm text-agri-muted">
              Evaluates Ridge Regression against persistence baseline on a chronological 80/20 split. Promotes only when MAE &amp; RMSE improve.
            </p>
            <div className="mt-4 flex flex-wrap items-end gap-3">
              <div>
                <label className="block text-xs font-semibold uppercase text-agri-muted">Target Scope</label>
                <select
                  value={retrainCropFilter}
                  onChange={(e) => setRetrainCropFilter(e.target.value)}
                  className="mt-1 rounded-xl border border-agri-border bg-agri-card px-3 py-2 text-sm"
                >
                  <option>All Crops / Markets</option>
                  <option>Tomato — Shivamogga</option>
                  <option>Onion — Davanagere</option>
                  <option>Arecanut — Shivamogga</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold uppercase text-agri-muted">Min Rows Threshold</label>
                <input
                  type="number"
                  value={retrainMinRows}
                  onChange={(e) => setRetrainMinRows(Number(e.target.value) || 1)}
                  className="mt-1 w-28 rounded-xl border border-agri-border bg-transparent px-3 py-2 text-sm"
                />
              </div>
              <button
                onClick={handleRetrain}
                disabled={loading}
                className="agri-pill-btn bg-agri-forest px-5 py-2.5 text-sm font-semibold text-white"
              >
                <Cpu className="h-4 w-4" /> {loading ? 'Training...' : 'Retrain & Evaluate'}
              </button>
            </div>

            {retrainResult && (
              <div
                className={`mt-4 rounded-2xl border p-4 text-sm ${
                  retrainResult.status === 'insufficient_data'
                    ? 'border-amber-400/60 bg-amber-50 text-amber-900 dark:bg-amber-950/30 dark:text-amber-200'
                    : 'border-agri-emerald/50 bg-agri-emerald/10'
                }`}
              >
                <p className="font-bold">
                  {retrainResult.status === 'insufficient_data'
                    ? 'Not enough data for a reliable forecast'
                    : `Evaluation Result: ${retrainResult.status.toUpperCase()}`}
                </p>
                <p className="mt-1">{retrainResult.message}</p>
                {retrainResult.model && retrainResult.baseline && (
                  <p className="mt-2 font-mono text-xs">
                    Baseline MAE: {retrainResult.baseline.mae} | Ridge MAE: {retrainResult.model.mae} | RMSE:{' '}
                    {retrainResult.model.rmse} | MAPE: {retrainResult.model.mape}%
                  </p>
                )}
              </div>
            )}
          </div>

          <div className="agri-card p-5">
            <h3 className="font-display text-lg font-bold">Model Registry</h3>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-agri-border text-xs uppercase text-agri-muted">
                    <th className="py-2 pr-3">Version</th>
                    <th className="py-2 pr-3">Model</th>
                    <th className="py-2 pr-3">Baseline MAE</th>
                    <th className="py-2 pr-3">Model MAE / RMSE / MAPE</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2">Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {models.map((m) => (
                    <tr key={m.id} className="border-b border-agri-border/50">
                      <td className="py-2.5 pr-3 font-mono font-bold">{m.version}</td>
                      <td className="py-2.5 pr-3">{m.model_name}</td>
                      <td className="py-2.5 pr-3">{m.baseline_mae}</td>
                      <td className="py-2.5 pr-3 font-mono text-xs">
                        {m.model_mae} / {m.model_rmse} / {m.model_mape}%
                      </td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${
                            m.is_promoted ? 'bg-agri-emerald text-white' : 'bg-agri-gold/20'
                          }`}
                        >
                          {m.is_promoted ? 'Active (Promoted)' : m.status}
                        </span>
                      </td>
                      <td className="py-2.5 text-xs text-agri-muted">{m.notes}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ==================== TAB 3: TEST LAB ==================== */}
      {activeTab === 'testlab' && (
        <div className="space-y-6">
          <div className="agri-card flex flex-wrap items-center justify-between gap-3 p-5">
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={() => handleRunTests('all')}
                disabled={loading}
                className="agri-pill-btn bg-agri-forest text-sm font-semibold text-white"
              >
                <Play className="h-4 w-4" /> Run All YAML Cases
              </button>
              <select
                value={testCategory}
                onChange={(e) => setTestCategory(e.target.value)}
                className="rounded-xl border border-agri-border bg-agri-card px-3 py-2 text-sm"
              >
                <option value="all">all</option>
                <option value="data_quality">data_quality</option>
                <option value="model">model</option>
                <option value="ai_grounding">ai_grounding</option>
                <option value="voice">voice</option>
                <option value="regression">regression</option>
              </select>
              <button
                onClick={() => handleRunTests(testCategory)}
                disabled={loading}
                className="agri-pill-btn border border-agri-border text-sm font-semibold"
              >
                Run Category
              </button>
            </div>
            <button
              onClick={handleExportTestCsv}
              className="agri-pill-btn border border-agri-border text-xs font-semibold"
            >
              <Download className="h-3.5 w-3.5" /> Export Results CSV
            </button>
          </div>

          {latestRun && (
            <div className="agri-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h3 className="font-display text-lg font-bold">
                  Latest Run #{latestRun.run_id} ({latestRun.category})
                </h3>
                <div className="flex gap-2 text-xs font-bold">
                  <span className="rounded-full bg-agri-emerald/20 px-3 py-1 text-agri-emerald">
                    Passed: {latestRun.passed_cases}
                  </span>
                  <span className="rounded-full bg-red-500/20 px-3 py-1 text-red-700 dark:text-red-300">
                    Failed: {latestRun.failed_cases}
                  </span>
                </div>
              </div>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-agri-border uppercase text-agri-muted">
                      <th className="py-2 pr-3">Case ID</th>
                      <th className="py-2 pr-3">Category</th>
                      <th className="py-2 pr-3">Description</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2 pr-3">Duration</th>
                      <th className="py-2">Log / Output</th>
                    </tr>
                  </thead>
                  <tbody>
                    {latestRun.results.map((r) => (
                      <tr key={r.case_id} className="border-b border-agri-border/50">
                        <td className="py-2 pr-3 font-mono font-semibold">{r.case_id}</td>
                        <td className="py-2 pr-3">{r.category}</td>
                        <td className="py-2 pr-3">{r.name}</td>
                        <td className="py-2 pr-3">
                          <span
                            className={`rounded-full px-2 py-0.5 font-bold ${
                              r.status === 'passed' ? 'bg-agri-emerald text-white' : 'bg-red-600 text-white'
                            }`}
                          >
                            {r.status}
                          </span>
                        </td>
                        <td className="py-2 pr-3 font-mono">{r.duration_ms} ms</td>
                        <td className="py-2 font-mono text-agri-muted">{r.detail}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div className="agri-card p-5">
            <h3 className="font-display text-lg font-bold">Run History</h3>
            {runHistory.length === 0 ? (
              <p className="mt-2 text-sm text-agri-muted">No Test Lab runs recorded yet.</p>
            ) : (
              <div className="mt-3 space-y-2 text-sm">
                {runHistory.map((h) => (
                  <div
                    key={h.run_id}
                    onClick={() => setLatestRun(h)}
                    className="flex cursor-pointer items-center justify-between rounded-xl border border-agri-border p-3 hover:bg-agri-ivory/50 dark:hover:bg-black/20"
                  >
                    <div>
                      <span className="font-bold">Run #{h.run_id}</span> • category <code>{h.category}</code>
                    </div>
                    <div className="text-xs">
                      <strong>
                        {h.passed_cases}/{h.total_cases}
                      </strong>{' '}
                      passed • {h.created_at ? new Date(h.created_at).toLocaleString() : ''}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
