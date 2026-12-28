"use client";

import { useEffect, useState } from "react";
import { Database, Download, RefreshCw, ExternalLink, ShieldCheck, AlertCircle, Satellite, Upload } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { useLanguage } from "@/components/LanguageProvider";
import { API_BASE_URL, apiFetch, ApiError } from "@/lib/api";
import { getToken } from "@/lib/auth";
import type { UserProfile } from "@/lib/types";

interface DataSourceItem {
  source_key: string;
  name: string;
  category: string;
  adapter_type: string;
  endpoint: string;
  licence: string;
  status: string;
  record_count: number;
  badge: "REAL" | "DEMO";
  last_sync_at: string | null;
  notes: string | null;
  error_reason?: string | null;
}

interface VillageQuality {
  village: string;
  total_parcels: number;
  quality_score: number;
  verified_pct: number;
  real_boundary_pct: number;
  ulpin_pct: number;
  badge: "REAL" | "DEMO";
  missing_or_unverified: string[];
}

interface NdviObservation {
  obs_id: string;
  village: string;
  scene_id: string;
  image_date: string;
  cloud_cover_pct: number | null;
  ndvi_mean: number;
  ndvi_min: number | null;
  ndvi_max: number | null;
  pixel_count: number;
  badge: "REAL" | "DEMO";
}

function statusPillClass(status: string): string {
  switch (status) {
    case "SYNCED":
      return "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300";
    case "FAILED":
      return "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300";
    case "NOT_IMPLEMENTED":
    case "API_KEY_REQUIRED":
      return "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300";
    default:
      return "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300";
  }
}

