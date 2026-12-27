"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Database,
  Info,
  ShieldCheck,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";

interface ModelCardEntry {
  file: string;
  model_name?: string;
  card?: Record<string, unknown>;
  error?: string;
}

interface ModelCardsResponse {
  district: string;
  models_dir: string;
  card_count: number;
  cards: ModelCardEntry[];
  audit_summary: Record<string, unknown> | null;
  deterministic_baselines: Record<string, string>;
}

function asString(val: unknown, fallback = "—"): string {
  if (val === null || val === undefined || val === "") return fallback;
  return String(val);
}

function asRecord(val: unknown): Record<string, unknown> | null {
  return val && typeof val === "object" && !Array.isArray(val)
    ? (val as Record<string, unknown>)
    : null;
}

export default function ModelGovernancePanel() {
  const [data, setData] = useState<ModelCardsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    apiFetch<ModelCardsResponse>("/api/v1/models/cards")
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof ApiError ? err.detail : "Failed to load model cards",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (loading) {
    return (
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {[1, 2, 3, 4, 5, 6].map((i) => (
          <div
            key={i}
            className="h-52 animate-pulse rounded-xl border border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-900"
          />
        ))}
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
        {error}
      </div>
    );
  }

  if (!data) return null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
          <Cpu className="h-6 w-6 text-blue-600 dark:text-blue-400" />
          Model Governance &amp; Model Cards ({data.district})
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Live cards loaded from <code>backend/models/*_card.json</code> (
          {data.card_count} found), alongside deterministic policy baselines and
          audit status.
        </p>
      </div>

      <div className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
        <span>
          <strong>Advisory Decision Support Only:</strong> Simulations and ML
          scores are empirical estimations intended solely to support research
          and policy evaluation. They do not constitute executive, revenue, or
          judicial determinations and require human expert review.
        </span>
      </div>

      {/* Deterministic Baselines */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-900 dark:text-white">
          <ShieldCheck className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
          Retained Deterministic Baselines
        </h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {Object.entries(data.deterministic_baselines).map(([key, note]) => (
            <div
              key={key}
              className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-950"
            >
              <div className="font-mono font-semibold text-slate-900 dark:text-slate-100">
                {key}
              </div>
              <p className="mt-1 text-slate-600 dark:text-slate-300">{note}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Trained ML Model Cards */}
      {data.cards.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">
          No <code>*_card.json</code> files found in{" "}
          <code>backend/models/</code>.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {data.cards.map((entry) => {
            const card = entry.card || {};
            const provenance = asString(
              card.provenance || card.data_provenance,
              "COMMITTED",
            );
            const isReal = provenance.toUpperCase().includes("REAL");
            const metrics = asRecord(card.metrics);
            const constFeats = Array.isArray(card.constant_features)
              ? (card.constant_features as string[])
              : [];
            const features = Array.isArray(card.features)
              ? (card.features as string[])
              : [];

            return (
              <article
                key={entry.file}
                className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-bold text-slate-900 dark:text-white">
                        {entry.model_name || entry.file}
                      </h3>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400">
                        {asString(
                          card.algorithm || card.model_type,
                          entry.file,
                        )}
                      </p>
                    </div>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        isReal
                          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                          : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                      }`}
                    >
                      {provenance}
                    </span>
                  </div>

                  {entry.error ? (
                    <p className="text-xs text-red-600 dark:text-red-400">
                      {entry.error}
                    </p>
                  ) : (
                    <>
                      <dl className="grid grid-cols-2 gap-x-2 gap-y-1 text-[11px] text-slate-600 dark:text-slate-300">
                        <div>
                          <dt className="text-slate-400">Version</dt>
                          <dd className="font-mono">
                            {asString(card.version)}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-slate-400">Rows</dt>
                          <dd className="font-mono">
                            {asString(
                              card.row_count ?? card.n_rows ?? card.n_samples,
                            )}
                          </dd>
                        </div>
                        <div className="col-span-2 truncate">
                          <dt className="text-slate-400">Source</dt>
                          <dd className="inline-flex items-center gap-1">
                            <Database className="h-3 w-3 shrink-0 text-blue-500" />
                            {asString(
                              card.source_csv ||
                                card.data_source ||
                                card.dataset,
                              "See raw card",
                            )}
                          </dd>
                        </div>
                      </dl>

                      {metrics && (
                        <div className="rounded-lg bg-slate-50 p-2.5 text-[11px] dark:bg-slate-950">
                          <div className="mb-1 font-semibold text-slate-700 dark:text-slate-200">
                            Metrics
                          </div>
                          <ul className="space-y-0.5">
                            {Object.entries(metrics)
                              .filter(
                                ([, v]) => typeof v !== "object" || v === null,
                              )
                              .slice(0, 6)
                              .map(([k, v]) => (
                                <li
                                  key={k}
                                  className="flex justify-between gap-2"
                                >
                                  <span className="text-slate-500 dark:text-slate-400">
                                    {k}
                                  </span>
                                  <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">
                                    {asString(v)}
                                  </span>
                                </li>
                              ))}
                          </ul>
                        </div>
                      )}

                      {constFeats.length > 0 && (
                        <p className="rounded-lg bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                          Constant feature(s): {constFeats.join(", ")}
                        </p>
                      )}

                      {features.length > 0 && (
                        <p className="text-[11px] text-slate-500 dark:text-slate-400">
                          <span className="font-medium text-slate-700 dark:text-slate-300">
                            Features ({features.length}):
                          </span>{" "}
                          {features.slice(0, 6).join(", ")}
                          {features.length > 6 ? "…" : ""}
                        </p>
                      )}
                    </>
                  )}
                </div>

                {!entry.error && (
                  <details className="mt-3 border-t border-slate-100 pt-2 text-[11px] dark:border-slate-800">
                    <summary className="cursor-pointer font-medium text-blue-600 hover:underline dark:text-blue-400">
                      Inspect raw JSON card
                    </summary>
                    <pre className="mt-2 max-h-48 overflow-auto rounded-lg bg-slate-50 p-2 text-[10px] text-slate-800 dark:bg-slate-950 dark:text-slate-200">
                      {JSON.stringify(card, null, 2)}
                    </pre>
                  </details>
                )}
              </article>
            );
          })}
        </div>
      )}

      {/* Audit Summary */}
      {data.audit_summary && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-bold text-slate-900 dark:text-white">
            <CheckCircle2 className="h-4 w-4 text-blue-600 dark:text-blue-400" />
            Training Audit Summary (<code>audit_summary.json</code>)
          </h2>
          <pre className="max-h-64 overflow-auto rounded-lg bg-slate-50 p-3 text-xs text-slate-800 dark:bg-slate-950 dark:text-slate-200">
            {JSON.stringify(data.audit_summary, null, 2)}
          </pre>
        </section>
      )}

      <div className="flex items-start gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900/60 dark:text-slate-400">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-500" />
        <span>
          Human-in-the-loop governance: statistical validation, historical
          ground-truth verification, and nodal officer sign-off are required
          before treating any model output as policy guidance.
        </span>
      </div>
    </div>
  );
}
