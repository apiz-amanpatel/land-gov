"use client";

import { useEffect, useState } from "react";
import { Calculator, Info } from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import CertifiedCopyNotice from "@/components/CertifiedCopyNotice";
import { API_BASE_URL } from "@/lib/api";

interface RateItem {
  rate_id: string;
  village: string;
  land_use: string;
  rate_per_sqm_inr: number;
  stamp_duty_pct: number;
  registration_fee_pct: number;
  effective_date: string;
  source: string;
  badge: "REAL" | "DEMO";
}

interface CalcResult {
  available: boolean;
  message?: string;
  badge?: string;
  source?: string;
  effective_date?: string;
  guideline_value_inr?: number;
  stamp_duty_pct?: number;
  stamp_duty_inr?: number;
  registration_fee_pct?: number;
  registration_fee_inr?: number;
  total_estimated_inr?: number;
  formula?: string;
}

export default function PublicCalculatorPage() {
  const { t } = useLanguage();
  const [rates, setRates] = useState<RateItem[]>([]);
  const [village, setVillage] = useState("Rau");
  const [landUse, setLandUse] = useState("AGRICULTURAL");
  const [areaSqm, setAreaSqm] = useState(1000);
  const [result, setResult] = useState<CalcResult | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetch(`${API_BASE_URL}/api/v1/public/rates`)
      .then((r) => (r.ok ? r.json() : { rates: [] }))
      .then((d: { rates?: RateItem[] }) => setRates(d.rates || []))
      .catch(() => setRates([]));
  }, []);

  const handleCalculate = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/public/calculator`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ village, land_use: landUse, area_sqm: Number(areaSqm) }),
      });
      setResult((await res.json()) as CalcResult);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <CertifiedCopyNotice />
      <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200">
        {t(
          "Rates currently labelled DEMO are indicative placeholder schedules for academic testing — NOT official MP IGR rates. Missing villages are never invented. Replace with official uploads via POST /api/v1/public/rates.",
          "वर्तमान में DEMO लेबल वाली दरें केवल शैक्षणिक परीक्षण के लिए सांकेतिक हैं — ये आधिकारिक MP IGR दरें नहीं हैं। अनुपलब्ध ग्रामों की दरें कभी बनाई नहीं जातीं।"
        )}
      </div>

      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
          <Calculator className="h-6 w-6 text-blue-600 dark:text-blue-400" />
          {t("Guideline Value & Stamp Duty Calculator", "गाइडलाइन मूल्य एवं स्टाम्प शुल्क कैलकुलेटर")}
        </h1>
      </div>

      <form
        onSubmit={handleCalculate}
        className="grid grid-cols-1 gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900 sm:grid-cols-4"
      >
        <label className="text-xs font-medium">
          {t("Village", "ग्राम")}
          <input
            type="text"
            required
            value={village}
            onChange={(e) => setVillage(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          />
        </label>
        <label className="text-xs font-medium">
          {t("Land Use", "भूमि उपयोग")}
          <select
            value={landUse}
            onChange={(e) => setLandUse(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          >
            <option value="AGRICULTURAL">AGRICULTURAL</option>
            <option value="RESIDENTIAL">RESIDENTIAL</option>
            <option value="COMMERCIAL">COMMERCIAL</option>
            <option value="PERI_URBAN">PERI_URBAN</option>
          </select>
        </label>
        <label className="text-xs font-medium">
          {t("Area (sq.m)", "क्षेत्रफल (वर्ग मी.)")}
          <input
            type="number"
            min={1}
            required
            value={areaSqm}
            onChange={(e) => setAreaSqm(Number(e.target.value))}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          />
        </label>
        <div className="flex items-end">
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? "..." : t("Calculate", "गणना करें")}
          </button>
        </div>
      </form>

      {result && !result.available && (
        <div className="flex items-start gap-2 rounded-xl border border-slate-300 bg-slate-50 p-4 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
          <span>{result.message}</span>
        </div>
      )}

      {result && result.available && (
        <div
          className={`space-y-3 rounded-xl border bg-white p-5 dark:bg-slate-900 ${
            result.badge === "REAL"
              ? "border-emerald-300 dark:border-emerald-900"
              : "border-amber-300 dark:border-amber-800"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold">
              Source: {result.source} ({result.effective_date})
            </span>
            <span
              className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                result.badge === "REAL"
                  ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                  : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
              }`}
            >
              {result.badge === "REAL" ? "REAL OFFICIAL RATE" : "DEMO RATE (INDICATIVE)"}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
            <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800">
              <div className="text-slate-500">{t("Guideline Value", "गाइडलाइन मूल्य")}</div>
              <div className="mt-1 text-base font-bold">₹{result.guideline_value_inr?.toLocaleString("en-IN")}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800">
              <div className="text-slate-500">{t("Stamp Duty", "स्टाम्प शुल्क")} ({result.stamp_duty_pct}%)</div>
              <div className="mt-1 text-base font-bold">₹{result.stamp_duty_inr?.toLocaleString("en-IN")}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800">
              <div className="text-slate-500">{t("Registration", "पंजीयन शुल्क")} ({result.registration_fee_pct}%)</div>
              <div className="mt-1 text-base font-bold">₹{result.registration_fee_inr?.toLocaleString("en-IN")}</div>
            </div>
            <div className="rounded-lg bg-blue-50 p-3 dark:bg-blue-950/50">
              <div className="text-blue-700 dark:text-blue-300">{t("Total Estimate", "कुल अनुमान")}</div>
              <div className="mt-1 text-base font-bold">₹{result.total_estimated_inr?.toLocaleString("en-IN")}</div>
            </div>
          </div>
          <p className="text-[11px] text-slate-500">Formula: <code>{result.formula}</code></p>
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-2 text-sm font-bold">{t("Uploaded Published Rate Schedules", "अपलोड की गई प्रकाशित दरें")}</h2>
        {rates.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {t(
              "No official published guideline rates have been uploaded yet. Authorized officials can upload rates via POST /api/v1/public/rates.",
              "अभी तक कोई आधिकारिक प्रकाशित गाइडलाइन दर अपलोड नहीं की गई है।"
            )}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-3">Village</th>
                  <th className="py-2 pr-3">Land Use</th>
                  <th className="py-2 pr-3">Rate (₹/sq.m)</th>
                  <th className="py-2 pr-3">Effective</th>
                  <th className="py-2 pr-3">Source</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {rates.map((r) => (
                  <tr key={r.rate_id}>
                    <td className="py-2 pr-3 font-medium">{r.village}</td>
                    <td className="py-2 pr-3">{r.land_use}</td>
                    <td className="py-2 pr-3">₹{r.rate_per_sqm_inr.toLocaleString("en-IN")}</td>
                    <td className="py-2 pr-3">{r.effective_date}</td>
                    <td className="py-2 pr-3">{r.source}</td>
                    <td className="py-2">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          r.badge === "REAL"
                            ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                            : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                        }`}
                      >
                        {r.badge === "REAL" ? "REAL" : "DEMO"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
