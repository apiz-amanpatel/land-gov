"use client";

import { useState } from "react";
import { Search } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import type { ParcelFeature, ParcelFeatureCollection } from "@/lib/types";

export default function ParcelSearchBar({
  onSelectParcel,
}: {
  onSelectParcel: (feature: ParcelFeature) => void;
}) {
  const [village, setVillage] = useState("");
  const [khasra, setKhasra] = useState("");
  const [results, setResults] = useState<ParcelFeature[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!village.trim() && !khasra.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams();
      if (village.trim()) qs.set("village", village.trim());
      if (khasra.trim()) qs.set("khasra", khasra.trim());
      const fc = await apiFetch<ParcelFeatureCollection>(`/api/v1/parcels/search?${qs.toString()}`);
      setResults(fc.features || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Parcel search failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-2 rounded-xl border border-slate-200 bg-white p-2.5 dark:border-slate-700 dark:bg-slate-900">
      <form onSubmit={handleSearch} className="flex gap-1.5">
        <input
          type="text"
          placeholder="Village (e.g. Rau)"
          value={village}
          onChange={(e) => setVillage(e.target.value)}
          className="w-1/2 rounded-lg border border-slate-300 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
        />
        <input
          type="text"
          placeholder="Khasra (e.g. 101/1)"
          value={khasra}
          onChange={(e) => setKhasra(e.target.value)}
          className="w-1/2 rounded-lg border border-slate-300 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
        />
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center rounded-lg bg-blue-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-blue-700"
        >
          <Search className="h-3.5 w-3.5" />
        </button>
      </form>
      {error && <p className="text-[11px] text-red-600 dark:text-red-400">{error}</p>}
      {results.length > 0 && (
        <div className="max-h-40 space-y-1 overflow-y-auto border-t border-slate-200 pt-1.5 dark:border-slate-800">
          {results.map((f, idx) => (
            <button
              key={`${f.properties.village}-${f.properties.khasra_number}-${idx}`}
              type="button"
              onClick={() => onSelectParcel(f)}
              className="flex w-full items-center justify-between rounded-md px-2 py-1 text-left text-xs hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <span className="font-medium text-slate-900 dark:text-slate-100">
                {f.properties.village} • Khasra {f.properties.khasra_number}
              </span>
              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                {f.properties.is_demo ? "DEMO BOUNDARY" : f.properties.verification_status}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
