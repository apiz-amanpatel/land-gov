"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { AlertTriangle, BarChart3, Download, Save, Upload } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import AuthGuard from "@/components/AuthGuard";
import { useLanguage } from "@/components/LanguageProvider";
import { API_BASE_URL, ApiError, apiFetch } from "@/lib/api";
import { getToken } from "@/lib/auth";
import type { UserProfile, WorkspaceSummary } from "@/lib/types";

const ParcelMap = dynamic(() => import("@/components/ParcelMap"), { ssr: false });

interface ColumnProfile {
  name: string;
  type: "numeric" | "categorical";
  missing: number;
  missing_pct: number;
  unique: number;
  min?: number | null;
  max?: number | null;
  mean?: number | null;
  median?: number | null;
  std?: number | null;
}

interface ProfileResponse {
  filename: string;
  file_format: "CSV" | "GEOJSON";
  profile: {
    row_count: number;
    column_count: number;
    numeric_columns: string[];
    categorical_columns: string[];
    columns: ColumnProfile[];
    bbox?: number[];
  };
  sample_rows: Record<string, unknown>[];
  geojson: GeoJSON.FeatureCollection | null;
  causation_warning: string;
}

interface CorrelateResponse {
  x_col: string;
  y_col: string;
  sample_size_n: number;
  pearson_r: number | null;
  spearman_rho: number | null;
  warning: string;
}

interface GroupResponse {
  groups: { group: string; value: number | null; n: number }[];
  total_rows_after_filter: number;
}

interface SavedAnalysisItem {
  analysis_id: string;
  name: string;
  source_filename: string;
  file_format: string;
  created_at: string;
}

