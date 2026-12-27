"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useState } from "react";
import { Briefcase, ExternalLink, Filter } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useLanguage } from "@/components/LanguageProvider";
import { API_BASE_URL } from "@/lib/api";

const ParcelMap = dynamic(() => import("@/components/ParcelMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-80 items-center justify-center rounded-xl border border-slate-200 bg-slate-100 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-900">
      Loading Indore project map...
    </div>
  ),
});

interface ProjectRow {
  proposal_id: string;
  proposal_number: string | null;
  project_name: string | null;
  sector: string;
  sub_district: string | null;
  district: string | null;
  land_area_ha: number | null;
  cost_lakhs: number | null;
  application_date: string | null;
  grant_date: string | null;
  status: string;
  construction_status: string;
  location_precision: string;
  proposal_url: string | null;
  snapshot_date: string;
  badge: string;
}

interface AnalyticsData {
  snapshot_date: string | null;
  attribution: string;
  licence: string;
  notice: string;
  by_status: { status: string; count: number }[];
  by_sector: { sector: string; count: number }[];
  by_year: { year: number; count: number }[];
}

function statusBadge(st: string): string {
  switch (st) {
    case "APPROVED":
      return "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300";
    case "REJECTED":
      return "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300";
    case "PENDING":
      return "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300";
    case "TOR_ONLY":
      return "bg-blue-100 text-blue-800 dark:bg-blue-950 dark:text-blue-300";
    default:
      return "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300";
  }
}

