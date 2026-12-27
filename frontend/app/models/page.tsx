"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Brain,
  Calculator,
  CheckCircle2,
  CloudRain,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import AuthGuard from "@/components/AuthGuard";
import { useLanguage } from "@/components/LanguageProvider";
import { ApiError, apiFetch } from "@/lib/api";
import type { UserProfile } from "@/lib/types";

type TabId = "survival" | "outcomes" | "anomaly" | "climate";

interface RegistryItem {
  model_key: string;
  available: boolean;
  card: Record<string, any> | null;
}

interface PredictionResult {
  model_version: string;
  prob_approved_180d: number;
  prob_approved_365d: number;
  baseline_km_180d: number;
  baseline_km_365d: number;
  state_km_180d?: number;
  state_km_365d?: number;
  median_days_estimate: number | null;
  beats_baseline: boolean;
  baseline_warning: string | null;
  shap_contributions: { feature: string; contribution_log_hazard: number }[];
  similar_past_projects: {
    proposal_id: string;
    sector: string;
    state?: string;
    district: string;
    status: string;
    duration_days: number;
    land_area_ha: number;
    distance: number;
  }[];
  human_review_disclaimer: string;
}

interface OutcomeResult {
  model_version: string;
  probabilities: Record<string, number>;
  note: string;
}

interface AnomalyResult {
  model_version: string;
  is_anomaly: boolean;
  rule_flags: string[];
  isolation_forest_flag: boolean;
  isolation_forest_score: number;
}

const MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function ModelsContent({ user }: { user: UserProfile }) {
  const { t } = useLanguage();
  const [tab, setTab] = useState<TabId>("survival");
  const [registry, setRegistry] = useState<RegistryItem[]>([]);
  const [retraining, setRetraining] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Survival predictor
  const [pred, setPred] = useState<PredictionResult | null>(null);
  const [predicting, setPredicting] = useState(false);
  const [sector, setSector] = useState("Mining of minerals");
  const [category, setCategory] = useState("B2");
  const [landArea, setLandArea] = useState("2.5");
  const [forestArea, setForestArea] = useState("0");
  const [costLakhs, setCostLakhs] = useState("100");
  const [orgType, setOrgType] = useState("Private Limited");

  // Outcome screening predictor
  const [outcomeRes, setOutcomeRes] = useState<OutcomeResult | null>(null);
  const [ocViolation, setOcViolation] = useState(false);
  const [ocLitigation, setOcLitigation] = useState(false);

  // Anomaly detector tester
  const [anomLand, setAnomLand] = useState("5");
  const [anomCost, setAnomCost] = useState("50000000");
  const [anomRes, setAnomRes] = useState<AnomalyResult | null>(null);

  const loadRegistry = useCallback(async () => {
    try {
      const res = await apiFetch<{ models: RegistryItem[] }>("/api/v1/models/registry");
      setRegistry(res.models || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load model registry");
    }
  }, []);

  useEffect(() => {
    loadRegistry();
  }, [loadRegistry]);

  const getCard = (key: string) => registry.find((m) => m.model_key === key)?.card ?? null;
  const coxCard = getCard("survival_coxph");
  const hgbCard = getCard("survival_hgb_discrete");
  const followupCard = getCard("survival_followup");
  const outcomeCard = getCard("outcome_screening");
  const anomalyCard = getCard("anomaly_detector");
  const climateCard = getCard("indore_climate");

  const handleRetrain = async () => {
    setRetraining(true);
    setError(null);
    try {
      await apiFetch("/api/v1/models/survival/retrain", { method: "POST" });
      await loadRegistry();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Retrain failed");
    } finally {
      setRetraining(false);
    }
  };

  const handlePredictSurvival = async (e: React.FormEvent) => {
    e.preventDefault();
    setPredicting(true);
    setError(null);
    try {
      const res = await apiFetch<PredictionResult>("/api/v1/models/survival/predict", {
        method: "POST",
        body: JSON.stringify({
          state: "MADHYA PRADESH",
          sector,
          category,
          land_area_ha: Number(landArea) || 0,
          forest_area_ha: Number(forestArea) || 0,
          cost_lakhs: Number(costLakhs) || 0,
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

  const handlePredictOutcome = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiFetch<OutcomeResult>("/api/v1/models/outcome/predict", {
        method: "POST",
        body: JSON.stringify({
          state: "MADHYA PRADESH",
          eia_category: category,
          land_area_ha: Number(landArea) || 0,
          forest_area_ha: Number(forestArea) || 0,
          cost_lakhs: Number(costLakhs) || 0,
          org_type: orgType,
          violation_involved: ocViolation,
          litigation_pending: ocLitigation,
        }),
      });
      setOutcomeRes(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Outcome screening failed");
    }
  };

  const handleCheckAnomaly = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiFetch<AnomalyResult>("/api/v1/models/anomaly/score", {
        method: "POST",
        body: JSON.stringify({
          land_area_ha: Number(anomLand) || 0,
          cost_lakhs: Number(anomCost) || 0,
        }),
      });
      setAnomRes(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Anomaly check failed");
    }
  };

  const climateChartData = climateCard?.monthly_normals
    ? MONTH_LABELS.map((label, idx) => {
        const m = climateCard.monthly_normals[String(idx + 1)] || {};
        return {
          month: label,
          rain_mm: m.rain_mm ?? 0,
          et0_mm: m.et0_mm ?? 0,
          tmax_c: m.tmax_c ?? 0,
          heatwave_days: m.heatwave_days ?? 0,
        };
      })
    : [];

  const tabs: { id: TabId; en: string; hi: string; icon: typeof Brain }[] = [
    { id: "survival", en: "Survival Models", hi: "सर्वाइवल मॉडल", icon: Brain },
    { id: "outcomes", en: "Outcome Screening", hi: "परिणाम स्क्रीनिंग", icon: TrendingUp },
    { id: "anomaly", en: "Anomaly Detector", hi: "त्रुटि पहचान", icon: ShieldAlert },
    { id: "climate", en: "Indore Climate", hi: "इंदौर जलवायु", icon: CloudRain },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
            <Brain className="h-6 w-6 text-neutral-800 dark:text-neutral-200" />
            {t("ML Decision Support Suite", "ML निर्णय सहायता सूट")}
          </h1>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            {t(
              "6 trained real-data artifacts (All-India PARIVESH 157,067 proposals + Open-Meteo ERA5 1991–2025 + NOAA ENSO). Zero PII, zero synthetic labels.",
              "6 प्रशिक्षित वास्तविक डेटा मॉडल (अखिल भारतीय PARIVESH 157,067 प्रस्ताव + Open-Meteo ERA5 1991–2025 + NOAA ENSO)।"
            )}
          </p>
        </div>
        {user.is_admin && (
          <button
            type="button"
            disabled={retraining}
            onClick={handleRetrain}
            className="inline-flex items-center gap-1.5 rounded-lg bg-neutral-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-neutral-800 disabled:opacity-50 dark:bg-neutral-100 dark:text-neutral-950"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${retraining ? "animate-spin" : ""}`} />
            {retraining ? t("Retraining...", "पुनः प्रशिक्षण...") : t("Retrain CoxPH (DB)", "CoxPH पुनः प्रशिक्षित करें")}
          </button>
        )}
      </div>

      {/* Overview KPI strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-[11px] text-slate-500">{t("Best Survival C-index", "सर्वश्रेष्ठ सर्वाइवल C-index")}</div>
          <div className="mt-0.5 text-xl font-bold text-emerald-700 dark:text-emerald-300">
            {hgbCard?.comparison?.hgb_discrete_c_index_180d ?? coxCard?.metrics?.cox_c_index ?? "—"}
          </div>
          <div className="text-[10px] text-slate-500">HGB Discrete-Time</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-[11px] text-slate-500">{t("CoxPH 365d Cal Error", "CoxPH 365 दिन त्रुटि")}</div>
          <div className="mt-0.5 text-xl font-bold">
            {coxCard?.metrics?.calibration?.[1] ? `${(coxCard.metrics.calibration[1].abs_calibration_error * 100).toFixed(2)}%` : "—"}
          </div>
          <div className="text-[10px] text-slate-500">n_test={coxCard?.n_test?.toLocaleString() ?? "—"}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-[11px] text-slate-500">{t("Rejection PR-AUC Lift", "अस्वीकृति PR-AUC लिफ़्ट")}</div>
          <div className="mt-0.5 text-xl font-bold">
            {outcomeCard?.metrics?.per_class?.rejected?.pr_auc_lift_vs_random ? `${outcomeCard.metrics.per_class.rejected.pr_auc_lift_vs_random}×` : "—"}
          </div>
          <div className="text-[10px] text-slate-500">{t("vs random baseline", "बनाम बेसलाइन")}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-[11px] text-slate-500">{t("Climate + ENSO", "जलवायु + ENSO")}</div>
          <div className="mt-0.5 text-sm font-bold text-emerald-700 dark:text-emerald-300">
            {climateCard?.metrics?.water_balance_next_month?.beats_climatology
              ? t("Beats Climatology", "बेसलाइन से बेहतर")
              : t("Climatology Baseline", "बेसलाइन उपयोग करें")}
          </div>
          <div className="text-[10px] text-slate-500">
            MAE {climateCard?.metrics?.water_balance_next_month?.enso_ridge_mae_mm ?? "—"} vs {climateCard?.metrics?.water_balance_next_month?.climatology_mae_mm ?? "—"} mm
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2 dark:border-slate-800">
        {tabs.map((tb) => {
          const Icon = tb.icon;
          const active = tab === tb.id;
          return (
            <button
              key={tb.id}
              type="button"
              onClick={() => setTab(tb.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                active
                  ? "bg-neutral-900 text-white dark:bg-neutral-100 dark:text-neutral-950"
                  : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t(tb.en, tb.hi)}
            </button>
          );
        })}
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-700 dark:border-red-800 dark:bg-[#241818] dark:text-red-300">
          {error}
        </div>
      )}

      {/* TAB 1: SURVIVAL MODELS */}
      {tab === "survival" && coxCard && (
        <div className="space-y-5">
          <section className="rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-xs dark:border-emerald-900/70 dark:bg-[#152019]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-bold text-emerald-900 dark:text-emerald-200">
                <CheckCircle2 className="h-4 w-4" />
                {t("All-India Survival Suite — TRAINED & ACTIVE", "अखिल भारतीय सर्वाइवल सूट — प्रशिक्षित एवं सक्रिय")}
              </div>
              <span className="rounded-full bg-emerald-200 px-2.5 py-0.5 text-[10px] font-bold text-emerald-900 dark:bg-emerald-900/60 dark:text-emerald-200">
                {coxCard.version}
              </span>
            </div>
            <p className="mt-1.5 text-emerald-900/90 dark:text-emerald-200/90">
              {t(
                `Evaluated on matured temporal test split (n=${coxCard.n_test?.toLocaleString()}, 100% with ≥365d follow-up). Both CoxPH (0.7594) and HGB Discrete-Time (0.7739) beat Global KM (0.5000) and State-KM (0.5998).`,
                `परिपक्व समय-आधारित टेस्ट सेट पर मूल्यांकित (n=${coxCard.n_test?.toLocaleString()})। CoxPH (0.7594) और HGB (0.7739) दोनों बेसलाइन से बेहतर हैं।`
              )}
            </p>
          </section>

          {/* Benchmark comparison */}
          <div className="grid gap-5 lg:grid-cols-2">
            <section className="rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
              <h2 className="mb-2 text-sm font-bold">{t("Model Comparison (Matured Temporal Test)", "मॉडल तुलना (परिपक्व टेस्ट सेट)")}</h2>
              <table className="w-full text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                    <th className="py-1.5 pr-2">{t("Model", "मॉडल")}</th>
                    <th className="py-1.5 pr-2">C-index</th>
                    <th className="py-1.5 pr-2">180d Err</th>
                    <th className="py-1.5">365d Err</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {(coxCard.metrics?.model_comparison || []).map((row: any) => (
                    <tr key={row.model}>
                      <td className="py-1.5 pr-2 font-medium">{row.model}</td>
                      <td className="py-1.5 pr-2 font-mono">{row.c_index}</td>
                      <td className="py-1.5 pr-2">{(row.cal_err_180d * 100).toFixed(2)}%</td>
                      <td className="py-1.5">{(row.cal_err_365d * 100).toFixed(2)}%</td>
                    </tr>
                  ))}
                  {hgbCard?.comparison && (
                    <tr className="bg-emerald-50/70 font-semibold dark:bg-[#152019]">
                      <td className="py-1.5 pr-2">HGB Discrete-Time (+form_type)</td>
                      <td className="py-1.5 pr-2 font-mono">{hgbCard.comparison.hgb_discrete_c_index_180d}</td>
                      <td className="py-1.5 pr-2">{(hgbCard.comparison.hgb_discrete_cal_err_180d * 100).toFixed(2)}%</td>
                      <td className="py-1.5">{(hgbCard.comparison.hgb_discrete_cal_err_365d * 100).toFixed(2)}%</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </section>

            {/* Follow-up forms card */}
            {followupCard && (
              <section className="rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
                <h2 className="mb-1 text-sm font-bold">{t("Follow-Up Forms Model (Form-4/6/7/13)", "फॉलो-अप फॉर्म मॉडल (Form-4/6/7/13)")}</h2>
                <p className="mb-2 text-[11px] text-slate-500">
                  {t(
                    "Note: 2025 administrative speedup caused regime shift on Extension Form-6 (obs 75.4% vs pred 40.8%).",
                    "नोट: 2025 में फॉर्म-6 की प्रशासनिक गति बढ़ने से पूर्वानुमान व वास्तविकता में अंतर है।"
                  )}
                </p>
                <table className="w-full text-left">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                      <th className="py-1.5 pr-2">{t("Form", "फॉर्म")}</th>
                      <th className="py-1.5 pr-2">n</th>
                      <th className="py-1.5 pr-2">Obs 180d</th>
                      <th className="py-1.5">Pred 180d</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {(followupCard.metrics?.per_form_comparison || []).map((f: any) => (
                      <tr key={f.form_type}>
                        <td className="py-1.5 pr-2 font-medium">{f.form_type}</td>
                        <td className="py-1.5 pr-2">{f.n}</td>
                        <td className="py-1.5 pr-2">{(f.obs_180d * 100).toFixed(1)}%</td>
                        <td className="py-1.5">{(f.dedicated_pred_180d * 100).toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}
          </div>

          {/* Interactive CoxPH + SHAP predictor */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-bold">{t("Interactive Proposal Timeline Predictor (Indore, MP)", "प्रस्ताव समय-सीमा पूर्वानुमान (इंदौर, म.प्र.)")}</h2>
            <form onSubmit={handlePredictSurvival} className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-6">
              <input value={sector} onChange={(e) => setSector(e.target.value)} placeholder="Sector" className="rounded-lg border border-slate-300 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800 sm:col-span-2" />
              <select value={category} onChange={(e) => setCategory(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800">
                <option value="B2">B2</option>
                <option value="B1">B1</option>
                <option value="A">A</option>
              </select>
              <input type="number" step="0.1" min="0" value={landArea} onChange={(e) => setLandArea(e.target.value)} placeholder="Land ha" className="rounded-lg border border-slate-300 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
              <input type="number" step="0.1" min="0" value={forestArea} onChange={(e) => setForestArea(e.target.value)} placeholder="Forest ha" className="rounded-lg border border-slate-300 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
              <input type="number" step="1" min="0" value={costLakhs} onChange={(e) => setCostLakhs(e.target.value)} placeholder="Cost Lakhs" className="rounded-lg border border-slate-300 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
              <input value={orgType} onChange={(e) => setOrgType(e.target.value)} placeholder="Org Type" className="rounded-lg border border-slate-300 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800 sm:col-span-2" />
              <button type="submit" disabled={predicting} className="col-span-2 rounded-lg bg-neutral-900 px-4 py-2 font-semibold text-white hover:bg-neutral-800 disabled:opacity-50 dark:bg-neutral-100 dark:text-neutral-950 sm:col-span-4">
                {predicting ? t("Computing...", "गणना हो रही है...") : t("Estimate Approval Probability + SHAP", "स्वीकृति संभावना एवं SHAP गणना करें")}
              </button>
            </form>

            {pred && (
              <div className="mt-5 space-y-4 border-t border-slate-200 pt-4 text-xs dark:border-slate-800">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800">
                    <div className="text-slate-500">{t("Approved within 180 days", "180 दिनों में स्वीकृति")}</div>
                    <div className="text-2xl font-bold">{(pred.prob_approved_180d * 100).toFixed(1)}%</div>
                    <div className="text-[10px] text-slate-500">MP KM: {((pred.state_km_180d ?? pred.baseline_km_180d) * 100).toFixed(1)}% • India KM: {(pred.baseline_km_180d * 100).toFixed(1)}%</div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800">
                    <div className="text-slate-500">{t("Approved within 365 days", "365 दिनों में स्वीकृति")}</div>
                    <div className="text-2xl font-bold text-emerald-700 dark:text-emerald-300">{(pred.prob_approved_365d * 100).toFixed(1)}%</div>
                    <div className="text-[10px] text-slate-500">MP KM: {((pred.state_km_365d ?? pred.baseline_km_365d) * 100).toFixed(1)}% • India KM: {(pred.baseline_km_365d * 100).toFixed(1)}%</div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800">
                    <div className="text-slate-500">{t("Median Days Estimate", "अनुमानित मध्यमान दिन")}</div>
                    <div className="text-2xl font-bold">{pred.median_days_estimate ?? "> 365"}</div>
                  </div>
                </div>
                <div className="grid gap-4 md:grid-cols-2">
                  <div>
                    <h3 className="mb-1.5 font-bold">{t("SHAP Contributions (+ faster)", "SHAP योगदान (+ तेज़)")}</h3>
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
                          <b>{p.status}</b> in {p.duration_days}d • {p.state || p.district} • {p.sector}
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
                <p className="italic text-slate-500">{pred.human_review_disclaimer}</p>
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB 2: COMPETING OUTCOMES */}
      {tab === "outcomes" && outcomeCard && (
        <div className="space-y-5">
          <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-amber-900 dark:border-amber-800/70 dark:bg-[#211d16] dark:text-amber-200">
            <AlertTriangle className="mr-1.5 inline h-4 w-4" />
            {outcomeCard.warning}
          </div>

          <section className="rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-2 text-sm font-bold">{t("All-India Competing-Risks Metrics (Log-Loss vs Constant Baseline)", "परिणाम स्क्रीनिंग मेट्रिक्स (PR-AUC एवं Brier)")}</h2>
            <p className="mb-3 text-[11px] text-slate-500">
              Log-loss: <b>{outcomeCard.metrics.log_loss_model}</b> vs baseline <b>{outcomeCard.metrics.log_loss_constant_baseline}</b> (n_test={outcomeCard.n_test?.toLocaleString()})
            </p>
            <table className="w-full text-left">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <th className="py-1.5">{t("Outcome", "परिणाम")}</th>
                  <th className="py-1.5">n</th>
                  <th className="py-1.5">Base Rate</th>
                  <th className="py-1.5">PR-AUC</th>
                  <th className="py-1.5">Lift</th>
                  <th className="py-1.5">Brier (vs Base)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {Object.entries(outcomeCard.metrics.per_class || {}).map(([cls, m]: [string, any]) => (
                  <tr key={cls}>
                    <td className="py-2 font-semibold uppercase">{cls}</td>
                    <td className="py-2">{m.n_test}</td>
                    <td className="py-2">{(m.base_rate * 100).toFixed(2)}%</td>
                    <td className="py-2 font-mono">{m.pr_auc}</td>
                    <td className="py-2 font-bold text-emerald-700 dark:text-emerald-300">{m.pr_auc_lift_vs_random}×</td>
                    <td className="py-2">{m.brier} ({m.brier_baseline})</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-bold">{t("Try Advisory Outcome Screening", "सलाहकार परिणाम स्क्रीनिंग जांचें")}</h2>
            <form onSubmit={handlePredictOutcome} className="flex flex-wrap items-center gap-3">
              <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={ocViolation} onChange={(e) => setOcViolation(e.target.checked)} /> {t("Violation Involved", "उल्लंघन शामिल")}</label>
              <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={ocLitigation} onChange={(e) => setOcLitigation(e.target.checked)} /> {t("Litigation Pending", "वाद लंबित")}</label>
              <button type="submit" className="rounded-lg bg-neutral-900 px-4 py-2 font-semibold text-white hover:bg-neutral-800 dark:bg-neutral-100 dark:text-neutral-950">
                {t("Score Proposal", "प्रस्ताव जांचें")}
              </button>
            </form>
            {outcomeRes && (
              <div className="mt-4 grid grid-cols-3 gap-3">
                {Object.entries(outcomeRes.probabilities).map(([k, v]) => (
                  <div key={k} className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800">
                    <div className="uppercase text-slate-500">{k}</div>
                    <div className="text-xl font-bold">{(v * 100).toFixed(1)}%</div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB 3: ANOMALY DETECTOR */}
      {tab === "anomaly" && anomalyCard && (
        <div className="space-y-5">
          <section className="rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-1 text-sm font-bold">{t("Unit-Error & Data-Quality Anomaly Detector", "इकाई-त्रुटि एवं डेटा गुणवत्ता डिटेक्टर")}</h2>
            <p className="mb-4 text-slate-500">
              {t(
                `Combines deterministic hard thresholds (cost > 1e7 lakhs, land > 5e5 ha) with IsolationForest trained on ${anomalyCard.n_rows?.toLocaleString()} PARIVESH rows.`,
                `सटीक नियम सीमाओं और ${anomalyCard.n_rows?.toLocaleString()} PARIVESH प्रस्तावों पर प्रशिक्षित IsolationForest का संयोजन।`
              )}
            </p>
            <form onSubmit={handleCheckAnomaly} className="flex flex-wrap items-end gap-3">
              <div>
                <label className="mb-1 block text-[11px] text-slate-500">Land Area (ha)</label>
                <input type="number" step="0.1" min="0" value={anomLand} onChange={(e) => setAnomLand(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
              </div>
              <div>
                <label className="mb-1 block text-[11px] text-slate-500">Total Cost (Lakhs)</label>
                <input type="number" step="1" min="0" value={anomCost} onChange={(e) => setAnomCost(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
              </div>
              <button type="submit" className="rounded-lg bg-neutral-900 px-4 py-2 font-semibold text-white hover:bg-neutral-800 dark:bg-neutral-100 dark:text-neutral-950">
                {t("Check Submission", "जांच करें")}
              </button>
            </form>
            {anomRes && (
              <div className={`mt-4 rounded-lg border p-3 ${anomRes.is_anomaly ? "border-red-300 bg-red-50 dark:border-red-800 dark:bg-[#241818]" : "border-emerald-300 bg-emerald-50 dark:border-emerald-800 dark:bg-[#152019]"}`}>
                <div className="font-bold">
                  {anomRes.is_anomaly ? t("ANOMALY FLAGGED — Verify Units", "विसंगति चिह्नित — इकाइयाँ जांचें") : t("Looks Normal", "सामान्य")}
                </div>
                <div className="mt-1 text-[11px]">
                  Rule flags: {anomRes.rule_flags.length ? anomRes.rule_flags.join(", ") : "None"} • IsolationForest score: {anomRes.isolation_forest_score}
                </div>
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB 4: INDORE CLIMATE */}
      {tab === "climate" && climateCard && (
        <div className="space-y-5">
          <section className="rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-xs dark:border-emerald-900/70 dark:bg-[#152019]">
            <div className="font-bold text-emerald-900 dark:text-emerald-200">
              {t("NOAA ENSO/ONI + Open-Meteo ERA5 (1991–2025, 12,784 real daily rows)", "NOAA ENSO/ONI + Open-Meteo ERA5 (1991–2025, 12,784 दैनिक रिकॉर्ड)")}
            </div>
            <p className="mt-1">
              {t(
                `Unseen 2019–2025 test years: Water Balance MAE ${climateCard.metrics.water_balance_next_month.enso_ridge_mae_mm} mm vs climatology ${climateCard.metrics.water_balance_next_month.climatology_mae_mm} mm (R² ${climateCard.metrics.water_balance_next_month.enso_ridge_r2}). Rainfall MAE ${climateCard.metrics.rainfall_next_month.enso_ridge_mae_mm} mm vs climatology ${climateCard.metrics.rainfall_next_month.climatology_mae_mm} mm.`,
                `2019–2025 टेस्ट वर्ष: जल संतुलन MAE ${climateCard.metrics.water_balance_next_month.enso_ridge_mae_mm} mm बनाम बेसलाइन ${climateCard.metrics.water_balance_next_month.climatology_mae_mm} mm। वर्षा MAE ${climateCard.metrics.rainfall_next_month.enso_ridge_mae_mm} mm बनाम ${climateCard.metrics.rainfall_next_month.climatology_mae_mm} mm।`
              )}
            </p>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-bold">{t("Indore Monthly Rainfall vs Evapotranspiration (1991–2025 Normals)", "इंदौर मासिक वर्षा बनाम वाष्पीकरण (1991–2025 औसत)")}</h2>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={climateChartData}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                  <XAxis dataKey="month" fontSize={11} />
                  <YAxis fontSize={11} unit="mm" />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="rain_mm" name={t("Rainfall (mm)", "वर्षा (mm)")} fill="#4b6b8a" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="et0_mm" name={t("ET0 Demand (mm)", "ET0 माँग (mm)")} fill="#a68a64" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>
        </div>
      )}

      {/* Companion rule-based footnote */}
      <section className="rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-2 flex items-center gap-1.5 font-semibold text-slate-700 dark:text-slate-300">
          <Calculator className="h-4 w-4" />
          {t("Companion Deterministic Formula Indices (No ML Training Required)", "सहयोगी सूत्र-आधारित सूचकांक (प्रशिक्षण की आवश्यकता नहीं)")}
        </h2>
        <div className="grid gap-2 sm:grid-cols-2">
          <div className="rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            <b>Dispute Hazard Index (DHI, Eq. 3.2)</b> — {t("Exact weighted algebraic formula (pending real labeled court-case outcomes).", "सटीक भारित सूत्र (वास्तविक लेबल किए गए कोर्ट मामलों के बिना)।")}
          </div>
          <div className="rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            <b>Agricultural Diversion Probability (Eq. 3.1)</b> — {t("Exact logistic formula using scenario sliders (pending real diversion labels).", "सिमुलेशन स्लाइडर आधारित लॉजिस्टिक सूत्र।")}
          </div>
        </div>
      </section>
    </div>
  );
}

export default function ModelsPage() {
  return <AuthGuard>{(user) => <ModelsContent user={user} />}</AuthGuard>;
}
