"use client";

import { useEffect, useState } from "react";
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
import type { DashboardSummary, UserProfile } from "@/lib/types";

const PIE_COLORS = ["#ef4444", "#22c55e", "#3b82f6", "#f59e0b"];

function DashboardWorkspace({ user }: { user: UserProfile }) {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiFetch<DashboardSummary>("/api/v1/dashboard/summary")
      .then((res) => {
        if (!active) return;
        setSummary(res);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof ApiError ? err.detail : "Failed to load summary");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return <div className="text-sm text-slate-500">Loading indicators...</div>;
  }

  if (error) {
    return (
      <div className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
        {error}
      </div>
    );
  }

  if (!summary) return null;

  const cards = [
    { label: "Total Parcels (Mock)", value: String(summary.parcels) },
    {
      label: "Total Mapped Area",
      value: `${summary.total_area_hectares.toFixed(1)} ha`,
    },
    {
      label: "Pending Court Cases",
      value:
        summary.pending_cases === null
          ? "Hidden (role)"
          : String(summary.pending_cases),
    },
    { label: "Indexed Documents", value: String(summary.documents) },
    { label: "My Simulation Runs", value: String(summary.runs_by_me) },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">
          Governance Indicators Dashboard
        </h1>
        <p className="text-xs text-slate-500">
          Signed in as {user.full_name} ({user.role})
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {cards.map((c) => (
          <div
            key={c.label}
            className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
          >
            <div className="text-xs font-medium text-slate-500">{c.label}</div>
            <div className="mt-2 text-2xl font-bold text-slate-900">
              {c.value}
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">
            Land Use Distribution (Parcel Count &amp; Hectares)
          </h2>
          <div className="mt-4 h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={summary.land_use_breakdown}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="land_use" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="count" name="Parcels" fill="#2563eb" radius={[4, 4, 0, 0]} />
                <Bar dataKey="area_hectares" name="Area (ha)" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">
              Cadastral Verification
            </h2>
            <div className="mt-4 h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={summary.verification_breakdown}
                    dataKey="count"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={70}
                    label
                  >
                    {summary.verification_breakdown.map((entry, idx) => (
                      <Cell
                        key={entry.name}
                        fill={entry.name === "Verified" ? "#16a34a" : "#f59e0b"}
                      />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">
              Dispute Status
            </h2>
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
                      outerRadius={70}
                      label
                    >
                      {summary.dispute_breakdown.map((entry, idx) => (
                        <Cell
                          key={entry.name}
                          fill={
                            entry.name === "Disputed"
                              ? "#ef4444"
                              : PIE_COLORS[idx % PIE_COLORS.length]
                          }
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
    </div>
  );
}

export default function DashboardPage() {
  return <AuthGuard>{(user) => <DashboardWorkspace user={user} />}</AuthGuard>;
}
