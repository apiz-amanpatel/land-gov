"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowLeft, CheckCircle2, ShieldAlert } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";

type Result = {
  sector: string;
  suggested_sector: string;
  rejection_risk: number;
  average_rejection_rate: number;
  review_flag: boolean;
  note: string;
  approval_within_days: Record<string, { rate: number; past_cases: number; basis: string }>;
};

const box =
  "rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900";
const input =
  "mt-1 w-full rounded-lg border border-slate-300 bg-white p-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100";
const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

function ProposalCheckContent() {
  const { t } = useLanguage();
  const [form, setForm] = useState({
    description: "Ordinary sand mining",
    authority: "SIA",
    proposal_type: "New",
    land_ha: 2,
    cost_lakhs: 50,
    forest_ha: 0,
    violation: false,
    litigation: false,
  });
  const [result, setResult] = useState<Result | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function run() {
    setError("");
    setLoading(true);
    try {
      setResult(
        await apiFetch<Result>("/api/v1/models/audited/assess", {
          method: "POST",
          body: JSON.stringify({ ...form, month: new Date().getMonth() + 1 }),
        })
      );
    } catch (e) {
      setResult(null);
      setError(e instanceof Error ? e.message : "Request failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5 p-2 text-slate-900 dark:text-slate-100">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold">
            <CheckCircle2 className="h-6 w-6 text-emerald-700 dark:text-emerald-400" />
            {t(
              "Clearance Proposal Check (Madhya Pradesh)",
              "पर्यावरणीय प्रस्ताव जाँच (मध्य प्रदेश)"
            )}
          </h1>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            {t(
              "Audited leak-free models trained on 157,067 public PARIVESH records (ODbL 1.0). Uses ONLY filing-time fields.",
              "157,067 सार्वजनिक PARIVESH रिकॉर्ड पर प्रशिक्षित लीक-मुक्त मॉडल। केवल आवेदन के समय उपलब्ध जानकारी उपयोग।"
            )}
          </p>
        </div>
        <Link
          href="/models"
          className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> {t("All Models", "सभी मॉडल")}
        </Link>
      </div>

      <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2 text-xs text-amber-900 dark:border-amber-800/70 dark:bg-[#211d16] dark:text-amber-200">
        {t(
          "Approval times serve the historical state+sector rate (which beat ML on purged holdout: 0.764 vs 0.757 at 180d, 0.782 vs 0.748 at 365d). Rejection risk serves the audited text+tabular model (AUC 0.790 all-India, 0.682 MP) as a review flag only.",
          "स्वीकृति समय के लिए ऐतिहासिक राज्य+क्षेत्र दर दिखाई जाती है (ML से बेहतर)। अस्वीकृति जोखिम के लिए ऑडिटेड मॉडल केवल समीक्षा ध्वज के रूप में उपयोग होता है।"
        )}
      </div>

      <div className={`${box} grid gap-3 text-xs sm:grid-cols-2`}>
        <label className="sm:col-span-2">
          {t("Project description", "परियोजना विवरण")}
          <input
            className={input}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </label>
        <label>
          {t("Authority", "प्राधिकरण")}
          <select
            className={input}
            value={form.authority}
            onChange={(e) => setForm({ ...form, authority: e.target.value })}
          >
            <option value="SIA">State (SIA)</option>
            <option value="IA">Central (IA)</option>
            <option value="FP">Forest (FP)</option>
          </select>
        </label>
        <label>
          {t("Proposal type", "प्रस्ताव प्रकार")}
          <select
            className={input}
            value={form.proposal_type}
            onChange={(e) => setForm({ ...form, proposal_type: e.target.value })}
          >
            <option value="New">New</option>
            <option value="Expansion">Expansion</option>
            <option value="Amendment">Amendment</option>
          </select>
        </label>
        <label>
          {t("Land (ha)", "भूमि (हेक्टेयर)")}
          <input
            type="number"
            min={0}
            step="0.1"
            className={input}
            value={form.land_ha}
            onChange={(e) => setForm({ ...form, land_ha: Number(e.target.value) })}
          />
        </label>
        <label>
          {t("Cost (lakh ₹)", "लागत (लाख ₹)")}
          <input
            type="number"
            min={0}
            className={input}
            value={form.cost_lakhs}
            onChange={(e) => setForm({ ...form, cost_lakhs: Number(e.target.value) })}
          />
        </label>
        <label>
          {t("Forest land (ha)", "वन भूमि (हेक्टेयर)")}
          <input
            type="number"
            min={0}
            step="0.1"
            className={input}
            value={form.forest_ha}
            onChange={(e) => setForm({ ...form, forest_ha: Number(e.target.value) })}
          />
        </label>
        <div className="flex flex-wrap items-center gap-4 self-end pb-1">
          <label className="inline-flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={form.violation}
              onChange={(e) => setForm({ ...form, violation: e.target.checked })}
            />
            {t("Violation", "उल्लंघन")}
          </label>
          <label className="inline-flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={form.litigation}
              onChange={(e) => setForm({ ...form, litigation: e.target.checked })}
            />
            {t("Litigation", "वाद")}
          </label>
        </div>
        <button
          type="button"
          disabled={loading}
          onClick={run}
          className="rounded-lg bg-neutral-900 px-4 py-2.5 text-xs font-semibold text-white hover:bg-neutral-800 disabled:opacity-50 dark:bg-neutral-100 dark:text-neutral-950 sm:col-span-2"
        >
          {loading ? t("Checking...", "जाँच हो रही है...") : t("Check proposal", "प्रस्ताव जाँचें")}
        </button>
      </div>

      {error && (
        <p role="alert" className="text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      {result && (
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-3">
            {Object.entries(result.approval_within_days).map(([days, a]) => (
              <div key={days} className={box}>
                <div className="text-xs text-slate-500">
                  {t(`Approved within ${days} days (past rate)`, `${days} दिनों में स्वीकृति (पिछली दर)`)}
                </div>
                <div className="mt-1 text-2xl font-bold">{pct(a.rate)}</div>
                <div className="mt-0.5 text-[11px] text-slate-500">
                  {a.past_cases} {t("cases", "प्रकरण")}, {a.basis}
                </div>
              </div>
            ))}
            <div className={box}>
              <div className="flex items-center gap-1 text-xs text-slate-500">
                <ShieldAlert className="h-3.5 w-3.5" />
                {t("Rejection / return risk (model)", "अस्वीकृति / वापसी जोखिम")}
              </div>
              <div className={`mt-1 text-2xl font-bold ${result.review_flag ? "text-red-600 dark:text-red-400" : ""}`}>
                {pct(result.rejection_risk)}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">
                {t("Average", "औसत")} {pct(result.average_rejection_rate)}.{" "}
                {result.review_flag ? t("Flag for review.", "समीक्षा हेतु चिह्नित।") : t("No flag.", "कोई ध्वज नहीं।")}
              </div>
            </div>
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            <b>{t("Sector used:", "उपयोग किया गया क्षेत्र:")}</b> {result.sector} ({t("suggested:", "सुझाव:")} {result.suggested_sector}). {result.note}
          </p>
        </div>
      )}
    </div>
  );
}

export default function ProposalCheck() {
  return <AuthGuard>{() => <ProposalCheckContent />}</AuthGuard>;
}
