"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, apiFetch } from "@/lib/api";
import type { SimulationQueuedResponse, SimulationRunOut } from "@/lib/types";
import ResultCard from "./ResultCard";

interface SimulationPanelProps {
  selectedUlpins: string[];
}

export default function SimulationPanel({ selectedUlpins }: SimulationPanelProps) {
  const [model, setModel] = useState<"DHI" | "DIVERSION">("DHI");

  // DHI weights: w3 = 1 - w1 - w2 (never negative)
  const [w1, setW1] = useState(0.5);
  const [w2, setW2] = useState(0.3);
  const w3 = Math.max(0, Number((1 - w1 - w2).toFixed(2)));

  // Diversion coefficients
  const [b0, setB0] = useState(-2.0);
  const [b1, setB1] = useState(3.0);
  const [b2, setB2] = useState(2.0);
  const [b3, setB3] = useState(0.02);
  const [b4, setB4] = useState(1.5);

  const [run, setRun] = useState<SimulationRunOut | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  function handleW1Change(val: number) {
    const nextW1 = Math.min(1, Math.max(0, val));
    setW1(nextW1);
    if (nextW1 + w2 > 1) {
      setW2(Number((1 - nextW1).toFixed(2)));
    }
  }

  function handleW2Change(val: number) {
    const maxW2 = Number((1 - w1).toFixed(2));
    setW2(Math.min(maxW2, Math.max(0, val)));
  }

  function startSimulation() {
    if (selectedUlpins.length === 0) {
      setError("Select at least one parcel on the map first.");
      return;
    }
    setError(null);

    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (pollRef.current) clearInterval(pollRef.current);

    debounceRef.current = setTimeout(async () => {
      setSubmitting(true);
      try {
        const endpoint =
          model === "DHI"
            ? "/api/v1/simulations/dhi"
            : "/api/v1/simulations/diversion";
        const body =
          model === "DHI"
            ? {
                parcel_ulpins: selectedUlpins,
                weights: { w1, w2, w3 },
              }
            : {
                parcel_ulpins: selectedUlpins,
                coefficients: { b0, b1, b2, b3, b4 },
              };

        const queued = await apiFetch<SimulationQueuedResponse>(endpoint, {
          method: "POST",
          body: JSON.stringify(body),
        });

        setRun({
          run_id: queued.run_id,
          model,
          status: "QUEUED",
          parameters: body,
          result: null,
          error: null,
          created_at: new Date().toISOString(),
          finished_at: null,
        });

        const startedAt = Date.now();
        pollRef.current = setInterval(async () => {
          if (Date.now() - startedAt > 30000) {
            if (pollRef.current) clearInterval(pollRef.current);
            setSubmitting(false);
            setError("Simulation timed out after 30 seconds.");
            return;
          }
          try {
            const latest = await apiFetch<SimulationRunOut>(
              `/api/v1/simulations/${queued.run_id}`
            );
            setRun(latest);
            if (latest.status === "SUCCEEDED" || latest.status === "FAILED") {
              if (pollRef.current) clearInterval(pollRef.current);
              setSubmitting(false);
            }
          } catch (pollErr) {
            if (pollRef.current) clearInterval(pollRef.current);
            setSubmitting(false);
            setError(
              pollErr instanceof ApiError ? pollErr.detail : "Polling failed"
            );
          }
        }, 1000);
      } catch (err) {
        setSubmitting(false);
        setError(err instanceof ApiError ? err.detail : "Failed to start simulation");
      }
    }, 300);
  }

  return (
    <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="space-y-2">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Policy Simulation
        </h2>
        <div className="grid grid-cols-2 gap-1 rounded bg-slate-100 p-1 text-xs dark:bg-slate-800">
          <button
            type="button"
            onClick={() => setModel("DHI")}
            className={`rounded px-2.5 py-1 font-medium transition-colors ${
              model === "DHI"
                ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-white"
                : "text-slate-600 dark:text-slate-400"
            }`}
          >
            DHI (Eq 3.2)
          </button>
          <button
            type="button"
            onClick={() => setModel("DIVERSION")}
            className={`rounded px-2.5 py-1 font-medium transition-colors ${
              model === "DIVERSION"
                ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-white"
                : "text-slate-600 dark:text-slate-400"
            }`}
          >
            Diversion (Eq 3.1)
          </button>
        </div>
      </div>

      <div className="text-xs text-slate-600 dark:text-slate-300">
        Selected parcels: <strong>{selectedUlpins.length}</strong>
      </div>

      {model === "DHI" ? (
        <div className="space-y-3 text-xs text-slate-700 dark:text-slate-200">
          <label className="block">
            <div className="flex justify-between">
              <span>w1 (Litigation)</span>
              <span>{w1.toFixed(2)}</span>
            </div>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={w1}
              onChange={(e) => handleW1Change(parseFloat(e.target.value))}
              className="w-full"
            />
          </label>
          <label className="block">
            <div className="flex justify-between">
              <span>w2 (Unverified Cadastral)</span>
              <span>{w2.toFixed(2)}</span>
            </div>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={w2}
              onChange={(e) => handleW2Change(parseFloat(e.target.value))}
              className="w-full"
            />
          </label>
          <div className="flex justify-between text-slate-500 dark:text-slate-400">
            <span>w3 (Fragmentation = 1 - w1 - w2)</span>
            <span>{w3.toFixed(2)}</span>
          </div>
        </div>
      ) : (
        <div className="space-y-2 text-xs text-slate-700 dark:text-slate-200">
          {[
            { label: "b0 (Intercept)", val: b0, set: setB0, min: -5, max: 5, step: 0.1 },
            { label: "b1 (NDVI)", val: b1, set: setB1, min: 0, max: 6, step: 0.1 },
            { label: "b2 (Proximity)", val: b2, set: setB2, min: 0, max: 5, step: 0.1 },
            { label: "b3 (Circle Rate)", val: b3, set: setB3, min: 0, max: 0.1, step: 0.005 },
            { label: "b4 (Irrigation)", val: b4, set: setB4, min: 0, max: 5, step: 0.1 },
          ].map((s) => (
            <label key={s.label} className="block">
              <div className="flex justify-between">
                <span>{s.label}</span>
                <span>{s.val}</span>
              </div>
              <input
                type="range"
                min={s.min}
                max={s.max}
                step={s.step}
                value={s.val}
                onChange={(e) => s.set(parseFloat(e.target.value))}
                className="w-full"
              />
            </label>
          ))}
        </div>
      )}

      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-2 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      <button
        type="button"
        disabled={submitting || selectedUlpins.length === 0}
        onClick={startSimulation}
        className="w-full rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
      >
        {submitting ? "Running..." : `Run ${model} Simulation`}
      </button>

      {run && <ResultCard run={run} />}
    </div>
  );
}