function DataHubContent({ user }: { user: UserProfile }) {
  const { t } = useLanguage();
  const [sources, setSources] = useState<DataSourceItem[]>([]);
  const [villages, setVillages] = useState<VillageQuality[]>([]);
  const [ndviObs, setNdviObs] = useState<NdviObservation[]>([]);
  const [syncingKey, setSyncingKey] = useState<string | null>(null);
  const [uploadingKey, setUploadingKey] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const UPLOADABLE_KEYS = new Set(["ecourts", "mp_rccms", "njdg_ecourts", "census_2011", "india_wris_cgwb", "survey_of_india"]);
  const CSV_TEMPLATE_KEYS = new Set(["ecourts", "mp_rccms", "njdg_ecourts", "census_2011", "india_wris_cgwb"]);
  const canUpload = Boolean(user.is_admin || ["GOVT_OFFICIAL", "RESEARCHER", "POLICYMAKER"].includes(user.role));

  const handleUpload = async (key: string, file: File) => {
    setUploadingKey(key);
    setBanner(null);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const token = getToken() || "";
      const resp = await fetch(`${API_BASE_URL}/api/v1/data-hub/sources/${key}/upload`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(body.detail || `Upload failed (${resp.status})`);
      setBanner(`${key}: SYNCED (${body.record_count} records) — ${body.message}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Upload failed for ${key}`);
    } finally {
      setUploadingKey(null);
    }
  };
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [srcRes, qualRes, ndviRes] = await Promise.all([
        apiFetch<{ sources: DataSourceItem[] }>("/api/v1/data-hub/sources"),
        apiFetch<{ villages: VillageQuality[] }>("/api/v1/villages/data-quality"),
        apiFetch<{ observations: NdviObservation[] }>("/api/v1/data-hub/ndvi-observations").catch(() => ({ observations: [] })),
      ]);
      setSources(srcRes.sources || []);
      setVillages(qualRes.villages || []);
      setNdviObs(ndviRes.observations || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load Data Hub");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleSync = async (key: string) => {
    setSyncingKey(key);
    setBanner(null);
    setError(null);
    try {
      const res = await apiFetch<{ status: string; message?: string; error_reason?: string; record_count?: number }>(
        `/api/v1/data-hub/sources/${key}/sync`,
        { method: "POST" }
      );
      const detail = res.error_reason || res.message || "";
      setBanner(
        `${key}: ${res.status}${res.record_count !== undefined ? ` (${res.record_count} records)` : ""}${detail ? ` — ${detail}` : ""}`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : `Sync failed for ${key}`);
    } finally {
      setSyncingKey(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
          <Database className="h-6 w-6 text-neutral-800 dark:text-neutral-200" />
          {t("Indore District Data Hub & Connectors", "इंदौर जिला डेटा हब एवं कनेक्टर्स")}
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          {t(
            "Sources report SYNCED only after real data is fetched and persisted in PostgreSQL. Otherwise they explicitly display FAILED, NOT_IMPLEMENTED, or API_KEY_REQUIRED with the reason.",
            "स्रोत तभी SYNCED दिखाते हैं जब वास्तविक डेटा लाकर PostgreSQL में सहेजा जाए। अन्यथा कारण सहित FAILED, NOT_IMPLEMENTED, या API_KEY_REQUIRED दिखता है।"
          )}
        </p>
      </div>

      {banner && (
        <div className="rounded-xl border border-blue-300 bg-blue-50 px-4 py-2.5 text-sm text-blue-900 dark:border-blue-800 dark:bg-blue-950/50 dark:text-blue-200">
          {banner}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      {/* Adapter Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {loading
          ? [1, 2, 3, 4, 5, 6].map((i) => (
              <div
                key={i}
                className="h-44 animate-pulse rounded-xl border border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-900"
              />
            ))
          : sources.map((s) => (
              <div
                key={s.source_key}
                className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h2 className="font-semibold text-slate-900 dark:text-slate-100">
                        {s.name}
                      </h2>
                      <p className="text-xs text-slate-500 dark:text-slate-400">{s.category}</p>
                    </div>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        s.badge === "REAL"
                          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                          : s.adapter_type === "LINK_OUT_IMPORT"
                          ? "bg-blue-100 text-blue-800 dark:bg-blue-950 dark:text-blue-300"
                          : s.adapter_type === "MANUAL_UPLOAD" && s.record_count === 0
                          ? "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                          : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                      }`}
                    >
                      {s.badge === "REAL"
                        ? "REAL"
                        : s.adapter_type === "LINK_OUT_IMPORT"
                        ? "LINK-OUT"
                        : s.adapter_type === "MANUAL_UPLOAD" && s.record_count === 0
                        ? "UPLOAD"
                        : s.badge}
                    </span>
                  </div>

                  <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">{s.notes}</p>
                  {s.error_reason && (
                    <div className="mt-2 flex items-start gap-1.5 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] text-red-700 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-300">
                      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      <span>{s.error_reason}</span>
                    </div>
                  )}

                  <dl className="mt-3 space-y-1 text-[11px] text-slate-500 dark:text-slate-400">
                    <div className="flex items-center justify-between">
                      <dt>Status:</dt>
                      <dd className={`rounded px-1.5 py-0.5 font-semibold ${statusPillClass(s.status)}`}>
                        {s.status}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Records stored:</dt>
                      <dd className="font-medium text-slate-800 dark:text-slate-200">{s.record_count}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Last sync:</dt>
                      <dd>{s.last_sync_at ? new Date(s.last_sync_at).toLocaleString() : "Never"}</dd>
                    </div>
                    <div className="truncate">
                      <span className="font-medium">Licence:</span> {s.licence}
                    </div>
                  </dl>
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <a
                      href={s.endpoint}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
                    >
                      Portal <ExternalLink className="h-3 w-3" />
                    </a>
                    {CSV_TEMPLATE_KEYS.has(s.source_key) && (
                      <a
                        href={`${API_BASE_URL}/api/v1/data-hub/sources/${s.source_key}/template`}
                        className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:underline dark:text-slate-300"
                      >
                        <Download className="h-3 w-3" /> Template
                      </a>
                    )}
                  </div>
                  <div className="flex items-center gap-1.5">
                    {canUpload && UPLOADABLE_KEYS.has(s.source_key) && (
                      <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                        <Upload className="h-3 w-3" />
                        {uploadingKey === s.source_key ? "Uploading..." : "Upload Official File"}
                        <input
                          type="file"
                          accept={s.source_key === "survey_of_india" ? ".geojson,.json" : ".csv"}
                          className="hidden"
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) void handleUpload(s.source_key, f);
                            e.target.value = "";
                          }}
                        />
                      </label>
                    )}
                    {user.role !== "PUBLIC" && s.adapter_type !== "LINK_OUT_IMPORT" && (
                      <button
                        type="button"
                        disabled={syncingKey === s.source_key}
                        onClick={() => handleSync(s.source_key)}
                        className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                      >
                        <RefreshCw className={`h-3 w-3 ${syncingKey === s.source_key ? "animate-spin" : ""}`} />
                        {syncingKey === s.source_key ? "Syncing..." : "Sync"}
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}
      </div>

      {/* Sentinel-2 Real Pixel NDVI Observations */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
          <Satellite className="h-5 w-5 text-neutral-800 dark:text-neutral-200" />
          {t("Sentinel-2 L2A Pixel NDVI Observations", "Sentinel-2 L2A पिक्सेल NDVI अवलोकन")}
        </h2>
        {ndviObs.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">
            No pixel-computed Sentinel-2 NDVI observations stored yet. Click <strong>Sync</strong> on <em>Copernicus Sentinel-2 (NDVI)</em> above (requires <code>rasterio</code> + <code>numpy</code> in the backend image).
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <th className="py-2 pr-4">Village</th>
                  <th className="py-2 pr-4">Scene ID</th>
                  <th className="py-2 pr-4">Image Date</th>
                  <th className="py-2 pr-4">Cloud %</th>
                  <th className="py-2 pr-4">NDVI Mean (Min–Max)</th>
                  <th className="py-2 pr-4">Pixels</th>
                  <th className="py-2">Badge</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {ndviObs.map((o) => (
                  <tr key={o.obs_id}>
                    <td className="py-2 pr-4 font-semibold">{o.village}</td>
                    <td className="py-2 pr-4 font-mono text-[11px]">{o.scene_id}</td>
                    <td className="py-2 pr-4">{o.image_date}</td>
                    <td className="py-2 pr-4">
                      {o.cloud_cover_pct !== null ? `${o.cloud_cover_pct.toFixed(1)}%` : "—"}
                    </td>
                    <td className="py-2 pr-4 font-medium">
                      {o.ndvi_mean.toFixed(3)}{" "}
                      <span className="text-slate-400">
                        ({o.ndvi_min?.toFixed(2) ?? "—"} to {o.ndvi_max?.toFixed(2) ?? "—"})
                      </span>
                    </td>
                    <td className="py-2 pr-4">{o.pixel_count.toLocaleString()}</td>
                    <td className="py-2">
                      <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                        {o.badge}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Village Data Quality Score Table */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
          <ShieldCheck className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
          Indore Village Data Quality Scores
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <th className="py-2 pr-4">Village</th>
                <th className="py-2 pr-4">Parcels</th>
                <th className="py-2 pr-4">Quality Score</th>
                <th className="py-2 pr-4">Verified</th>
                <th className="py-2 pr-4">Badge</th>
                <th className="py-2">Missing / Unverified</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {villages.map((v) => (
                <tr key={v.village}>
                  <td className="py-2.5 pr-4 font-semibold text-slate-900 dark:text-slate-100">
                    {v.village}
                  </td>
                  <td className="py-2.5 pr-4">{v.total_parcels}</td>
                  <td className="py-2.5 pr-4 font-bold text-blue-600 dark:text-blue-400">
                    {v.quality_score}%
                  </td>
                  <td className="py-2.5 pr-4">{v.verified_pct}%</td>
                  <td className="py-2.5 pr-4">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        v.badge === "REAL"
                          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                          : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                      }`}
                    >
                      {v.badge}
                    </span>
                  </td>
                  <td className="py-2.5 text-slate-600 dark:text-slate-400">
                    {v.missing_or_unverified.length === 0 ? (
                      <span className="text-emerald-600 dark:text-emerald-400">Complete</span>
                    ) : (
                      <span className="inline-flex items-center gap-1">
                        <AlertCircle className="h-3.5 w-3.5 text-amber-500" />
                        {v.missing_or_unverified.join("; ")}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export default function DataHubPage() {
  return <AuthGuard>{(user) => <DataHubContent user={user} />}</AuthGuard>;
}
