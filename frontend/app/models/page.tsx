"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  Brain,
  Calculator,
  CheckCircle2,
  CloudRain,
  ShieldAlert,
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

type TabId = "audited" | "anomaly" | "climate" | "diagnostics";

interface RegistryItem {
  model_key: string;
  available: boolean;
  card: Record<string, any> | null;
}

interface AnomalyResult {
  model_version: string;
  is_anomaly: boolean;
  rule_flags: string[];
  isolation_forest_flag: boolean;
  isolation_forest_score: number;
}

const MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function ModelsContent({ user: _user }: { user: UserProfile }) {
  const { t } = useLanguage();
  const [tab, setTab] = useState<TabId>("audited");
  const [registry, setRegistry] = useState<RegistryItem[]>([]);
  const [error, setError] = useState<string | null>(null);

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
  const auditedCard = getCard("audited_proposal_check");
  const coxCard = getCard("survival_coxph_leakfree");
  const outcomeCard = getCard("outcome_screening_leakfree");
  const anomalyCard = getCard("anomaly_detector");
  const climateCard = getCard("indore_climate");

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
        return { month: label, rain_mm: m.rain_mm ?? 0, et0_mm: m.et0_mm ?? 0 };
      })
    : [];

  const tabs: { id: TabId; en: string; hi: string; icon: typeof Brain }[] = [
    { id: "audited", en: "Audited Proposal Check", hi: "ऑडिटेड प्रस्ताव जाँच", icon: CheckCircle2 },
    { id: "anomaly", en: "Anomaly Detector", hi: "त्रुटि पहचान", icon: ShieldAlert },
    { id: "climate", en: "Indore Climate", hi: "इंदौर जलवायु", icon: CloudRain },
    { id: "diagnostics", en: "Leak-Free Diagnostics", hi: "लीक-मुक्त डायग्नोस्टिक्स", icon: Brain },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
            <Brain className="h-6 w-6 text-neutral-800 dark:text-neutral-200" />
            {t("Audited ML Decision Support", "ऑडिटेड ML निर्णय सहायता")}
          </h1>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            {t(
              "Strictly leak-free models trained on 157,067 public PARIVESH records (ODbL 1.0) + 35 years of Open-Meteo ERA5 & NOAA ENSO data. Leaking post-filing fields removed.",
              "157,067 सार्वजनिक PARIVESH रिकॉर्ड + 35 वर्ष Open-Meteo ERA5 एवं NOAA ENSO पर प्रशिक्षित लीक-मुक्त मॉडल।"
            )}
          </p>
        </div>
        <Link
          href="/models/audited"
          className="inline-flex items-center gap-1.5 rounded-lg bg-neutral-900 px-4 py-2 text-xs font-semibold text-white hover:bg-neutral-800 dark:bg-neutral-100 dark:text-neutral-950"
        >
          {t("Open Proposal Check", "प्रस्ताव जाँच खोलें")} <ArrowRight className="h-3.5 w-3.5" />
        </Link>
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

      {/* TAB 1: AUDITED PROPOSAL CHECK */}
      {tab === "audited" && auditedCard && (
        <div className="space-y-5">
          <div className="rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-xs dark:border-emerald-900/70 dark:bg-[#152019]">
            <div className="font-bold text-emerald-900 dark:text-emerald-200">
              {t("Primary Served Models — Audited & Leak-Free (Purged Temporal Split)", "मुख्य सक्रिय मॉडल — ऑडिटेड एवं लीक-मुक्त")}
            </div>
            <p className="mt-1 text-emerald-900/90 dark:text-emerald-200/90">
              {t(
                "Excluded leaking fields: Category, Project Category, Project Category (Code), Organization Legal Status, and form_type.",
                "हटाए गए लीक करने वाले फ़ील्ड: Category, Project Category, Project Category (Code), Organization Legal Status, form_type।"
              )}
            </p>
          </div>

          <section className="overflow-x-auto rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
            <table className="w-full text-left">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-3">{t("Task", "कार्य")}</th>
                  <th className="py-2 pr-3">{t("Audited Holdout Result", "ऑडिटेड परिणाम")}</th>
                  <th className="py-2">{t("What Is Served", "क्या उपयोग होता है")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                <tr>
                  <td className="py-2.5 pr-3 font-medium">{t("Approved within 180 days", "180 दिनों में स्वीकृति")}</td>
                  <td className="py-2.5 pr-3">Model AUC {auditedCard.grant_within_180?.test?.auc} vs baseline {auditedCard.grant_within_180?.baseline_sector_state?.auc}</td>
                  <td className="py-2.5 font-semibold">{t("Historical state+sector rate", "ऐतिहासिक राज्य+क्षेत्र दर")}</td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-3 font-medium">{t("Approved within 365 days", "365 दिनों में स्वीकृति")}</td>
                  <td className="py-2.5 pr-3">Model AUC {auditedCard.grant_within_365?.test?.auc} vs baseline {auditedCard.grant_within_365?.baseline_sector_state?.auc}</td>
                  <td className="py-2.5 font-semibold">{t("Historical state+sector rate", "ऐतिहासिक राज्य+क्षेत्र दर")}</td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-3 font-medium">{t("Rejection or return risk", "अस्वीकृति / वापसी जोखिम")}</td>
                  <td className="py-2.5 pr-3">AUC {auditedCard.rejection_risk?.test?.auc} vs baseline {auditedCard.rejection_risk?.baseline_sector_state?.auc} (MP: {auditedCard.rejection_risk?.madhya_pradesh?.auc})</td>
                  <td className="py-2.5 font-semibold text-emerald-700 dark:text-emerald-300">{t("Audited model (review flag)", "मॉडल (समीक्षा ध्वज)")}</td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-3 font-medium">{t("Sector from description", "विवरण से क्षेत्र सुझाव")}</td>
                  <td className="py-2.5 pr-3">Accuracy {auditedCard.sector_tagger?.accuracy} (majority {auditedCard.sector_tagger?.majority_class_accuracy}), macro-F1 {auditedCard.sector_tagger?.macro_f1}</td>
                  <td className="py-2.5 font-semibold text-emerald-700 dark:text-emerald-300">{t("Text classifier (suggestion)", "टेक्स्ट मॉडल (सुझाव)")}</td>
                </tr>
              </tbody>
            </table>
          </section>
        </div>
      )}

      {/* TAB 2: ANOMALY DETECTOR */}
      {tab === "anomaly" && anomalyCard && (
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
      )}

      {/* TAB 3: INDORE CLIMATE */}
      {tab === "climate" && climateCard && (
        <div className="space-y-5">
          <section className="rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-xs dark:border-emerald-900/70 dark:bg-[#152019]">
            <div className="font-bold text-emerald-900 dark:text-emerald-200">
              {t("NOAA ENSO/ONI + Open-Meteo ERA5 (1991–2025, 12,784 real daily rows)", "NOAA ENSO/ONI + Open-Meteo ERA5 (1991–2025)")}
            </div>
            <p className="mt-1">
              {t(
                `Unseen 2019–2025 test years: Water Balance MAE ${climateCard.metrics.water_balance_next_month.enso_ridge_mae_mm} mm vs climatology ${climateCard.metrics.water_balance_next_month.climatology_mae_mm} mm (R² ${climateCard.metrics.water_balance_next_month.enso_ridge_r2}). Rainfall MAE ${climateCard.metrics.rainfall_next_month.enso_ridge_mae_mm} mm vs climatology ${climateCard.metrics.rainfall_next_month.climatology_mae_mm} mm.`,
                `2019–2025 टेस्ट वर्ष: जल संतुलन MAE ${climateCard.metrics.water_balance_next_month.enso_ridge_mae_mm} mm बनाम बेसलाइन ${climateCard.metrics.water_balance_next_month.climatology_mae_mm} mm।`
              )}
            </p>
          </section>
          <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-bold">{t("Indore Monthly Rainfall vs Evapotranspiration (1991–2025 Normals)", "इंदौर मासिक वर्षा बनाम वाष्पीकरण")}</h2>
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

      {/* TAB 4: RETRAINED LEAK-FREE DIAGNOSTICS */}
      {tab === "diagnostics" && (
        <div className="grid gap-4 md:grid-cols-2">
          {coxCard && (
            <section className="rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
              <h2 className="font-bold">{t("Retrained Leak-Free CoxPH Survival", "पुनः प्रशिक्षित लीक-मुक्त CoxPH")}</h2>
              <p className="mt-1 text-slate-500">Version: {coxCard.version} • n_total={coxCard.n_total?.toLocaleString()}</p>
              <ul className="mt-2 space-y-1">
                <li>C-index: <b>{coxCard.metrics?.cox_c_index}</b> (State-KM: {coxCard.metrics?.state_km_c_index}, Global KM: 0.5000)</li>
                <li>180d abs error: <b>{(coxCard.metrics?.calibration?.[0]?.abs_calibration_error * 100).toFixed(2)}%</b></li>
                <li>365d abs error: <b>{(coxCard.metrics?.calibration?.[1]?.abs_calibration_error * 100).toFixed(2)}%</b></li>
              </ul>
            </section>
          )}
          {outcomeCard && (
            <section className="rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
              <h2 className="font-bold">{t("Retrained Leak-Free Rejection Screening", "पुनः प्रशिक्षित लीक-मुक्त अस्वीकृति मॉडल")}</h2>
              <p className="mt-1 text-slate-500">Version: {outcomeCard.version} • n_total={outcomeCard.n_total?.toLocaleString()}</p>
              <ul className="mt-2 space-y-1">
                <li>Log-loss: <b>{outcomeCard.metrics?.log_loss_model}</b> vs constant {outcomeCard.metrics?.log_loss_constant_baseline}</li>
                <li>Rejected PR-AUC: <b>{outcomeCard.metrics?.per_class?.rejected?.pr_auc}</b> ({outcomeCard.metrics?.per_class?.rejected?.pr_auc_lift_vs_random}× lift)</li>
                <li>Brier: <b>{outcomeCard.metrics?.per_class?.rejected?.brier}</b> vs baseline {outcomeCard.metrics?.per_class?.rejected?.brier_baseline}</li>
              </ul>
            </section>
          )}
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
            <b>Dispute Hazard Index (DHI, Eq. 3.2)</b> — {t("Rule-based formula (no labelled Indore court-case outcomes).", "नियम-आधारित सूत्र (लेबल किए गए कोर्ट मामलों के बिना)।")}
          </div>
          <div className="rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            <b>Agricultural Diversion Probability (Eq. 3.1)</b> — {t("Rule-based formula (no labelled diversion outcomes).", "नियम-आधारित सूत्र।")}
          </div>
        </div>
      </section>
    </div>
  );
}

export default function ModelsPage() {
  return <AuthGuard>{(user) => <ModelsContent user={user} />}</AuthGuard>;
}
