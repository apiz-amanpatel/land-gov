"use client";

import { useEffect, useState } from "react";
import { Database } from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import { API_BASE_URL } from "@/lib/api";

interface DatasetItem {
  dataset_id: string;
  name: string;
  source: string;
  format: string;
  sha256: string;
  badge: "REAL" | "DEMO";
}

export default function PublicDatasetsPage() {
  const { t } = useLanguage();
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`${API_BASE_URL}/api/v1/public/datasets`)
      .then((r) => r.json())
      .then((d: { datasets?: DatasetItem[] }) => setDatasets(d.datasets || []))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5">
      <h1 className="flex items-center gap-2 text-2xl font-bold">
        <Database className="h-6 w-6 text-blue-600 dark:text-blue-400" />
        {t("Public Open Datasets Catalog", "सार्वजनिक डेटासेट सूची")}
      </h1>
      <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        {loading ? (
          <div className="h-32 animate-pulse rounded bg-slate-100 dark:bg-slate-800" />
        ) : datasets.length === 0 ? (
          <p className="text-xs text-slate-500">{t("No datasets published yet.", "अभी कोई डेटासेट प्रकाशित नहीं है।")}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Source</th>
                  <th className="py-2 pr-3">Format</th>
                  <th className="py-2 pr-3">SHA-256</th>
                  <th className="py-2">Badge</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {datasets.map((ds) => (
                  <tr key={ds.dataset_id}>
                    <td className="py-2.5 pr-3 font-semibold">{ds.name}</td>
                    <td className="py-2.5 pr-3">{ds.source}</td>
                    <td className="py-2.5 pr-3">{ds.format}</td>
                    <td className="py-2.5 pr-3 font-mono text-[11px]">{ds.sha256.slice(0, 16)}…</td>
                    <td className="py-2.5">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          ds.badge === "REAL"
                            ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                            : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                        }`}
                      >
                        {ds.badge}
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