export default function ProjectsPage() {
  const { t } = useLanguage();
  const [projects, setProjects] = useState<ProjectRow[]>([]);
  const [total, setTotal] = useState(0);
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);
  const [geoFc, setGeoFc] = useState<GeoJSON.FeatureCollection | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [subDistrict, setSubDistrict] = useState("");
  const [yearFilter, setYearFilter] = useState("");
  const [loading, setLoading] = useState(true);

  const loadAll = useCallback(async () => {
    setLoading(true);
    const qs = new URLSearchParams({ district: "Indore", limit: "100" });
    if (statusFilter) qs.set("status", statusFilter);
    if (subDistrict) qs.set("sub_district", subDistrict);
    if (yearFilter) qs.set("year", yearFilter);

    const gqs = new URLSearchParams({ district: "Indore" });
    if (statusFilter) gqs.set("status", statusFilter);

    try {
      const [listRes, anRes, geoRes] = await Promise.all([
        fetch(`${API_BASE_URL}/api/v1/projects?${qs.toString()}`).then((r) => r.json()),
        fetch(`${API_BASE_URL}/api/v1/projects/analytics?district=Indore`).then((r) => r.json()),
        fetch(`${API_BASE_URL}/api/v1/projects/geojson?${gqs.toString()}`).then((r) => r.json()),
      ]);
      setProjects(listRes.projects || []);
      setTotal(listRes.total || 0);
      setAnalytics(anRes);
      setGeoFc(geoRes);
    } finally {
      setLoading(false);
    }
  }, [statusFilter, subDistrict, yearFilter]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-900 dark:border-amber-800/70 dark:bg-[#211d16] dark:text-amber-200">
        <strong>{t("Important:", "महत्वपूर्ण:")}</strong>{" "}
        {t(
          "Environmental approval (APPROVED) does NOT mean construction is ongoing or finished. Construction status stays NOT_REPORTED until a separate official progress source is uploaded.",
          "पर्यावरणीय स्वीकृति (APPROVED) का अर्थ यह नहीं है कि निर्माण कार्य शुरू या पूरा हो गया है। जब तक अलग आधिकारिक प्रगति स्रोत अपलोड नहीं किया जाता, निर्माण स्थिति NOT_REPORTED रहती है।"
        )}
      </div>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
            <Briefcase className="h-6 w-6 text-neutral-800 dark:text-neutral-200" />
            {t("Indore Environmental Approvals & Project Tracker", "इंदौर पर्यावरणीय स्वीकृति एवं परियोजना ट्रैकर")}
          </h1>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            {t("Source:", "स्रोत:")} <strong>{analytics?.attribution || "PARIVESH (MoEFCC) via planemad/india-environmental-approvals"}</strong> • {t("Licence:", "लाइसेंस:")} <strong>{analytics?.licence || "ODbL 1.0"}</strong> • {t("Snapshot:", "स्नैपशॉट:")} <strong>{analytics?.snapshot_date || "—"}</strong> • {t("Locations use District/Sub-District fields only (never company address).", "स्थान केवल जिला/तहसील फ़ील्ड से (कंपनी पते से नहीं)।")}
          </p>
        </div>
      </div>

      {/* Status KPI cards */}
      {analytics && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          {analytics.by_status.map((s) => (
            <button
              key={s.status}
              type="button"
              onClick={() => setStatusFilter(statusFilter === s.status ? "" : s.status)}
              className={`rounded-xl border p-3.5 text-left transition ${
                statusFilter === s.status
                  ? "border-blue-600 bg-blue-50 dark:bg-blue-950/40"
                  : "border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
              }`}
            >
              <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">{s.status}</div>
              <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">{s.count}</div>
            </button>
          ))}
        </div>
      )}

      {/* Charts */}
      {analytics && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-2 text-sm font-bold">{t("Indore Proposals by Application Year (REAL)", "आवेदन वर्ष अनुसार इंदौर प्रस्ताव (REAL)")}</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics.by_year}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                  <XAxis dataKey="year" fontSize={11} />
                  <YAxis fontSize={11} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#2563eb" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-2 text-sm font-bold">{t("Top Sectors in Indore (REAL)", "इंदौर के प्रमुख क्षेत्र (REAL)")}</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics.by_sector.slice(0, 6)} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                  <XAxis type="number" fontSize={11} />
                  <YAxis type="category" dataKey="sector" width={130} fontSize={10} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#0f766e" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {/* Indore Map (Sub-district centroids clearly tagged) */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-2 flex items-center justify-between text-xs">
          <span className="font-bold">{t(`Indore Proposal Locations (${geoFc?.features.length ?? 0} mapped)`, `इंदौर प्रस्ताव स्थान (${geoFc?.features.length ?? 0} मैप किए गए)`)}</span>
          <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-medium dark:bg-slate-800">
            {t("Precision: SUB_DISTRICT_CENTROID (not surveyed parcel points)", "सटीकता: तहसील केंद्रबिंदु (सर्वेक्षित खसरा बिंदु नहीं)")}
          </span>
        </div>
        <div className="h-72 overflow-hidden rounded-lg">
          <ParcelMap
            data={null}
            layersData={geoFc ? { PUBLIC_FACILITY: geoFc } : undefined}
            visibleLayers={{ PUBLIC_FACILITY: true }}
            selectedUlpins={[]}
            onToggleSelect={() => {}}
          />
        </div>
      </div>

      {/* Filters & Table */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-4 flex flex-wrap items-center gap-2 text-xs">
          <Filter className="h-4 w-4 text-slate-500" />
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800">
            <option value="">{t("All Statuses", "सभी स्थितियाँ")}</option>
            <option value="APPROVED">APPROVED</option>
            <option value="PENDING">PENDING</option>
            <option value="TOR_ONLY">TOR_ONLY</option>
            <option value="REJECTED">REJECTED</option>
            <option value="DELISTED_UNKNOWN">DELISTED_UNKNOWN</option>
          </select>
          <select value={subDistrict} onChange={(e) => setSubDistrict(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800">
            <option value="">{t("All Sub-Districts", "सभी तहसीलें")}</option>
            <option value="Indore">Indore</option>
            <option value="Depalpur">Depalpur</option>
            <option value="Mhow">Mhow</option>
            <option value="Sawer">Sawer</option>
            <option value="Hatod">Hatod</option>
          </select>
          <select value={yearFilter} onChange={(e) => setYearFilter(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800">
            <option value="">{t("All Years", "सभी वर्ष")}</option>
            {[2026, 2025, 2024, 2023, 2022].map((y) => (
              <option key={y} value={String(y)}>{y}</option>
            ))}
          </select>
          <span className="ml-auto text-slate-500">{t(`Showing ${projects.length} of ${total}`, `${total} में से ${projects.length} प्रदर्शित`)}</span>
        </div>

        {loading ? (
          <div className="h-32 animate-pulse rounded bg-slate-100 dark:bg-slate-800" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-3">{t("Proposal", "प्रस्ताव")}</th>
                  <th className="py-2 pr-3">{t("Sub-District", "तहसील")}</th>
                  <th className="py-2 pr-3">{t("Sector", "क्षेत्र")}</th>
                  <th className="py-2 pr-3">{t("Applied", "आवेदन तिथि")}</th>
                  <th className="py-2 pr-3">{t("Env. Status", "पर्यावरणीय स्थिति")}</th>
                  <th className="py-2 pr-3">{t("Construction", "निर्माण")}</th>
                  <th className="py-2">{t("Link", "लिंक")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {projects.map((p) => (
                  <tr key={p.proposal_id}>
                    <td className="py-2.5 pr-3">
                      <div className="max-w-xs truncate font-semibold text-slate-900 dark:text-slate-100">
                        {p.project_name || p.proposal_number || p.proposal_id}
                      </div>
                      <div className="text-[11px] text-slate-500">{p.proposal_number} • {p.land_area_ha ?? "—"} ha</div>
                    </td>
                    <td className="py-2.5 pr-3">{p.sub_district || "—"}</td>
                    <td className="max-w-[160px] truncate py-2.5 pr-3">{p.sector}</td>
                    <td className="py-2.5 pr-3">{p.application_date || "—"}</td>
                    <td className="py-2.5 pr-3">
                      <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${statusBadge(p.status)}`}>
                        {p.status}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 text-[11px] text-slate-500">{p.construction_status}</td>
                    <td className="py-2.5">
                      {p.proposal_url && (
                        <a href={p.proposal_url} target="_blank" rel="noreferrer" className="text-blue-600 hover:underline dark:text-blue-400">
                          <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      )}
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
