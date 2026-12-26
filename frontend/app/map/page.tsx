"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useState } from "react";
import AuthGuard from "@/components/AuthGuard";
import SimulationPanel from "@/components/SimulationPanel";
import { ApiError, apiFetch } from "@/lib/api";
import { canRunSimulations } from "@/lib/auth";
import type { ParcelFeatureCollection, UserProfile } from "@/lib/types";

const ParcelMap = dynamic(() => import("@/components/ParcelMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[520px] items-center justify-center rounded-lg border border-slate-200 bg-slate-100 text-sm text-slate-500">
      Loading GIS map...
    </div>
  ),
});

function MapWorkspace({ user }: { user: UserProfile }) {
  const [data, setData] = useState<ParcelFeatureCollection | null>(null);
  const [selectedUlpins, setSelectedUlpins] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiFetch<ParcelFeatureCollection>(
      "/api/v1/parcels?bbox=75.79,22.63,75.81,22.65"
    )
      .then((res) => {
        if (!active) return;
        setData(res);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof ApiError ? err.detail : "Failed to load parcels");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const toggleSelect = useCallback((ulpin: string) => {
    setSelectedUlpins((prev) =>
      prev.includes(ulpin) ? prev.filter((u) => u !== ulpin) : [...prev, ulpin]
    );
  }, []);

  const selectAll = () => {
    if (!data) return;
    setSelectedUlpins(data.features.map((f) => f.properties.ulpin));
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">
            Cadastral Parcel Map (Rau, Indore — Mock)
          </h1>
          <p className="text-xs text-slate-500">
            Click parcels to multi-select. Disputed parcels appear in red (grey
            when dispute data is hidden for your role).
          </p>
        </div>
        <div className="flex gap-2 text-xs">
          <button
            type="button"
            onClick={selectAll}
            className="rounded border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50"
          >
            Select All ({data?.features.length ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setSelectedUlpins([])}
            className="rounded border border-slate-300 bg-white px-3 py-1.5 text-slate-600 hover:bg-slate-50"
          >
            Clear
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          {loading ? (
            <div className="flex h-[520px] items-center justify-center rounded-lg border border-slate-200 bg-white text-sm text-slate-500">
              Loading parcels...
            </div>
          ) : (
            <ParcelMap
              data={data}
              selectedUlpins={selectedUlpins}
              onToggleSelect={toggleSelect}
            />
          )}
        </div>
        <div>
          {canRunSimulations(user) ? (
            <SimulationPanel selectedUlpins={selectedUlpins} />
          ) : (
            <div className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600">
              Policy simulations are not permitted for your role ({user.role}
              {user.is_admin ? ", admin" : ""}).
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function MapPage() {
  return <AuthGuard>{(user) => <MapWorkspace user={user} />}</AuthGuard>;
}
