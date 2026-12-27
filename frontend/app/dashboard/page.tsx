"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import AuthGuard from "@/components/AuthGuard";
import { ApiError, apiFetch } from "@/lib/api";
import type {
  DashboardSummary,
  ParcelFeatureCollection,
  UserProfile,
} from "@/lib/types";

const ParcelMap = dynamic(() => import("@/components/ParcelMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[420px] items-center justify-center rounded-xl border border-slate-200 bg-slate-100 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-900">
      Loading linked map...
    </div>
  ),
});

function DashboardWorkspace({ user }: { user: UserProfile }) {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [parcels, setParcels] = useState<ParcelFeatureCollection | null>(null);
  const [landUseFilter, setLandUseFilter] = useState<string | null>(null);
  const [verifiedFilter, setVerifiedFilter] = useState<boolean | null>(null);
  const [selectedUlpins, setSelectedUlpins] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiFetch<DashboardSummary>("/api/v1/dashboard/summary"),
      apiFetch<ParcelFeatureCollection>(
        "/api/v1/parcels?bbox=75.77,22.61,75.84,22.68&limit=600"
      ),
    ])
      .then(([sumRes, parcelRes]) => {
        if (!active) return;
        setSummary(sumRes);
        setParcels(parcelRes);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof ApiError ? err.detail : "Failed to load dashboard");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const filteredParcels = useMemo<ParcelFeatureCollection | null>(() => {
    if (!parcels) return null;
    return {
      type: "FeatureCollection",
      features: parcels.features.filter((f) => {
        if (landUseFilter && f.properties.land_use !== landUseFilter) return false;
        if (verifiedFilter !== null && f.properties.cadastral_verified !== verifiedFilter)
          return false;
        return true;
      }),
    };
  }, [parcels, landUseFilter, verifiedFilter]);

  if (loading) {
    return <div className="text-sm text-slate-500">Loading indicators...</div>;
  }

  if (error) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
        {error}
      </div>
    );
  }

  if (!summary) return null;

  const cards = [
    { label: "Total Parcels (Mock)", value: String(summary.parcels) },
    { label: "Total Mapped Area", value: `${summary.total_area_hectares.toFixed(1)} ha` },
    {
      label: "Pending Court Cases",
      value: summary.pending_cases === null ? "hidden for your role" : String(summary.pending_cases),
    },
    { label: "Indexed Documents", value: String(summary.documents) },
    { label: "My Simulation Runs", value: String(summary.runs_by_me) },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900 dark:text-white">
            Linked Governance Dashboard
          </h1>
          <p className="text-xs text-slate-500">
            Click any bar or pie slice to filter the linked map below. Signed in as{" "}
            {user.full_name} ({user.role}).
          </p>
        </div>
        {(landUseFilter || verifiedFilter !== null) && (
          <button
            type="button"
            onClick={() => {
              setLandUseFilter(null);
              setVerifiedFilter(null);
            }}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            Reset Chart Filters
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {cards.map((c) => (
          <div
            key={c.label}
            className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="text-xs font-medium text-slate-500">{c.label}</div>
            <div className="mt-2 text-2xl font-bold">{c.value}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold">
            Land Use Distribution (Click bar to filter map)
          </h2>
          <div className="mt-4 h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={summary.land_use_breakdown}
                onClick={(state) => {
                  const lu = state?.activeLabel;
                  if (typeof lu === "string") {
                    setLandUseFilter((prev) => (prev === lu ? null : lu));
                  }
                }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.2} />
                <XAxis dataKey="land_use" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="count" name="Parcels" fill="#2563eb" radius={[4, 4, 0, 0]} />
                <Bar dataKey="area_hectares" name="Area (ha)" fill="#009e73" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-sm font-semibold">Cadastral Verification</h2>
            <div className="mt-4 h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={summary.verification_breakdown}
                    dataKey="count"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={68}
                    label
                    onClick={(entry) => {
                      const isVer = entry.name === "Verified";
                      setVerifiedFilter((prev) => (prev === isVer ? null : isVer));
                    }}
                  >
                    {summary.verification_breakdown.map((entry) => (
                      <Cell
                        key={entry.name}
                        fill={entry.name === "Verified" ? "#009e73" : "#d55e00"}
                      />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-sm font-semibold">Dispute Status</h2>
            {summary.dispute_breakdown.length === 0 ? (
              <div className="mt-16 text-center text-xs text-slate-500">
                Dispute breakdown hidden for {user.role} role.
              </div>
            ) : (
              <div className="mt-4 h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={summary.dispute_breakdown}
                      dataKey="count"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      outerRadius={68}
                      label
                    >
                      {summary.dispute_breakdown.map((entry) => (
                        <Cell
                          key={entry.name}
                          fill={entry.name === "Disputed" ? "#d55e00" : "#009e73"}
                        />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Linked Map */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="font-semibold">
            Linked Parcel Map — Showing {filteredParcels?.features.length ?? 0} of{" "}
            {parcels?.features.length ?? 0} parcels
          </span>
          <span className="text-slate-500">
            Active filters: {landUseFilter ?? "All Land Uses"} •{" "}
            {verifiedFilter === null
              ? "All Verification"
              : verifiedFilter
              ? "Verified Only"
              : "Unverified Only"}
          </span>
        </div>
        <div className="h-[440px]">
          <ParcelMap
            data={filteredParcels}
            colorMetric="land_use"
            selectedUlpins={selectedUlpins}
            onToggleSelect={(u) =>
              setSelectedUlpins((prev) =>
                prev.includes(u) ? prev.filter((x) => x !== u) : [...prev, u]
              )
            }
          />
        </div>
      </div>
    </div>
  );
}

export default function DashboardPage() {
  return <AuthGuard>{(user) => <DashboardWorkspace user={user} />}</AuthGuard>;
}
