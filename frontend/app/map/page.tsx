"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useState } from "react";
import AuthGuard from "@/components/AuthGuard";
import SimulationPanel from "@/components/SimulationPanel";
import { ApiError, apiFetch } from "@/lib/api";
import { canRunSimulations } from "@/lib/auth";
import type { ParcelFeature, ParcelFeatureCollection, UserProfile } from "@/lib/types";

const ParcelMap = dynamic(() => import("@/components/ParcelMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[540px] items-center justify-center rounded-lg border border-slate-200 bg-slate-100 text-sm text-slate-500">
      Loading GIS map...
    </div>
  ),
});

function MapWorkspace({ user }: { user: UserProfile }) {
  const [data, setData] = useState<ParcelFeatureCollection | null>(null);
  const [selectedUlpins, setSelectedUlpins] = useState<string[]>([]);
  const [inspected, setInspected] = useState<ParcelFeature | null>(null);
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
        if (res.features.length > 0) {
          setInspected(res.features[0]);
        }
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
            Click parcels to inspect details and multi-select for policy simulations.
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
        <div className="space-y-4 lg:col-span-2">
          {loading ? (
            <div className="flex h-[540px] items-center justify-center rounded-lg border border-slate-200 bg-white text-sm text-slate-500">
              Loading parcels...
            </div>
          ) : (
            <ParcelMap
              data={data}
              selectedUlpins={selectedUlpins}
              onToggleSelect={toggleSelect}
              onInspect={setInspected}
            />
          )}

          {inspected && (
            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-900">
                  Parcel Inspector —{" "}
                  {inspected.properties.label
                    ? `Parcel ${inspected.properties.label} (`
                    : ""}
                  ULPIN {inspected.properties.ulpin}
                  {inspected.properties.label ? ")" : ""}
                </h2>
                <span
                  className={`rounded px-2 py-0.5 text-xs font-medium ${
                    inspected.properties.cadastral_verified
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-amber-50 text-amber-700"
                  }`}
                >
                  {inspected.properties.cadastral_verified
                    ? "Cadastral Verified"
                    : "Unverified Boundary"}
                </span>
              </div>
              <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                <div>
                  <span className="text-slate-500">Village / Survey</span>
                  <div className="font-medium text-slate-800">
                    {inspected.properties.village} ({inspected.properties.survey_number})
                  </div>
                </div>
                <div>
                  <span className="text-slate-500">Land Use</span>
                  <div className="font-medium text-slate-800">
                    {inspected.properties.land_use}
                  </div>
                </div>
                <div>
                  <span className="text-slate-500">Area / Co-Owners</span>
                  <div className="font-medium text-slate-800">
                    {inspected.properties.area_hectares} ha •{" "}
                    {inspected.properties.owner_count} owner(s)
                  </div>
                </div>
                <div>
                  <span className="text-slate-500">Litigation Status</span>
                  <div className="font-medium text-slate-800">
                    {inspected.properties.dispute_flag === undefined
                      ? "Hidden (role)"
                      : inspected.properties.dispute_flag
                      ? `Disputed (${inspected.properties.pending_cases ?? 0} pending)`
                      : "Clear"}
                  </div>
                </div>
              </div>
              {inspected.properties.cases && inspected.properties.cases.length > 0 && (
                <div className="mt-3 border-t border-slate-100 pt-2 text-xs">
                  <span className="font-medium text-slate-700">Court Cases: </span>
                  {inspected.properties.cases.map((c) => (
                    <span
                      key={c.case_number}
                      className="mr-2 inline-block rounded bg-slate-100 px-2 py-0.5 text-slate-700"
                    >
                      {c.case_number} ({c.status})
                    </span>
                  ))}
                </div>
              )}
            </div>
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
