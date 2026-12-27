"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, BookOpen, FolderKanban, HelpCircle, Map, Sliders } from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import TourModal from "@/components/TourModal";
import { API_BASE_URL } from "@/lib/api";

const LivePreviewMap = dynamic(() => import("@/components/LivePreviewMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-72 items-center justify-center rounded-xl border border-slate-200 bg-slate-100 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-900 sm:h-80">
      Loading live map preview...
    </div>
  ),
});

interface OverviewCounts {
  total_parcels: number;
  demo_parcels: number;
  real_parcels: number;
  villages: number;
  public_documents: number;
  datasets: number;
  spatial_layers_real: number;
  climate_observations_real: number;
  research_papers_real: number;
  ndvi_observations_real: number;
  elevation_metrics_real: number;
  innovation_programs: number;
  sources_synced: number;
}

export default function HomePage() {
  const { t } = useLanguage();
  const [tourOpen, setTourOpen] = useState(false);
  const [counts, setCounts] = useState<OverviewCounts | null>(null);
  const [statsError, setStatsError] = useState(false);

  useEffect(() => {
    fetch(`${API_BASE_URL}/api/v1/stats/overview`)
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error("Stats failed"))))
      .then((data: { counts?: OverviewCounts }) => {
        if (data.counts) setCounts(data.counts);
      })
      .catch(() => setStatsError(true));
  }, []);

  const features = [
    {
      icon: Map,
      title: t("Interactive Cadastral GIS", "इंटरैक्टिव भू-मानचित्र (GIS)"),
      desc: counts
        ? t(
            `${counts.total_parcels} contiguous parcels (${counts.demo_parcels} DEMO, ${counts.real_parcels} REAL) across ${counts.villages} Indore villages with ${counts.spatial_layers_real} real OpenStreetMap features.`,
            `${counts.villages} इंदौर ग्रामों में ${counts.total_parcels} भूखंड (${counts.demo_parcels} डेमो, ${counts.real_parcels} वास्तविक) और ${counts.spatial_layers_real} वास्तविक OpenStreetMap परतें।`
          )
        : t(
            "Indore District parcels with MapLibre basemaps, OpenStreetMap context layers, and PostGIS spatial queries.",
            "MapLibre मानचित्र, OpenStreetMap परतों और PostGIS स्थानिक खोज के साथ इंदौर जिले के भूखंड।"
          ),
    },
    {
      icon: Sliders,
      title: t("Policy & Survival Analytics", "नीति एवं स्वीकृति विश्लेषण"),
      desc: t(
        "Trained CoxPH survival model for environmental approval timelines alongside deterministic DHI (Eq. 3.2) and Diversion (Eq. 3.1) formulas.",
        "पर्यावरणीय स्वीकृति समय हेतु प्रशिक्षित CoxPH मॉडल तथा पारदर्शी DHI (समी. 3.2) और डायवर्जन (समी. 3.1) सूत्र।"
      ),
    },
    {
      icon: BookOpen,
      title: t("Hybrid Legal & Policy Search", "हाइब्रिड कानूनी एवं नीति खोज"),
      desc: counts
        ? t(
            `${counts.public_documents} public documents, ${counts.datasets} datasets, and ${counts.research_papers_real} synced OpenAlex papers.`,
            `${counts.public_documents} सार्वजनिक दस्तावेज़, ${counts.datasets} डेटासेट और ${counts.research_papers_real} OpenAlex शोध पत्र।`
          )
        : t(
            "Combined pgvector semantic embeddings and BM25 lexical ranking over indexed legal summaries.",
            "सूचीबद्ध कानूनी सारांशों पर pgvector और BM25 हाइब्रिड खोज।"
          ),
    },
    {
      icon: FolderKanban,
      title: t("Citizen Privacy & RBAC", "गोपनीयता एवं भूमिका नियंत्रण"),
      desc: t(
        "6 RBAC roles with maker-checker land record approval, zero public owner PII, and immutable audit logs.",
        "मेकर-चेकर भू-अभिलेख स्वीकृति, शून्य सार्वजनिक व्यक्तिगत डेटा और ऑडिट लॉग के साथ 6 भूमिकाएँ।"
      ),
    },
  ];

  return (
    <div className="space-y-7 py-2">
      <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-900 dark:border-amber-800/70 dark:bg-[#211d16] dark:text-amber-200">
        {t(
          "Academic Prototype — Not an official government record. Every dataset, chart, and parcel is explicitly labelled REAL or DEMO.",
          "शैक्षणिक प्रोटोटाइप — यह आधिकारिक सरकारी रिकॉर्ड नहीं है। प्रत्येक डेटासेट, चार्ट और भूखंड को स्पष्ट रूप से REAL या DEMO लेबल किया गया है।"
        )}
      </div>

      <section className="grid grid-cols-1 items-center gap-8 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs dark:border-slate-800 dark:bg-slate-900 lg:grid-cols-2 lg:p-8">
        <div className="space-y-4">
          <span className="inline-block rounded-md border border-neutral-300 bg-neutral-100 px-3 py-1 text-xs font-semibold text-neutral-800 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200">
            {t("Indore District • Land Governance Decision Support System", "इंदौर जिला • भूमि शासन निर्णय समर्थन प्रणाली")}
          </span>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-4xl">
            {t("National Digital Platform for Land Governance", "राष्ट्रीय डिजिटल भूमि शासन पोर्टल")}
          </h1>
          <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
            {t(
              "A unified portal combining Indore District cadastral maps, real Sentinel-2 NDVI observations, SRTM elevation, PARIVESH environmental clearances, and role-protected land governance analytics.",
              "इंदौर जिले के भू-मानचित्र, वास्तविक Sentinel-2 NDVI डेटा, SRTM ऊँचाई, PARIVESH पर्यावरणीय स्वीकृतियाँ और गोपनीयता-सुरक्षित विश्लेषण को जोड़ने वाला एकीकृत पोर्टल।"
            )}
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/public/map"
              className="inline-flex items-center gap-2 rounded-lg bg-neutral-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-neutral-800 dark:bg-neutral-100 dark:text-neutral-950 dark:hover:bg-neutral-200"
            >
              {t("Know Your Land", "अपनी भूमि जानें")} <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/login"
              className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              {t("Official Sign In", "अधिकारी लॉगिन")}
            </Link>
            <button
              type="button"
              onClick={() => setTourOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              <HelpCircle className="h-4 w-4" /> {t("Guided Tour", "मार्गदर्शिका")}
            </button>
          </div>
        </div>

        <LivePreviewMap />
      </section>

      {/* Live Database Counts Strip */}
      <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {[
          { label: t("Parcels", "भूखंड"), value: counts ? counts.total_parcels : statsError ? "—" : "...", badge: counts && counts.real_parcels > 0 ? "MIXED" : "DEMO" },
          { label: t("OSM Features", "OSM परतें"), value: counts ? counts.spatial_layers_real : statsError ? "—" : "...", badge: "REAL" },
          { label: t("Climate Obs.", "जलवायु डेटा"), value: counts ? counts.climate_observations_real : statsError ? "—" : "...", badge: "REAL" },
          { label: t("NDVI Villages", "NDVI ग्राम"), value: counts ? counts.ndvi_observations_real : statsError ? "—" : "...", badge: "REAL" },
          { label: t("SRTM Samples", "SRTM ऊँचाई"), value: counts ? counts.elevation_metrics_real : statsError ? "—" : "...", badge: "REAL" },
          { label: t("Synced Sources", "सिंक स्रोत"), value: counts ? counts.sources_synced : statsError ? "—" : "...", badge: "LIVE" },
        ].map((kpi) => (
          <div
            key={kpi.label}
            className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-xs dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                {kpi.label}
              </span>
              <span
                className={`rounded px-1.5 py-0.5 text-[9px] font-bold ${
                  kpi.badge === "DEMO"
                    ? "bg-amber-100 text-amber-800 dark:bg-[#211d16] dark:text-amber-300"
                    : "bg-emerald-100 text-emerald-800 dark:bg-[#152019] dark:text-emerald-300"
                }`}
              >
                {kpi.badge}
              </span>
            </div>
            <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">
              {kpi.value}
            </div>
          </div>
        ))}
      </section>

      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {features.map((f) => {
          const Icon = f.icon;
          return (
            <div
              key={f.title}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-neutral-100 text-neutral-800 dark:bg-neutral-800 dark:text-neutral-200">
                <Icon className="h-5 w-5" />
              </div>
              <h2 className="mt-3 text-sm font-semibold text-slate-900 dark:text-white">
                {f.title}
              </h2>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                {f.desc}
              </p>
            </div>
          );
        })}
      </section>

      <TourModal open={tourOpen} onClose={() => setTourOpen(false)} />
    </div>
  );
}
