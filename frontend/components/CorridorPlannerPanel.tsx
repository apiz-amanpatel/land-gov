"use client";

import { useState } from "react";
import { Route } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface SampleKhasra {
  khasra_no: string;
  village: string;
  area_ha: number;
  pressure: number | null;
}

interface RouteComparison {
  route_name: string;
  buffer_meters: number;
  data_source?: "REAL" | "DEMO";
  affected_parcels: number;
  total_area_hectares: number;
  total_owners: number | null;
  farmland_parcels?: number;
  high_pressure_parcels?: number;
  avg_pressure?: number | null;
  disputed_parcels?: number;
  advisory_dhi_sum?: number | null;
  sample_khasras?: SampleKhasra[];
}

interface CorridorResponse {
  source_table?: string;
  data_source?: "REAL" | "DEMO";
  routes: RouteComparison[];
  disclaimer: string;
}

const DEFAULT_ROUTES = [
  {
    name: "Route A (Northern Bypass)",
    coordinates: [
      [75.786, 22.652],
      [75.805, 22.653],
      [75.823, 22.651],
    ],
  },
  {
    name: "Route B (Central Corridor)",
    coordinates: [
      [75.786, 22.642],
      [75.805, 22.641],
      [75.823, 22.642],
    ],
  },
  {
    name: "Route C (Southern Alignment)",
    coordinates: [
      [75.786, 22.631],
      [75.805, 22.632],
      [75.823, 22.630],
    ],
  },
];

export default function CorridorPlannerPanel() {
  const [bufferMeters, setBufferMeters] = useState(150);
  const [result, setResult] = useState<CorridorResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runCompare = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<CorridorResponse>("/api/v1/spatial/corridor", {
        method: "POST",
        body: JSON.stringify({
          buffer_meters: bufferMeters,
          routes: DEFAULT_ROUTES,
        }),
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to compare corridors");
    } finally {
      setLoading(false);
    }
  };

  const isReal = result?.data_source === "REAL";

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-sm font-semibold">
          <Route className="h-4 w-4 text-blue-600" />
          Corridor Planner (Multi-Route)
        </div>
        {result?.data_source && (
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
              isReal
                ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
            }`}
          >
            {result.data_source}
          </span>
        )}
      </div>
      <p className="mt-1 text-xs text-slate-500">
        Compare 3 alternative alignments around Rau, Indore using PostGIS buffers over real khasras (falls back to demo if not loaded).
      </p>

      <div className="mt-3 flex items-center gap-2 text-xs">
        <label className="text-slate-600 dark:text-slate-300">Buffer (m):</label>
        <input
          type="number"
          min={20}
          max={2000}
          step={10}
          value={bufferMeters}
          onChange={(e) => setBufferMeters(Number(e.target.value) || 150)}
          className="w-24 rounded border border-slate-300 px-2 py-1 dark:border-slate-700 dark:bg-slate-800"
        />
        <button
          type="button"
          onClick={runCompare}
          disabled={loading}
          className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {loading ? "Comparing..." : "Compare Routes"}
        </button>
      </div>

      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}

      {result && (
        <div className="mt-3 space-y-3">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <th className="py-1.5 pr-2">Route</th>
                  <th className="py-1.5 pr-2">Khasras</th>
                  <th className="py-1.5 pr-2">Area (ha)</th>
                  <th className="py-1.5 pr-2">{isReal ? "High Press." : "Owners"}</th>
                  <th className="py-1.5">{isReal ? "Cases" : "DHI"}</th>
                </tr>
              </thead>
              <tbody>
                {result.routes.map((r) => (
                  <tr key={r.route_name} className="border-b border-slate-100 dark:border-slate-800/60">
                    <td className="py-1.5 pr-2 font-medium">{r.route_name}</td>
                    <td className="py-1.5 pr-2">{r.affected_parcels}</td>
                    <td className="py-1.5 pr-2">{r.total_area_hectares}</td>
                    <td className="py-1.5 pr-2">
                      {isReal
                        ? r.high_pressure_parcels ?? 0
                        : r.total_owners !== null
                        ? r.total_owners
                        : "Not stored"}
                    </td>
                    <td className="py-1.5 font-mono">
                      {isReal
                        ? r.disputed_parcels !== undefined
                          ? r.disputed_parcels
                          : "Masked"
                        : r.advisory_dhi_sum !== undefined && r.advisory_dhi_sum !== null
                        ? r.advisory_dhi_sum
                        : "Masked"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {isReal && result.routes.some((r) => r.sample_khasras && r.sample_khasras.length > 0) && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-[11px] dark:border-slate-800 dark:bg-slate-950">
              <div className="mb-1 font-semibold text-slate-700 dark:text-slate-200">
                Sample Affected Khasras (highest building pressure)
              </div>
              <div className="space-y-1.5">
                {result.routes.map((r) =>
                  r.sample_khasras && r.sample_khasras.length > 0 ? (
                    <div key={r.route_name}>
                      <div className="font-medium text-slate-600 dark:text-slate-300">{r.route_name}:</div>
                      <ul className="pl-2 text-slate-500 dark:text-slate-400">
                        {r.sample_khasras.slice(0, 3).map((s) => (
                          <li key={`${r.route_name}-${s.village}-${s.khasra_no}`}>
                            {s.village} #{s.khasra_no} — {s.area_ha} ha
                            {s.pressure !== null ? ` (pressure ${(s.pressure * 100).toFixed(1)})` : ""}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null
                )}
              </div>
            </div>
          )}

          <p className="text-[11px] text-amber-700 dark:text-amber-300">
            {result.disclaimer}
          </p>
        </div>
      )}
    </div>
  );
}
