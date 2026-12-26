"use client";

import { useEffect, useState } from "react";
import AuthGuard from "@/components/AuthGuard";
import { ApiError, apiFetch } from "@/lib/api";
import type { DashboardSummary, UserProfile } from "@/lib/types";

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
      label: "Pending Court Cases",
      value:
        summary.pending_cases === null
          ? "Hidden (role)"
          : String(summary.pending_cases),
    },
    { label: "Visible Documents", value: String(summary.documents) },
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

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map((c) => (
          <div
            key={c.label}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <div className="text-xs font-medium text-slate-500">{c.label}</div>
            <div className="mt-2 text-2xl font-bold text-slate-900">
              {c.value}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function DashboardPage() {
  return <AuthGuard>{(user) => <DashboardWorkspace user={user} />}</AuthGuard>;
}
