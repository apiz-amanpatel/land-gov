"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Brain, CheckCircle2, RefreshCw, Calculator } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { useLanguage } from "@/components/LanguageProvider";
import { ApiError, apiFetch } from "@/lib/api";
import type { UserProfile } from "@/lib/types";

interface CalibrationRow {
  horizon_days: number;
  mean_predicted_prob: number;
  observed_km_prob: number;
  abs_calibration_error: number;
}

interface GroupErrorRow {
  group: string;
  n: number;
  events: number;
  predicted_180d: number;
  observed_km_180d: number;
  abs_error_180d: number;
}

interface ModelCard {
  trained: boolean;
  model_name?: string;
  version?: string;
  trained_at?: string;
  dataset?: string;
  n_total?: number;
  n_train?: number;
  n_test?: number;
  n_events_total?: number;
  n_censored_total?: number;
  train_date_range?: [string, string];
  test_date_range?: [string, string];
  features_used?: string[];
  excluded_leakage_or_pii?: string[];
  metrics?: {
    cox_c_index: number;
    baseline_km_c_index: number;
    beats_baseline: boolean;
    baseline_prob_180d: number;
    baseline_prob_365d: number;
    calibration: CalibrationRow[];
    error_by_sector: GroupErrorRow[];
    error_by_district: GroupErrorRow[];
  };
  baseline_warning?: string | null;
  explanation_method?: string;
  limitations?: string[];
  human_review_disclaimer?: string;
  rule_based_models?: { name: string; type: string }[];
}

interface PredictionResult {
  model_version: string;
  prob_approved_180d: number;
  prob_approved_365d: number;
  baseline_km_180d: number;
  baseline_km_365d: number;
  median_days_estimate: number | null;
  beats_baseline: boolean;
  baseline_warning: string | null;
  shap_contributions: { feature: string; contribution_log_hazard: number }[];
  similar_past_projects: {
    proposal_id: string;
    sector: string;
    district: string;
    status: string;
    duration_days: number;
    land_area_ha: number;
    distance: number;
  }[];
  human_review_disclaimer: string;
}

