"use client";

import { useEffect, useState } from "react";
import { Database, RefreshCw, ExternalLink, ShieldCheck, AlertCircle } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { apiFetch, ApiError } from "@/lib/api";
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

function DataHubContent({ user }: { user: UserProfile }) {
  const [sources, setSources] = useState<DataSourceItem[]>([]);
  const [villages, setVillages] = useState<VillageQuality[]>([]);
  const [syncingKey, setSyncingKey] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [srcRes, qualRes] = await Promise.all([
        apiFetch<{ sources: DataSourceItem[] }>("/api/v1/data-hub/sources"),
        apiFetch<{ villages: VillageQuality[] }>("/api/v1/villages/data-quality"),
      ]);
      setSources(srcRes.sources || []);
      setVillages(qualRes.villages || []);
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
      const res = await apiFetch<{ status: string; message?: string; record_count?: number }>(
        `/api/v1/data-hub/sources/${key}/sync`,
        { method: "POST" }
      );
      setBanner(
        `${key}: ${res.status}${res.record_count !== undefined ? ` (${res.record_count} records)` : ""}${res.message ? ` — ${res.message}` : ""}`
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
          <Database className="h-6 w-6 text-blue-600 dark:text-blue-400" />
          Indore District Data Hub & Connectors
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Verified open data adapters, provenance licences, and village-level data quality tracking. Demo data is always badged DEMO and never presented as official.
        </p>
      </div>

      {banner && (
        <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300">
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
                          : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                      }`}
                    >
                      {s.badge}
                    </span>
                  </div>

                  <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">{s.notes}</p>

                  <dl className="mt-3 space-y-1 text-[11px] text-slate-500 dark:text-slate-400">
                    <div className="flex justify-between">
                      <dt>Status:</dt>
                      <dd className="font-medium text-slate-800 dark:text-slate-200">{s.status}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Records:</dt>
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

                <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 dark:border-slate-800">
                  <a
                    href={s.endpoint}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
                  >
                    Portal / Endpoint <ExternalLink className="h-3 w-3" />
                  </a>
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
            ))}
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