function AnalyzeContent({ user: _user }: { user: UserProfile }) {
  const { t } = useLanguage();
  const [data, setData] = useState<ProfileResponse | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [savedList, setSavedList] = useState<SavedAnalysisItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [groupCol, setGroupCol] = useState("");
  const [metricCol, setMetricCol] = useState("");
  const [agg, setAgg] = useState<"count" | "sum" | "mean" | "median">("mean");
  const [filterCol, setFilterCol] = useState("");
  const [filterVal, setFilterVal] = useState("");
  const [chartType, setChartType] = useState<"bar" | "line">("bar");
  const [grouped, setGrouped] = useState<GroupResponse | null>(null);

  const [xCol, setXCol] = useState("");
  const [yCol, setYCol] = useState("");
  const [corr, setCorr] = useState<CorrelateResponse | null>(null);

  const [saveName, setSaveName] = useState("");
  const [saveWsId, setSaveWsId] = useState("");

  const loadMeta = async () => {
    const [ws, sv] = await Promise.all([
      apiFetch<WorkspaceSummary[]>("/api/v1/workspaces").catch(() => []),
      apiFetch<{ analyses: SavedAnalysisItem[] }>("/api/v1/analysis-tools/saved").catch(() => ({ analyses: [] })),
    ]);
    setWorkspaces(ws || []);
    setSavedList(sv.analyses || []);
  };

  useEffect(() => {
    loadMeta();
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError(null);
    setNotice(null);
    setGrouped(null);
    setCorr(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const token = getToken();
      const res = await fetch(`${API_BASE_URL}/api/v1/analysis-tools/profile`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.detail || "Upload failed");
      const parsed = body as ProfileResponse;
      setData(parsed);
      setSaveName(parsed.filename.replace(/\.(csv|geojson|json)$/i, ""));
      const firstCat = parsed.profile.categorical_columns[0] || "";
      const firstNum = parsed.profile.numeric_columns[0] || "";
      const secondNum = parsed.profile.numeric_columns[1] || firstNum;
      setGroupCol(firstCat || firstNum);
      setMetricCol(firstNum);
      setXCol(firstNum);
      setYCol(secondNum);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to profile file");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const runGroup = async () => {
    if (!data || !groupCol) return;
    setError(null);
    try {
      const res = await apiFetch<GroupResponse>("/api/v1/analysis-tools/group", {
        method: "POST",
        body: JSON.stringify({
          rows: data.sample_rows,
          group_by: groupCol,
          metric_col: metricCol || undefined,
          agg,
          filter_col: filterCol || undefined,
          filter_val: filterVal || undefined,
        }),
      });
      setGrouped(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Grouping failed");
    }
  };

  const runCorrelate = async () => {
    if (!data || !xCol || !yCol) return;
    setError(null);
    try {
      const res = await apiFetch<CorrelateResponse>("/api/v1/analysis-tools/correlate", {
        method: "POST",
        body: JSON.stringify({ rows: data.sample_rows, x_col: xCol, y_col: yCol }),
      });
      setCorr(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Correlation failed");
    }
  };

  const exportJson = () => {
    if (!data) return;
    const blob = new Blob([JSON.stringify({ profile: data.profile, grouped, correlation: corr }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${saveName || "analysis"}_results.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleSave = async () => {
    if (!data || !saveName.trim()) return;
    setError(null);
    setNotice(null);
    try {
      await apiFetch("/api/v1/analysis-tools/save", {
        method: "POST",
        body: JSON.stringify({
          name: saveName.trim(),
          workspace_id: saveWsId || undefined,
          source_filename: data.filename,
          file_format: data.file_format,
          profile: data.profile,
          config: { groupCol, metricCol, agg, xCol, yCol },
          summary_result: { grouped, correlation: corr },
        }),
      });
      setNotice("Analysis saved successfully.");
      await loadMeta();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Save failed");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
            <BarChart3 className="h-6 w-6 text-neutral-800 dark:text-neutral-200" />
            {t("Self-Service Analysis Tools", "स्व-सेवा डेटा विश्लेषण उपकरण")}
          </h1>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            {t(
              "Upload CSV or GeoJSON to auto-profile, filter, group, compare villages, correlate variables, map features, export, and save to a workspace.",
              "CSV या GeoJSON अपलोड कर प्रोफ़ाइल, फ़िल्टर, समूहन, ग्राम तुलना, सहसंबंध, मानचित्र, निर्यात एवं कार्यसमूह में सहेजें।"
            )}
          </p>
        </div>
        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-neutral-900 px-4 py-2 text-xs font-semibold text-white hover:bg-neutral-800 dark:bg-neutral-100 dark:text-neutral-950">
          <Upload className="h-4 w-4" />
          {uploading ? t("Profiling...", "प्रोफ़ाइलिंग...") : t("Upload CSV / GeoJSON", "CSV / GeoJSON अपलोड करें")}
          <input type="file" accept=".csv,.geojson,.json" onChange={handleUpload} className="hidden" />
        </label>
      </div>

      {error && <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">{error}</div>}
      {notice && <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2 text-xs text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-200">{notice}</div>}

      {!data ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-xs text-slate-500 dark:border-slate-700 dark:bg-slate-900">
          Upload any <code>.csv</code> or <code>.geojson</code> file (up to 10 MB) to start profiling, charting, and correlating.
        </div>
      ) : (
        <div className="space-y-5">
          {/* Auto-profile summary */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-[11px] text-slate-500">Rows (n)</div>
              <div className="text-2xl font-bold">{data.profile.row_count}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-[11px] text-slate-500">Columns</div>
              <div className="text-2xl font-bold">{data.profile.column_count}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-[11px] text-slate-500">Numeric</div>
              <div className="text-2xl font-bold">{data.profile.numeric_columns.length}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-[11px] text-slate-500">Format</div>
              <div className="text-xl font-bold">{data.file_format}</div>
            </div>
          </div>

          <section className="rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-2 text-sm font-bold">Auto-Profile: {data.filename}</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                    <th className="py-1.5 pr-3">Column</th>
                    <th className="py-1.5 pr-3">Type</th>
                    <th className="py-1.5 pr-3">Missing %</th>
                    <th className="py-1.5 pr-3">Unique</th>
                    <th className="py-1.5">Min / Mean / Max</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.profile.columns.map((c) => (
                    <tr key={c.name}>
                      <td className="py-1.5 pr-3 font-mono font-semibold">{c.name}</td>
                      <td className="py-1.5 pr-3">{c.type}</td>
                      <td className="py-1.5 pr-3">{c.missing_pct}%</td>
                      <td className="py-1.5 pr-3">{c.unique}</td>
                      <td className="py-1.5">{c.type === "numeric" ? `${c.min} / ${c.mean} / ${c.max}` : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Filter, Group & Chart Builder */}
          <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-sm font-bold">Filter, Group, Compare Villages &amp; Trends</h2>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-6">
              <select value={groupCol} onChange={(e) => setGroupCol(e.target.value)} className="rounded border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800">
                <option value="">Group By...</option>
                {data.profile.columns.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
              </select>
              <select value={metricCol} onChange={(e) => setMetricCol(e.target.value)} className="rounded border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800">
                <option value="">Count rows</option>
                {data.profile.numeric_columns.map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
              <select value={agg} onChange={(e) => setAgg(e.target.value as "count" | "sum" | "mean" | "median")} className="rounded border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800">
                <option value="mean">mean</option>
                <option value="sum">sum</option>
                <option value="median">median</option>
                <option value="count">count</option>
              </select>
              <select value={filterCol} onChange={(e) => setFilterCol(e.target.value)} className="rounded border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800">
                <option value="">No filter</option>
                {data.profile.columns.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
              </select>
              <input value={filterVal} onChange={(e) => setFilterVal(e.target.value)} placeholder="Filter text..." className="rounded border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
              <div className="flex gap-1">
                <button type="button" onClick={runGroup} className="flex-1 rounded bg-blue-600 px-3 py-1.5 font-semibold text-white hover:bg-blue-700">Run</button>
                <button type="button" onClick={() => setChartType(chartType === "bar" ? "line" : "bar")} className="rounded border border-slate-300 px-2 py-1.5 dark:border-slate-700">{chartType === "bar" ? "Line" : "Bar"}</button>
              </div>
            </div>
            {grouped && grouped.groups.length > 0 && (
              <div className="h-60 pt-2">
                <ResponsiveContainer width="100%" height="100%">
                  {chartType === "bar" ? (
                    <BarChart data={grouped.groups}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                      <XAxis dataKey="group" fontSize={10} />
                      <YAxis fontSize={10} />
                      <Tooltip />
                      <Bar dataKey="value" fill="#2563eb" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  ) : (
                    <LineChart data={grouped.groups}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                      <XAxis dataKey="group" fontSize={10} />
                      <YAxis fontSize={10} />
                      <Tooltip />
                      <Line type="monotone" dataKey="value" stroke="#0f766e" strokeWidth={2} />
                    </LineChart>
                  )}
                </ResponsiveContainer>
              </div>
            )}
          </section>

          {/* Correlation */}
          <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-sm font-bold">Correlation Analysis (Pearson &amp; Spearman)</h2>
            <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-[11px] text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{data.causation_warning}</span>
            </div>
            <div className="flex flex-wrap gap-2">
              <select value={xCol} onChange={(e) => setXCol(e.target.value)} className="rounded border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800">
                {data.profile.numeric_columns.map((n) => <option key={n} value={n}>X: {n}</option>)}
              </select>
              <select value={yCol} onChange={(e) => setYCol(e.target.value)} className="rounded border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800">
                {data.profile.numeric_columns.map((n) => <option key={n} value={n}>Y: {n}</option>)}
              </select>
              <button type="button" onClick={runCorrelate} className="rounded bg-blue-600 px-4 py-1.5 font-semibold text-white hover:bg-blue-700">Compute</button>
            </div>
            {corr && (
              <div className="grid grid-cols-3 gap-3 rounded-lg bg-slate-50 p-3 dark:bg-slate-800">
                <div><div className="text-slate-500">Sample Size (n)</div><div className="text-lg font-bold">{corr.sample_size_n}</div></div>
                <div><div className="text-slate-500">Pearson r</div><div className="text-lg font-bold">{corr.pearson_r ?? "—"}</div></div>
                <div><div className="text-slate-500">Spearman ρ</div><div className="text-lg font-bold">{corr.spearman_rho ?? "—"}</div></div>
              </div>
            )}
          </section>

          {/* GeoJSON Map Preview */}
          {data.geojson && (
            <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="mb-2 text-sm font-bold">GeoJSON Map Preview</h2>
              <div className="h-72 overflow-hidden rounded-lg">
                <ParcelMap data={null} layersData={{ PUBLIC_FACILITY: data.geojson }} visibleLayers={{ PUBLIC_FACILITY: true }} selectedUlpins={[]} onToggleSelect={() => {}} />
              </div>
            </section>
          )}

          {/* Export & Save to Workspace */}
          <section className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
            <input value={saveName} onChange={(e) => setSaveName(e.target.value)} placeholder="Analysis name" className="flex-1 rounded border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
            <select value={saveWsId} onChange={(e) => setSaveWsId(e.target.value)} className="rounded border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800">
              <option value="">Personal (no workspace)</option>
              {workspaces.map((w) => <option key={w.workspace_id} value={w.workspace_id}>{w.name}</option>)}
            </select>
            <button type="button" onClick={handleSave} className="inline-flex items-center gap-1 rounded bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-700"><Save className="h-3.5 w-3.5" /> Save</button>
            <button type="button" onClick={exportJson} className="inline-flex items-center gap-1 rounded border border-slate-300 px-3 py-1.5 font-medium dark:border-slate-700"><Download className="h-3.5 w-3.5" /> Export JSON</button>
          </section>
        </div>
      )}

      {savedList.length > 0 && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-2 text-sm font-bold">Saved Analyses ({savedList.length})</h2>
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {savedList.map((s) => (
              <li key={s.analysis_id} className="flex justify-between py-2">
                <span><b>{s.name}</b> • {s.source_filename} ({s.file_format})</span>
                <span className="text-slate-500">{new Date(s.created_at).toLocaleString()}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

export default function AnalyzePage() {
  return <AuthGuard>{(user) => <AnalyzeContent user={user} />}</AuthGuard>;
}
