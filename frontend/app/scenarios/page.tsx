"use client";

import { useEffect, useState } from "react";
import { FileDown, Plus, Sliders, Trash2 } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { apiFetch } from "@/lib/api";
import { canRunSimulations } from "@/lib/auth";
import type { UserProfile } from "@/lib/types";

interface ScenarioItem {
  scenario_id: string;
  name: string;
  description: string | null;
  model: "DHI" | "DIVERSION";
  parameters: Record<string, unknown>;
  last_run_id: string | null;
  last_status: string | null;
  last_result: Record<string, unknown> | null;
  created_at: string;
}

function ScenarioStudio({ user }: { user: UserProfile }) {
  const [scenarios, setScenarios] = useState<ScenarioItem[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [model, setModel] = useState<"DHI" | "DIVERSION">("DHI");
  const [w1, setW1] = useState(0.5);
  const [w2, setW2] = useState(0.3);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    apiFetch<ScenarioItem[]>("/api/v1/scenarios")
      .then((res) => {
        setScenarios(res);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const saveScenario = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setError(null);
    const w3 = Number(Math.max(0, 1 - w1 - w2).toFixed(2));
    try {
      await apiFetch("/api/v1/scenarios", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          description: description.trim() || null,
          model,
          parameters:
            model === "DHI"
              ? { weights: { w1, w2, w3 } }
              : { coefficients: { b0: -2.0, b1: 3.0, b2: 2.0, b3: 0.02, b4: 1.5 } },
        }),
      });
      setName("");
      setDescription("");
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save scenario");
    }
  };

  const removeScenario = async (id: string) => {
    await apiFetch(`/api/v1/scenarios/${id}`, { method: "DELETE" });
    setScenarios((prev) => prev.filter((s) => s.scenario_id !== id));
  };

  const downloadPdf = async (s: ScenarioItem) => {
    const token = window.localStorage.getItem("landgov_token") || "";
    const base = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    const resp = await fetch(`${base}/api/v1/reports/pdf`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({
        title: `Policy Scenario Report — ${s.name}`,
        model: s.model,
        assumptions: s.parameters,
        results: s.last_result ?? { status: s.last_status ?? "Saved preset" },
      }),
    });
    if (!resp.ok) return;
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${s.name.toLowerCase().replace(/[^a-z0-9]+/g, "_")}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-bold">
          <Sliders className="h-5 w-5 text-blue-600" /> Scenario Studio &amp; PDF Reports
        </h1>
        <p className="text-xs text-slate-500">
          Save simulation presets, compare assumptions side by side, and export advisory PDF reports.
        </p>
      </div>

      {canRunSimulations(user) && (
        <form
          onSubmit={saveScenario}
          className="grid grid-cols-1 gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900 md:grid-cols-4"
        >
          <input
            type="text"
            required
            placeholder="Scenario name (e.g., High Litigation Weight)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-800"
          />
          <input
            type="text"
            placeholder="Notes / policy assumption"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-800"
          />
          <select
            value={model}
            onChange={(e) => setModel(e.target.value as "DHI" | "DIVERSION")}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-800"
          >
            <option value="DHI">DHI (Eq. 3.2)</option>
            <option value="DIVERSION">Diversion (Eq. 3.1)</option>
          </select>
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700"
          >
            <Plus className="h-4 w-4" /> Save Scenario
          </button>
          {model === "DHI" && (
            <div className="flex items-center gap-4 text-xs md:col-span-4">
              <label>
                w1 (Litigation): <b>{w1.toFixed(2)}</b>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={w1}
                  onChange={(e) => setW1(Number(e.target.value))}
                  className="ml-2"
                />
              </label>
              <label>
                w2 (Unverified): <b>{w2.toFixed(2)}</b>
                <input
                  type="range"
                  min={0}
                  max={1 - w1}
                  step={0.05}
                  value={w2}
                  onChange={(e) => setW2(Number(e.target.value))}
                  className="ml-2"
                />
              </label>
            </div>
          )}
        </form>
      )}

      {error && <p className="text-xs text-red-600">{error}</p>}

      {loading ? (
        <div className="text-sm text-slate-500">Loading saved scenarios...</div>
      ) : scenarios.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-xs text-slate-500 dark:border-slate-700">
          No saved scenarios yet. Save a preset above to compare and export PDF reports.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {scenarios.map((s) => (
            <div
              key={s.scenario_id}
              className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold">{s.name}</h2>
                  <span className="rounded bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-700 dark:bg-blue-950 dark:text-blue-300">
                    {s.model}
                  </span>
                </div>
                {s.description && (
                  <p className="mt-1 text-xs text-slate-500">{s.description}</p>
                )}
                <pre className="mt-3 overflow-x-auto rounded bg-slate-50 p-2 text-[11px] dark:bg-slate-800">
                  {JSON.stringify(s.parameters, null, 2)}
                </pre>
              </div>
              <div className="mt-4 flex items-center justify-between gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => downloadPdf(s)}
                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
                >
                  <FileDown className="h-3.5 w-3.5" /> Export PDF
                </button>
                <button
                  type="button"
                  onClick={() => removeScenario(s.scenario_id)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function ScenariosPage() {
  return <AuthGuard>{(user) => <ScenarioStudio user={user} />}</AuthGuard>;
}