function ModelsContent({ user }: { user: UserProfile }) {
  const { t } = useLanguage();
  const [card, setCard] = useState<ModelCard | null>(null);
  const [retraining, setRetraining] = useState(false);
  const [pred, setPred] = useState<PredictionResult | null>(null);
  const [predicting, setPredicting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [sector, setSector] = useState("Mining of minerals");
  const [category, setCategory] = useState("B2");
  const [landArea, setLandArea] = useState("2.5");
  const [forestArea, setForestArea] = useState("0");
  const [costLakhs, setCostLakhs] = useState("100");
  const [orgType, setOrgType] = useState("Private Limited");

  const loadCard = useCallback(async () => {
    try {
      const res = await apiFetch<ModelCard>("/api/v1/models/survival/card");
      setCard(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load model card");
    }
  }, []);

  useEffect(() => {
    loadCard();
  }, [loadCard]);

  const handleRetrain = async () => {
    setRetraining(true);
    setError(null);
    try {
      const res = await apiFetch<ModelCard>("/api/v1/models/survival/retrain", { method: "POST" });
      setCard({ ...res, trained: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Retrain failed");
    } finally {
      setRetraining(false);
    }
  };

  const handlePredict = async (e: React.FormEvent) => {
    e.preventDefault();
    setPredicting(true);
    setError(null);
    try {
      const res = await apiFetch<PredictionResult>("/api/v1/models/survival/predict", {
        method: "POST",
        body: JSON.stringify({
          sector,
          category,
          land_area_ha: Number(landArea),
          forest_area_ha: Number(forestArea),
          cost_lakhs: Number(costLakhs),
          district: "Indore",
          org_type: orgType,
        }),
      });
      setPred(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Prediction failed");
    } finally {
      setPredicting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
              <Brain className="h-6 w-6" />
              {t("Survival ML Decision Support", "ML निर्णय समर्थन — स्वीकृति समय मॉडल")}
            </h1>
            {card?.trained && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-bold text-emerald-800 dark:bg-[#152019] dark:text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" />
                {t("TRAINED & ACTIVE", "प्रशिक्षित एवं सक्रिय")} ({card.version})
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            {t(
              "Trained Cox Proportional Hazards model on real PARIVESH MP data, handling right-censored pending proposals.",
              "वास्तविक PARIVESH मध्य प्रदेश डेटा पर प्रशिक्षित CoxPH मॉडल (लंबित प्रस्तावों सहित)।"
            )}
          </p>
        </div>
        {user.is_admin && (
          <button
            type="button"
            disabled={retraining}
            onClick={handleRetrain}
            className="inline-flex items-center gap-1.5 rounded-lg bg-neutral-900 px-4 py-2 text-xs font-semibold text-white hover:bg-neutral-800 disabled:opacity-50 dark:bg-neutral-100 dark:text-neutral-950"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${retraining ? "animate-spin" : ""}`} />
            {retraining ? t("Retraining...", "प्रशिक्षण जारी...") : t("Retrain Model (Admin)", "मॉडल पुनः प्रशिक्षित करें")}
          </button>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-[#241818] dark:text-red-300">
          {error}
        </div>
      )}

      {card?.baseline_warning && (
        <div className="flex items-start gap-2 rounded-xl border border-amber-400 bg-amber-50 p-3 text-xs font-semibold text-amber-900 dark:border-amber-800 dark:bg-[#211d16] dark:text-amber-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{card.baseline_warning}</span>
        </div>
      )}

      {/* 1. Primary Trained Model Card FIRST */}
      {card?.trained && card.metrics && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-[11px] text-slate-500">{t("Cox C-Index (Test)", "Cox C-इंडेक्स")}</div>
              <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">{card.metrics.cox_c_index.toFixed(3)}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-[11px] text-slate-500">{t("KM Baseline", "KM बेसलाइन")}</div>
              <div className="mt-1 text-2xl font-bold">{card.metrics.baseline_km_c_index.toFixed(3)}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-[11px] text-slate-500">{t("Beats Baseline?", "बेसलाइन से बेहतर?")}</div>
              <div className={`mt-1 text-xl font-bold ${card.metrics.beats_baseline ? "text-emerald-600 dark:text-emerald-400" : "text-amber-600"}`}>
                {card.metrics.beats_baseline ? t("YES", "हाँ") : t("NO", "नहीं")}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-[11px] text-slate-500">{t("Events / Censored", "स्वीकृत / लंबित")}</div>
              <div className="mt-1 text-lg font-bold">{card.n_events_total} / {card.n_censored_total}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-[11px] text-slate-500">{t("Artifact Version", "संस्करण")}</div>
              <div className="mt-1 truncate font-mono text-xs font-bold">{card.version}</div>
            </div>
          </div>

          {/* Interactive Predictor */}
          <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-sm font-bold">
              {t("Estimate Approval Timeline (Application-Time Features Only)", "स्वीकृति समय अनुमान (केवल आवेदन समय के विवरण)")}
            </h2>
            <form onSubmit={handlePredict} className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-6">
              <input value={sector} onChange={(e) => setSector(e.target.value)} placeholder={t("Sector", "क्षेत्र")} className="col-span-2 rounded-lg border border-slate-300 px-2.5 py-2 dark:border-slate-700 dark:bg-slate-800" />
              <input value={category} onChange={(e) => setCategory(e.target.value)} placeholder={t("Category", "श्रेणी")} className="rounded-lg border border-slate-300 px-2.5 py-2 dark:border-slate-700 dark:bg-slate-800" />
              <input type="number" step="0.1" min="0" value={landArea} onChange={(e) => setLandArea(e.target.value)} placeholder={t("Land ha", "भूमि हे.")} className="rounded-lg border border-slate-300 px-2.5 py-2 dark:border-slate-700 dark:bg-slate-800" />
              <input type="number" step="0.1" min="0" value={forestArea} onChange={(e) => setForestArea(e.target.value)} placeholder={t("Forest ha", "वन हे.")} className="rounded-lg border border-slate-300 px-2.5 py-2 dark:border-slate-700 dark:bg-slate-800" />
              <input type="number" step="1" min="0" value={costLakhs} onChange={(e) => setCostLakhs(e.target.value)} placeholder={t("Cost Lakhs", "लागत लाख")} className="rounded-lg border border-slate-300 px-2.5 py-2 dark:border-slate-700 dark:bg-slate-800" />
              <input value={orgType} onChange={(e) => setOrgType(e.target.value)} placeholder={t("Org Legal Type", "संस्था प्रकार")} className="col-span-2 rounded-lg border border-slate-300 px-2.5 py-2 dark:border-slate-700 dark:bg-slate-800 sm:col-span-4" />
              <button type="submit" disabled={predicting} className="col-span-2 rounded-lg bg-neutral-900 px-4 py-2 font-semibold text-white hover:bg-neutral-800 disabled:opacity-50 dark:bg-neutral-100 dark:text-neutral-950">
                {predicting ? t("Estimating...", "गणना...") : t("Estimate P(180d / 365d)", "अनुमान लगाएँ (180/365 दिन)")}
              </button>
            </form>

            {pred && (
              <div className="space-y-4 border-t border-slate-100 pt-4 text-xs dark:border-slate-800">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800">
                    <div className="text-slate-500">{t("P(Approved ≤ 180 days)", "180 दिनों में स्वीकृति संभावना")}</div>
                    <div className="text-2xl font-bold">{(pred.prob_approved_180d * 100).toFixed(1)}%</div>
                    <div className="text-[10px] text-slate-500">KM baseline: {(pred.baseline_km_180d * 100).toFixed(1)}%</div>
                  </div>
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 dark:border-emerald-900/60 dark:bg-[#152019]">
                    <div className="text-slate-500">{t("P(Approved ≤ 365 days)", "365 दिनों में स्वीकृति संभावना")}</div>
                    <div className="text-2xl font-bold text-emerald-700 dark:text-emerald-300">{(pred.prob_approved_365d * 100).toFixed(1)}%</div>
                    <div className="text-[10px] text-slate-500">KM baseline: {(pred.baseline_km_365d * 100).toFixed(1)}%</div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800">
                    <div className="text-slate-500">{t("Median Days Estimate", "अनुमानित मध्यमान दिन")}</div>
                    <div className="text-2xl font-bold">{pred.median_days_estimate ?? "> 365"}</div>
                  </div>
                </div>

                <div className="grid gap-4 md:grid-cols-2">
                  <div>
                    <h3 className="mb-1.5 font-bold">{t("SHAP Feature Contributions (+ faster)", "SHAP योगदान (+ तेज़ स्वीकृति)")}</h3>
                    <ul className="space-y-1 text-[11px]">
                      {pred.shap_contributions.map((c) => (
                        <li key={c.feature} className="flex justify-between rounded bg-slate-50 px-2.5 py-1 dark:bg-slate-800">
                          <span className="truncate font-mono">{c.feature}</span>
                          <span className={c.contribution_log_hazard >= 0 ? "font-semibold text-emerald-600 dark:text-emerald-400" : "font-semibold text-red-600 dark:text-red-400"}>
                            {c.contribution_log_hazard >= 0 ? "+" : ""}{c.contribution_log_hazard.toFixed(3)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <h3 className="mb-1.5 font-bold">{t("Similar Past Proposals", "समान पिछले प्रस्ताव")}</h3>
                    <ul className="space-y-1 text-[11px]">
                      {pred.similar_past_projects.map((p) => (
                        <li key={p.proposal_id} className="rounded bg-slate-50 px-2.5 py-1 dark:bg-slate-800">
                          <b>{p.status}</b> in {p.duration_days}d • {p.district} • {p.sector} ({p.land_area_ha} ha)
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                <p className="italic text-slate-500">{pred.human_review_disclaimer}</p>
              </div>
            )}
          </section>

          <div className="grid gap-5 lg:grid-cols-2">
            <section className="rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
              <h2 className="mb-2 text-sm font-bold">{t("Calibration (Temporal Test Set)", "कैलिब्रेशन (टेस्ट डेटा)")}</h2>
              <table className="w-full text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                    <th className="py-1.5">{t("Horizon", "अवधि")}</th>
                    <th className="py-1.5">{t("Predicted", "अनुमानित")}</th>
                    <th className="py-1.5">{t("Observed KM", "वास्तविक KM")}</th>
                    <th className="py-1.5">{t("Abs Error", "त्रुटि")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {card.metrics.calibration.map((c) => (
                    <tr key={c.horizon_days}>
                      <td className="py-2 font-semibold">{c.horizon_days} days</td>
                      <td className="py-2">{(c.mean_predicted_prob * 100).toFixed(1)}%</td>
                      <td className="py-2">{(c.observed_km_prob * 100).toFixed(1)}%</td>
                      <td className="py-2">{(c.abs_calibration_error * 100).toFixed(1)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-3 text-[11px] text-slate-500">
                Train: {card.train_date_range?.[0]} – {card.train_date_range?.[1]} (n={card.n_train}) • Test: {card.test_date_range?.[0]} – {card.test_date_range?.[1]} (n={card.n_test})
              </p>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
              <h2 className="mb-2 text-sm font-bold">{t("Error by Sector (180-Day)", "क्षेत्रानुसार त्रुटि (180 दिन)")}</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                      <th className="py-1.5 pr-2">{t("Sector", "क्षेत्र")}</th>
                      <th className="py-1.5 pr-2">n</th>
                      <th className="py-1.5 pr-2">Pred</th>
                      <th className="py-1.5 pr-2">Obs</th>
                      <th className="py-1.5">Err</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {card.metrics.error_by_sector.slice(0, 6).map((s) => (
                      <tr key={s.group}>
                        <td className="max-w-[160px] truncate py-1.5 pr-2">{s.group}</td>
                        <td className="py-1.5 pr-2">{s.n}</td>
                        <td className="py-1.5 pr-2">{(s.predicted_180d * 100).toFixed(0)}%</td>
                        <td className="py-1.5 pr-2">{(s.observed_km_180d * 100).toFixed(0)}%</td>
                        <td className="py-1.5">{(s.abs_error_180d * 100).toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        </div>
      )}

      {/* Compact footnote for deterministic algebraic scores */}
      <section className="rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-2 flex items-center gap-1.5 font-semibold text-slate-700 dark:text-slate-300">
          <Calculator className="h-4 w-4" />
          {t("Companion Deterministic Formula Indices (No ML Training Required)", "सहयोगी सूत्र-आधारित सूचकांक (प्रशिक्षण की आवश्यकता नहीं)")}
        </h2>
        <div className="grid gap-2 sm:grid-cols-2">
          <div className="rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            <b>Dispute Hazard Index (DHI, Eq. 3.2)</b> — {t("Exact weighted algebraic formula (transparency by design).", "सटीक भारित सूत्र (पूर्ण पारदर्शिता)।")}
          </div>
          <div className="rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            <b>Agricultural Diversion Probability (Eq. 3.1)</b> — {t("Exact logistic formula using scenario sliders.", "सिमुलेशन स्लाइडर आधारित लॉजिस्टिक सूत्र।")}
          </div>
        </div>
      </section>
    </div>
  );
}

export default function ModelsPage() {
  return <AuthGuard>{(user) => <ModelsContent user={user} />}</AuthGuard>;
}
