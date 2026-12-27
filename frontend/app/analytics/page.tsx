"use client";

import { useEffect, useState } from "react";
import { BarChart3, Flame, Scale, Sparkles } from "lucide-react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import AuthGuard from "@/components/AuthGuard";
import { apiFetch, ApiError } from "@/lib/api";

interface TrendPoint {
  year: number;
  mean_ndvi: number;
  observations: number;
}

interface VillageRow {
  village: string;
  total_parcels: number;
  total_area_ha: number;
  agri_pct: number;
  verified_pct: number;
  avg_ndvi_deg: number;
  pending_cases: number | null;
  badge: "REAL" | "DEMO";
}

interface ExplainResponse {
  ulpin: string;
  village: string;
  khasra_number: string;
  badge: "REAL" | "DEMO";
  diversion_explanation: {
    probability: number;
    contributions: { factor: string; value: number }[];
  };
  dhi_explanation: {
    masked: boolean;
    mask_reason?: string;
    score: number | null;
    factors: Record<string, number | string>;
  };
}

function AnalyticsContent() {
  const [trends, setTrends] = useState<TrendPoint[]>([]);
  const [villages, setVillages] = useState<VillageRow[]>([]);
  const [casesMasked, setCasesMasked] = useState(false);
  const [ulpin, setUlpin] = useState("23000000000001");
  const [explain, setExplain] = useState<ExplainResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<{ series: TrendPoint[] }>("/api/v1/analytics/trends"),
      apiFetch<{ villages: VillageRow[]; cases_masked: boolean }>("/api/v1/analytics/villages/compare"),
    ])
      .then(([t, v]) => {
        setTrends(t.series || []);
        setVillages(v.villages || []);
        setCasesMasked(Boolean(v.cases_masked));
      })
      .catch((err) => setError(err instanceof ApiError ? err.detail : "Failed to load analytics"))
      .finally(() => setLoading(false));
  }, []);

  const loadExplain = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiFetch<ExplainResponse>(
        `/api/v1/analytics/explain/${encodeURIComponent(ulpin.trim())}`
      );
      setExplain(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not explain parcel score");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
          <BarChart3 className="h-6 w-6 text-blue-600 dark:text-blue-400" />
          Indore District Land Analytics & Explainability
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Multi-year vegetation trends, village-to-village benchmarks, and explainable factor breakdowns for Diversion Probability (Eq. 3.1) and Dispute Hazard Index (Eq. 3.2).
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      {/* Multi-year NDVI Trend Chart */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
            <Flame className="h-4 w-4 text-emerald-600" /> Mean NDVI Trend (Indore District)
          </h2>
          <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800 dark:bg-amber-950 dark:text-amber-300">
            DEMO
          </span>
        </div>
        {loading ? (
          <div className="h-56 animate-pulse rounded-lg bg-slate-100 dark:bg-slate-800" />
        ) : trends.length === 0 ? (
          <p className="text-sm text-slate-500">No historical NDVI series available yet.</p>
        ) : (
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trends}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                <XAxis dataKey="year" />
                <YAxis domain={[0, 1]} />
                <Tooltip />
                <Line type="monotone" dataKey="mean_ndvi" stroke="#2563eb" strokeWidth={2.5} dot />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      {/* Village Comparison Table */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
          <Scale className="h-4 w-4 text-blue-600" /> Village-to-Village Comparison (Indore)
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <th className="py-2 pr-4">Village</th>
                <th className="py-2 pr-4">Parcels</th>
                <th className="py-2 pr-4">Area (ha)</th>
                <th className="py-2 pr-4">Agricultural %</th>
                <th className="py-2 pr-4">Verified %</th>
                <th className="py-2 pr-4">Avg NDVI Deg.</th>
                <th className="py-2 pr-4">Pending Cases</th>
                <th className="py-2">Badge</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {villages.map((v) => (
                <tr key={v.village}>
                  <td className="py-2.5 pr-4 font-semibold text-slate-900 dark:text-slate-100">
                    {v.village}
                  </td>
                  <td className="py-2.5 pr-4">{v.total_parcels}</td>
                  <td className="py-2.5 pr-4">{v.total_area_ha}</td>
                  <td className="py-2.5 pr-4">{v.agri_pct}%</td>
                  <td className="py-2.5 pr-4">{v.verified_pct}%</td>
                  <td className="py-2.5 pr-4">{v.avg_ndvi_deg}</td>
                  <td className="py-2.5 pr-4">
                    {casesMasked ? "hidden for your role" : v.pending_cases}
                  </td>
                  <td className="py-2.5">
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
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Explainable Score Breakdown */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
          <Sparkles className="h-4 w-4 text-indigo-600" /> Explainable Parcel Score Breakdown
        </h2>
        <form onSubmit={loadExplain} className="flex gap-2">
          <input
            type="text"
            value={ulpin}
            onChange={(e) => setUlpin(e.target.value)}
            placeholder="Enter ULPIN (e.g. 23000000000001)"
            className="w-64 rounded-lg border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
          />
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700"
          >
            Explain Score
          </button>
        </form>

        {explain && (
          <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-800">
              <div className="text-xs font-semibold uppercase text-slate-500">
                Diversion Probability (Eq. 3.1): {(explain.diversion_explanation.probability * 100).toFixed(2)}%
              </div>
              <ul className="mt-2 space-y-1.5 text-xs">
                {explain.diversion_explanation.contributions.map((c) => (
                  <li key={c.factor} className="flex justify-between">
                    <span>{c.factor}</span>
                    <span className="font-mono font-semibold">{c.value}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-800">
              <div className="text-xs font-semibold uppercase text-slate-500">
                Dispute Hazard Index (Eq. 3.2):{" "}
                {explain.dhi_explanation.masked
                  ? "hidden for your role"
                  : explain.dhi_explanation.score}
              </div>
              <ul className="mt-2 space-y-1.5 text-xs">
                {Object.entries(explain.dhi_explanation.factors).map(([k, v]) => (
                  <li key={k} className="flex justify-between">
                    <span className="capitalize">{k}</span>
                    <span className="font-mono font-semibold">{String(v)}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}

export default function AnalyticsPage() {
  return <AuthGuard>{() => <AnalyticsContent />}</AuthGuard>;
}
