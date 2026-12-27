"use client";

import { useState } from "react";
import { Route } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface RouteComparison {
  route_name: string;
  buffer_meters: number;
  affected_parcels: number;
  total_area_hectares: number;
  total_owners: number;
  disputed_parcels?: number;
  advisory_dhi_sum?: number;
}

interface CorridorResponse {
  routes: RouteComparison[];
  disclaimer: string;
}

const DEFAULT_ROUTES = [
  {
    name: "Route A (Northern Bypass - Mock)",
    coordinates: [
      [75.786, 22.652],
      [75.805, 22.653],
      [75.823, 22.651],
    ],
  },
  {
    name: "Route B (Central Corridor - Mock)",
    coordinates: [
      [75.786, 22.642],
      [75.805, 22.641],
      [75.823, 22.642],
    ],
  },
  {
    name: "Route C (Southern Alignment - Mock)",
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

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center gap-1.5 text-sm font-semibold">
        <Route className="h-4 w-4 text-blue-600" />
        Corridor Planner (Multi-Route)
      </div>
      <p className="mt-1 text-xs text-slate-500">
        Compare 3 alternative mock alignments around Rau, Indore using PostGIS buffers.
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
        <div className="mt-3 space-y-2">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <th className="py-1.5 pr-2">Route</th>
                  <th className="py-1.5 pr-2">Parcels</th>
                  <th className="py-1.5 pr-2">Area (ha)</th>
                  <th className="py-1.5 pr-2">Owners</th>
                  <th className="py-1.5">DHI (Advisory)</th>
                </tr>
              </thead>
              <tbody>
                {result.routes.map((r) => (
                  <tr key={r.route_name} className="border-b border-slate-100 dark:border-slate-800/60">
                    <td className="py-1.5 pr-2 font-medium">{r.route_name}</td>
                    <td className="py-1.5 pr-2">{r.affected_parcels}</td>
                    <td className="py-1.5 pr-2">{r.total_area_hectares}</td>
                    <td className="py-1.5 pr-2">{r.total_owners}</td>
                    <td className="py-1.5 font-mono">
                      {r.advisory_dhi_sum !== undefined ? r.advisory_dhi_sum : "Masked"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[11px] text-amber-700 dark:text-amber-300">
            {result.disclaimer}
          </p>
        </div>
      )}
    </div>
  );
}
