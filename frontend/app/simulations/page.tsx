"use client";

import { useState } from "react";
import { Sliders, FileText, Info, AlertTriangle } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { apiFetch, ApiError } from "@/lib/api";
import type { UserProfile } from "@/lib/types";

interface PolicySimResult {
  district: string;
  badge: "REAL" | "DEMO";
  impact: {
    affected_parcels: number;
    total_area_hectares: number;
    farmland_loss_hectares: number;
    estimated_households: number;
    pending_disputes: number | null;
    disputes_masked: boolean;
    mask_reason: string | null;
    estimated_cost_crore: number;
    uncertainty_band_crore: { low: number; high: number };
  };
  formulas: Record<string, string>;
  assumptions: string[];
  evidence_trail: {
    parcel_source: string;
    statutory_reference: string;
    computed_at: string;
  };
}

function PolicySimContent({ user }: { user: UserProfile }) {
  const [village, setVillage] = useState("Rau");
  const [circleMult, setCircleMult] = useState(1.25);
  const [bufferM, setBufferM] = useState(100);
  const [compMult, setCompMult] = useState(2.0);
  const [zoning, setZoning] = useState("MIXED_USE");
  const [result, setResult] = useState<PolicySimResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSimulate =
    ["RESEARCHER", "POLICYMAKER", "GOVT_OFFICIAL", "INSTITUTE"].includes(user.role) &&
    !user.is_admin;

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<PolicySimResult>("/api/v1/simulations/policy", {
        method: "POST",
        body: JSON.stringify({
          village: village.trim() || null,
          circle_rate_multiplier: circleMult,
          buffer_width_m: bufferM,
          compensation_multiplier: compMult,
          target_zoning: zoning,
        }),
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Simulation failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
          <Sliders className="h-6 w-6 text-blue-600 dark:text-blue-400" />
          Policy Simulation Sandbox (Indore District)
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Test circle rate adjustments, buffer widths, RFCTLARR compensation multipliers, and zoning changes with transparent formulas, uncertainty bands, and evidence trails.
        </p>
      </div>

      {!canSimulate && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-800 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-300">
          Your role ({user.role}{user.is_admin ? " / Admin" : ""}) has read-only access and cannot run policy simulations.
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      <form
        onSubmit={handleRun}
        className="grid grid-cols-1 gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs md:grid-cols-3 dark:border-slate-800 dark:bg-slate-900"
      >
        <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
          Target Village (Indore)
          <input
            type="text"
            value={village}
            onChange={(e) => setVillage(e.target.value)}
            placeholder="All Indore or e.g. Rau"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          />
        </label>

        <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
          Circle Rate Multiplier ({circleMult.toFixed(2)}x)
          <input
            type="range"
            min={0.5}
            max={3.0}
            step={0.05}
            value={circleMult}
            onChange={(e) => setCircleMult(Number(e.target.value))}
            className="mt-2 w-full"
          />
        </label>

        <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
          Compensation Multiplier ({compMult.toFixed(1)}x)
          <input
            type="range"
            min={1.0}
            max={4.0}
            step={0.25}
            value={compMult}
            onChange={(e) => setCompMult(Number(e.target.value))}
            className="mt-2 w-full"
          />
        </label>

        <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
          Corridor Buffer Width ({bufferM} m)
          <input
            type="range"
            min={20}
            max={500}
            step={10}
            value={bufferM}
            onChange={(e) => setBufferM(Number(e.target.value))}
            className="mt-2 w-full"
          />
        </label>

        <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
          Target Zoning
          <select
            value={zoning}
            onChange={(e) => setZoning(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          >
            <option value="MIXED_USE">MIXED_USE</option>
            <option value="INDUSTRIAL">INDUSTRIAL</option>
            <option value="RESIDENTIAL">RESIDENTIAL</option>
            <option value="GREEN_BELT">GREEN_BELT</option>
          </select>
        </label>

        <div className="flex items-end">
          <button
            type="submit"
            disabled={!canSimulate || loading}
            className="w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? "Running Simulation..." : "Run Policy Simulation"}
          </button>
        </div>
      </form>

      {result && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-xs text-slate-500">Affected Parcels</div>
              <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">
                {result.impact.affected_parcels}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-xs text-slate-500">Total Area / Farmland</div>
              <div className="mt-1 text-xl font-bold text-slate-900 dark:text-white">
                {result.impact.total_area_hectares} ha
              </div>
              <div className="text-[11px] text-amber-600 dark:text-amber-400">
                Farmland: {result.impact.farmland_loss_hectares} ha
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-xs text-slate-500">Est. Households</div>
              <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">
                {result.impact.estimated_households}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-xs text-slate-500">Pending Disputes</div>
              <div className="mt-1 text-xl font-bold text-slate-900 dark:text-white">
                {result.impact.disputes_masked
                  ? "hidden for your role"
                  : result.impact.pending_disputes}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-xs text-slate-500">Est. Cost (INR Cr)</div>
              <div className="mt-1 text-xl font-bold text-blue-600 dark:text-blue-400">
                ₹{result.impact.estimated_cost_crore} Cr
              </div>
              <div className="text-[11px] text-slate-500">
                Range: ₹{result.impact.uncertainty_band_crore.low} – ₹{result.impact.uncertainty_band_crore.high} Cr
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <h3 className="mb-2 flex items-center gap-1.5 text-sm font-bold text-slate-900 dark:text-white">
                <Info className="h-4 w-4 text-blue-600" /> Formulas & Assumptions
              </h3>
              <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
                {Object.entries(result.formulas).map(([k, v]) => (
                  <li key={k}>
                    <span className="font-semibold">{k}:</span> {v}
                  </li>
                ))}
              </ul>
              <ul className="mt-3 list-disc space-y-1 pl-4 text-xs text-slate-500 dark:text-slate-400">
                {result.assumptions.map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <h3 className="mb-2 flex items-center gap-1.5 text-sm font-bold text-slate-900 dark:text-white">
                <FileText className="h-4 w-4 text-emerald-600" /> Evidence Trail ({result.badge})
              </h3>
              <dl className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
                <div>
                  <dt className="font-semibold">Parcel Data Source:</dt>
                  <dd>{result.evidence_trail.parcel_source}</dd>
                </div>
                <div>
                  <dt className="font-semibold">Statutory Basis:</dt>
                  <dd>{result.evidence_trail.statutory_reference}</dd>
                </div>
                <div>
                  <dt className="font-semibold">Computed At:</dt>
                  <dd>{new Date(result.evidence_trail.computed_at).toLocaleString()}</dd>
                </div>
              </dl>
              <div className="mt-3 flex items-start gap-1.5 rounded-lg bg-amber-50 p-2.5 text-[11px] text-amber-800 dark:bg-amber-950/50 dark:text-amber-300">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                Advisory decision-support simulation only; requires human expert verification.
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function SimulationsPage() {
  return <AuthGuard>{(user) => <PolicySimContent user={user} />}</AuthGuard>;
}
