"use client";

import { useEffect, useState } from "react";
import { X, Scale, CheckSquare, AlertTriangle, TrendingDown } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch } from "@/lib/api";
import type { NDVIHistoryPoint, ParcelFeature } from "@/lib/types";

interface ParcelSidePanelProps {
  feature: ParcelFeature | null;
  selected: boolean;
  onToggleSelect: (ulpin: string) => void;
  onClose: () => void;
}

export default function ParcelSidePanel({
  feature,
  selected,
  onToggleSelect,
  onClose,
}: ParcelSidePanelProps) {
  const [history, setHistory] = useState<NDVIHistoryPoint[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  useEffect(() => {
    if (!feature) return;
    let active = true;
    setLoadingHistory(true);
    apiFetch<NDVIHistoryPoint[]>(
      `/api/v1/parcels/${encodeURIComponent(feature.properties.ulpin)}/history`
    )
      .then((rows) => {
        if (active) {
          setHistory(rows);
          setLoadingHistory(false);
        }
      })
      .catch(() => {
        if (active) {
          setHistory([]);
          setLoadingHistory(false);
        }
      });
    return () => {
      active = false;
    };
  }, [feature]);

  if (!feature) return null;
  const p = feature.properties;

  const pending = p.pending_cases ?? 0;
  const area = Math.max(Number(p.area_hectares) || 0.1, 0.01);
  const litTerm = 0.5 * (pending / area);
  const verTerm = 0.3 * (p.cadastral_verified ? 0 : 1);
  const fragTerm = 0.2 * Math.log(1 + (p.owner_count || 1));
  const estDhi = p.dhi_score ?? Number((litTerm + verTerm + fragTerm).toFixed(3));

  return (
    <aside className="flex h-full w-full flex-col overflow-y-auto border-l border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-start justify-between gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
        <div>
          <span className="text-[11px] font-semibold uppercase tracking-wide text-blue-600 dark:text-blue-400">
            Parcel Inspector
          </span>
          <h2 className="text-sm font-bold text-slate-900 dark:text-white">
            {p.label ? `Parcel ${p.label} • ` : ""}
            {p.ulpin}
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {p.village}, {p.district} • Survey {p.survey_number}
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close inspector"
          className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="mt-3 flex items-center gap-2">
        <button
          type="button"
          onClick={() => onToggleSelect(p.ulpin)}
          className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-medium ${
            selected
              ? "bg-blue-600 text-white"
              : "border border-slate-300 text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
          }`}
        >
          <CheckSquare className="h-3.5 w-3.5" />
          {selected ? "Selected for Simulation" : "Select Parcel"}
        </button>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-2.5 text-xs">
        <div className="rounded-lg border border-slate-200 p-2.5 dark:border-slate-800">
          <div className="text-slate-500 dark:text-slate-400">Land Use</div>
          <div className="mt-0.5 font-semibold">{p.land_use}</div>
        </div>
        <div className="rounded-lg border border-slate-200 p-2.5 dark:border-slate-800">
          <div className="text-slate-500 dark:text-slate-400">Area / Owners</div>
          <div className="mt-0.5 font-semibold">
            {p.area_hectares} ha • {p.owner_count}
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 p-2.5 dark:border-slate-800">
          <div className="text-slate-500 dark:text-slate-400">Verification</div>
          <div className="mt-0.5 font-semibold">
            {p.cadastral_verified ? "Verified" : "Unverified"}
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 p-2.5 dark:border-slate-800">
          <div className="text-slate-500 dark:text-slate-400">Litigation</div>
          <div className="mt-0.5 font-semibold">
            {p.dispute_flag === undefined
              ? "Hidden (role)"
              : p.dispute_flag
              ? `Disputed (${pending})`
              : "Clear"}
          </div>
        </div>
      </div>

      {/* Risk Factor Breakdown */}
      <div className="mt-4 rounded-xl border border-slate-200 p-3 dark:border-slate-800">
        <div className="flex items-center justify-between text-xs font-semibold">
          <span className="flex items-center gap-1.5">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
            DHI Factor Breakdown (Advisory)
          </span>
          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono dark:bg-slate-800">
            {p.dispute_flag === undefined ? "Masked" : estDhi.toFixed(3)}
          </span>
        </div>
        {p.dispute_flag === undefined ? (
          <p className="mt-2 text-xs text-slate-500">
            Litigation &amp; DHI breakdown hidden for your role.
          </p>
        ) : (
          <div className="mt-2.5 space-y-1.5 text-xs">
            <div className="flex justify-between">
              <span className="text-slate-500">Litigation density (w1=0.5)</span>
              <span className="font-mono">{litTerm.toFixed(3)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Unverified boundary (w2=0.3)</span>
              <span className="font-mono">{verTerm.toFixed(3)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Fragmentation ln(1+n) (w3=0.2)</span>
              <span className="font-mono">{fragTerm.toFixed(3)}</span>
            </div>
          </div>
        )}
      </div>

      {/* Multi-Year NDVI Chart */}
      <div className="mt-4 rounded-xl border border-slate-200 p-3 dark:border-slate-800">
        <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold">
          <TrendingDown className="h-3.5 w-3.5 text-emerald-600" />
          NDVI History (2020–2026, Mock)
        </div>
        {loadingHistory ? (
          <div className="h-36 animate-pulse rounded bg-slate-100 dark:bg-slate-800" />
        ) : history.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-500">
            No historical NDVI rows for this parcel.
          </p>
        ) : (
          <div className="h-40 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={history}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.2} />
                <XAxis dataKey="year" tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 1]} tick={{ fontSize: 10 }} width={28} />
                <Tooltip />
                <Line
                  type="monotone"
                  dataKey="ndvi_mean"
                  name="NDVI"
                  stroke="#059669"
                  strokeWidth={2}
                  dot={{ r: 2 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Court Case Timeline */}
      <div className="mt-4 rounded-xl border border-slate-200 p-3 dark:border-slate-800">
        <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold">
          <Scale className="h-3.5 w-3.5 text-blue-600" />
          Court Case Timeline
        </div>
        {p.dispute_flag === undefined ? (
          <p className="text-xs text-slate-500">
            Court cases are masked for your current role.
          </p>
        ) : !p.cases || p.cases.length === 0 ? (
          <p className="text-xs text-slate-500">No court cases recorded.</p>
        ) : (
          <ul className="space-y-2 text-xs">
            {p.cases.map((c) => (
              <li
                key={c.case_number}
                className="rounded-lg border border-slate-100 bg-slate-50 p-2 dark:border-slate-800 dark:bg-slate-800/50"
              >
                <div className="flex items-center justify-between font-medium">
                  <span>{c.case_number}</span>
                  <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-800 dark:bg-amber-900/50 dark:text-amber-200">
                    {c.status}
                  </span>
                </div>
                {c.court_name && (
                  <div className="mt-0.5 text-[11px] text-slate-500">{c.court_name}</div>
                )}
                {c.filing_date && (
                  <div className="mt-0.5 text-[10px] text-slate-400">
                    Filed: {c.filing_date}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  );
}
