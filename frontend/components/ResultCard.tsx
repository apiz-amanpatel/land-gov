"use client";

import type { DHIResult, DiversionResult, SimulationRunOut } from "@/lib/types";

interface ResultCardProps {
  run: SimulationRunOut;
}

export default function ResultCard({ run }: ResultCardProps) {
  if (run.status === "QUEUED" || run.status === "RUNNING") {
    return (
      <div className="rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-800 dark:border-blue-900 dark:bg-blue-950/50 dark:text-blue-300">
        Simulation {run.model} is <strong>{run.status}</strong>...
      </div>
    );
  }

  if (run.status === "FAILED") {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300">
        Simulation failed: {run.error || "Unknown error"}
      </div>
    );
  }

  if (!run.result) return null;

  if (run.model === "DHI") {
    const res = run.result as DHIResult;
    return (
      <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-baseline justify-between">
          <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Dispute Hazard Index (DHI)
          </h3>
          <span className="text-xs text-slate-500 dark:text-slate-400">
            Run {run.run_id.slice(0, 8)}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-3 rounded bg-slate-50 p-3 dark:bg-slate-800/70">
          <div>
            <div className="text-xs text-slate-500 dark:text-slate-400">Total DHI</div>
            <div className="text-2xl font-bold text-slate-900 dark:text-white">
              {res.total.toFixed(3)}
            </div>
          </div>
          <div>
            <div className="text-xs text-slate-500 dark:text-slate-400">Mean per Parcel</div>
            <div className="text-2xl font-bold text-slate-900 dark:text-white">
              {res.mean_per_parcel.toFixed(3)}
            </div>
          </div>
        </div>

        <div className="space-y-2">
          {res.parcels.map((p) => (
            <div
              key={p.ulpin}
              className="rounded border border-slate-100 bg-slate-50/70 p-2.5 text-xs dark:border-slate-800 dark:bg-slate-800/50"
            >
              <div className="flex justify-between font-medium text-slate-800 dark:text-slate-100">
                <span>ULPIN {p.ulpin}</span>
                <span>Score: {p.score.toFixed(3)}</span>
              </div>
              <div className="mt-1 flex gap-3 text-slate-600 dark:text-slate-400">
                <span>Litigation: {p.factors.litigation}</span>
                <span>Unverified: {p.factors.unverified}</span>
                <span>Fragmentation: {p.factors.fragmentation}</span>
              </div>
            </div>
          ))}
        </div>

        <p className="border-t border-slate-100 pt-2 text-xs italic text-slate-500 dark:border-slate-800 dark:text-slate-400">
          {res.disclaimer}
        </p>
      </div>
    );
  }

  const divRes = run.result as DiversionResult;
  return (
    <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-baseline justify-between">
        <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Agricultural Diversion Probability
        </h3>
        <span className="text-xs text-slate-500 dark:text-slate-400">
          Run {run.run_id.slice(0, 8)}
        </span>
      </div>

      <div className="space-y-2">
        {divRes.parcels.map((p) => (
          <div
            key={p.ulpin}
            className="rounded border border-slate-100 bg-slate-50/70 p-2.5 text-xs dark:border-slate-800 dark:bg-slate-800/50"
          >
            <div className="flex justify-between font-medium text-slate-800 dark:text-slate-100">
              <span>ULPIN {p.ulpin}</span>
              <span>
                {p.probability !== null
                  ? `P = ${p.probability.toFixed(4)}`
                  : `Missing: ${(p.missing_fields || []).join(", ")}`}
              </span>
            </div>
            {p.terms && (
              <div className="mt-1 flex flex-wrap gap-2 text-slate-600 dark:text-slate-400">
                <span>b0: {p.terms.intercept}</span>
                <span>NDVI: {p.terms.ndvi}</span>
                <span>Prox: {p.terms.proximity}</span>
                <span>Circle: {p.terms.circle_rate}</span>
                <span>Irrig: {p.terms.irrigation}</span>
              </div>
            )}
          </div>
        ))}
      </div>

      <p className="border-t border-slate-100 pt-2 text-xs italic text-slate-500 dark:border-slate-800 dark:text-slate-400">
        {divRes.disclaimer}
      </p>
    </div>
  );
}
