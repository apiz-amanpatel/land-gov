"use client";

import { useEffect, useState } from "react";
import {
  CloudRain,
  ExternalLink,
  FileText,
  Languages,
  Leaf,
  Scale,
  ShieldAlert,
  X,
} from "lucide-react";
import { API_BASE_URL, apiFetch, ApiError } from "@/lib/api";
import CertifiedCopyNotice from "@/components/CertifiedCopyNotice";

interface DossierResponse {
  source_table?: string;
  parcel: {
    ulpin: string;
    village: string;
    village_code?: string | null;
    tehsil?: string | null;
    khasra_number: string;
    land_use: string;
    land_cover_2016_19?: string | null;
    land_cover_label?: string | null;
    area_hectares: number;
    area_sqm?: number;
    building_share_2023?: number | null;
    pressure?: number | null;
    owner_count: number | null;
    cadastral_verified: boolean;
    verification_status: string;
    data_source: string;
    is_demo: boolean;
    badge: "REAL" | "DEMO";
    ndvi_degradation: number | null;
    dist_infra_km: number | null;
    circle_rate_var_pct: number | null;
    canal_irrigation: number | null;
  };
  disputes: {
    cases_masked: boolean;
    mask_reason: string | null;
    pending_count: number | null;
    cases: {
      case_number: string;
      status: string;
      filing_date: string | null;
      court_name: string | null;
    }[];
  };
  ndvi_history: {
    year: number;
    ndvi_mean: number;
    land_use_snapshot: string | null;
  }[];
  ndvi_latest?: {
    scene_id: string;
    image_date: string;
    cloud_cover_pct: number | null;
    ndvi_mean: number;
    pixel_count: number;
    badge: string;
  } | null;
  nearby_infrastructure?: {
    layer_type: string;
    name: string;
    distance_m: number;
    badge: string;
  }[];
  climate_recent: {
    observed_date: string;
    temp_max_c: number | null;
    temp_min_c: number | null;
    precipitation_mm: number | null;
    source: string;
    badge: "REAL" | "DEMO";
  }[];
  related_laws: {
    doc_id: string;
    title: string;
    doc_type: string;
  }[];
  official_links: {
    mp_bhulekh: string;
    ecourts: string;
  };
  evidence_trail: {
    data_sources: string[];
    retrieved_at: string;
    disclaimer: string;
  };
}

export default function ParcelDossierDrawer({
  ulpin,
  onClose,
}: {
  ulpin: string;
  onClose: () => void;
}) {
  const [dossier, setDossier] = useState<DossierResponse | null>(null);
  const [lang, setLang] = useState<"en" | "hi">("en");
  const [summary, setSummary] = useState<string | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!ulpin) {
      setDossier(null);
      setSummary(null);
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    setSummary(null);

    apiFetch<DossierResponse>(
      `/api/v1/parcels/${encodeURIComponent(ulpin)}/dossier`,
    )
      .then((res) => {
        if (!cancelled) setDossier(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof ApiError
              ? err.detail
              : "Failed to load parcel dossier",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [ulpin]);

  const loadSummary = async (selectedLang: "en" | "hi") => {
    if (!ulpin) return;
    setLang(selectedLang);
    setSummaryLoading(true);
    try {
      const res = await apiFetch<{ summary: string }>(
        `/api/v1/summaries/parcel/${encodeURIComponent(ulpin)}?lang=${selectedLang}`,
      );
      setSummary(res.summary);
    } catch (err) {
      setSummary(
        err instanceof ApiError ? err.detail : "Could not load summary",
      );
    } finally {
      setSummaryLoading(false);
    }
  };

  return (
    <div className="flex h-full flex-col bg-white text-slate-900 dark:bg-slate-900 dark:text-slate-100">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3 dark:border-slate-800">
        <div>
          <h2 className="text-sm font-bold">
            Parcel Dossier &amp; Evidence Trail
          </h2>
          <p className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
            {ulpin || "No registered ULPIN"}
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          aria-label="Close dossier"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
        <CertifiedCopyNotice compact />
        {!ulpin && (
          <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-amber-800 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-300">
            This parcel does not have a registered ULPIN yet, so the unified
            dossier endpoint cannot look it up. Assign a ULPIN during cadastral
            import or inspect it in the standard tab.
          </p>
        )}

        {loading && ulpin && (
          <div className="space-y-2">
            {[1, 2, 3].map((i) => (
              <div
                key={i}
                className="h-16 animate-pulse rounded-lg bg-slate-100 dark:bg-slate-800"
              />
            ))}
          </div>
        )}

        {error && (
          <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
            {error}
          </div>
        )}

        {dossier && (
          <>
            {/* Metadata */}
            <section className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold">
                  {dossier.parcel.village} • Khasra{" "}
                  {dossier.parcel.khasra_number}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                    dossier.parcel.badge === "REAL"
                      ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                      : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                  }`}
                >
                  {dossier.parcel.is_demo ? "DEMO BOUNDARY" : "REAL"}
                </span>
              </div>
              <dl className="mt-2 grid grid-cols-2 gap-1.5 text-[11px] text-slate-600 dark:text-slate-300">
                <div>
                  Area: <strong>{dossier.parcel.area_hectares} ha</strong>
                </div>
                <div>
                  Use: <strong>{dossier.parcel.land_use}</strong>
                </div>
                {dossier.parcel.tehsil && (
                  <div>
                    Tehsil: <strong>{dossier.parcel.tehsil}</strong>
                  </div>
                )}
                <div>
                  Owners:{" "}
                  <strong>
                    {dossier.parcel.owner_count === null
                      ? "Not stored"
                      : dossier.parcel.owner_count}
                  </strong>
                </div>
                <div>
                  Verified:{" "}
                  <strong>
                    {dossier.parcel.cadastral_verified ? "Yes" : "No"}
                  </strong>
                </div>
                {dossier.parcel.building_share_2023 !== undefined &&
                  dossier.parcel.building_share_2023 !== null && (
                    <div>
                      Buildings (2023):{" "}
                      <strong>
                        {(dossier.parcel.building_share_2023 * 100).toFixed(1)}%
                      </strong>
                    </div>
                  )}
                {dossier.parcel.pressure !== undefined &&
                  dossier.parcel.pressure !== null && (
                    <div className="col-span-2">
                      Building Pressure Score:{" "}
                      <strong>
                        {(dossier.parcel.pressure * 100).toFixed(1)} / 100
                      </strong>{" "}
                      <span className="text-[10px] text-amber-700 dark:text-amber-300">
                        (not legal diversion)
                      </span>
                    </div>
                  )}
                {dossier.parcel.land_cover_label && (
                  <div className="col-span-2">
                    Land Cover (2016-19):{" "}
                    <strong>
                      {dossier.parcel.land_cover_label} (
                      {dossier.parcel.land_cover_2016_19})
                    </strong>
                  </div>
                )}
              </dl>
              {dossier.parcel.badge === "REAL" && dossier.parcel.ulpin && (
                <a
                  href={`${API_BASE_URL}/api/v1/fields/${encodeURIComponent(dossier.parcel.ulpin)}/report.pdf`}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-2.5 inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-emerald-700 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-emerald-800"
                >
                  <FileText className="h-3.5 w-3.5" /> Download Khasra Report (PDF)
                </a>
              )}
            </section>

            {/* Nearby Infrastructure */}
            {dossier.nearby_infrastructure &&
              dossier.nearby_infrastructure.length > 0 && (
                <section className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                  <h3 className="mb-1.5 font-semibold">
                    Nearby Infrastructure (OSM REAL)
                  </h3>
                  <ul className="space-y-1 text-[11px]">
                    {dossier.nearby_infrastructure.slice(0, 6).map((inf, idx) => (
                      <li key={idx} className="flex justify-between gap-2">
                        <span className="truncate">{inf.name}</span>
                        <span className="shrink-0 font-mono text-slate-500">
                          {inf.distance_m} m
                        </span>
                      </li>
                    ))}
                  </ul>
                </section>
              )}

            {/* Plain-Language EN/HI Summary */}
            <section className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <div className="mb-2 flex items-center justify-between">
                <h3 className="flex items-center gap-1.5 font-semibold">
                  <Languages className="h-3.5 w-3.5 text-indigo-500" />
                  Plain-Language Summary
                </h3>
                <div className="flex gap-1">
                  <button
                    type="button"
                    onClick={() => loadSummary("en")}
                    className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                      lang === "en" && summary
                        ? "bg-blue-600 text-white"
                        : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200"
                    }`}
                  >
                    English
                  </button>
                  <button
                    type="button"
                    onClick={() => loadSummary("hi")}
                    className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                      lang === "hi" && summary
                        ? "bg-blue-600 text-white"
                        : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200"
                    }`}
                  >
                    हिंदी
                  </button>
                </div>
              </div>
              {summaryLoading ? (
                <p className="text-slate-500">Generating summary…</p>
              ) : summary ? (
                <p className="leading-relaxed text-slate-700 dark:text-slate-300">
                  {summary}
                </p>
              ) : (
                <p className="text-slate-500 dark:text-slate-400">
                  Choose English or हिंदी to generate a role-masked summary.
                </p>
              )}
            </section>

            {/* Court Cases (Strict Role Masking) */}
            <section className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <h3 className="mb-1.5 flex items-center gap-1.5 font-semibold">
                <Scale className="h-3.5 w-3.5 text-rose-500" /> Court Cases
              </h3>
              {dossier.disputes.cases_masked ? (
                <p className="inline-flex items-center gap-1 rounded bg-amber-50 px-2 py-1 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  {dossier.disputes.mask_reason || "hidden for your role"}
                </p>
              ) : dossier.disputes.cases.length === 0 ? (
                <p className="text-slate-500 dark:text-slate-400">
                  0 cases recorded in the current database. Verify officially on
                  eCourts / MP RCCMS.
                </p>
              ) : (
                <ul className="space-y-1.5">
                  {dossier.disputes.cases.map((c) => (
                    <li
                      key={c.case_number}
                      className="rounded bg-slate-50 p-2 dark:bg-slate-950"
                    >
                      <div className="font-mono font-semibold">
                        {c.case_number}
                      </div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400">
                        {c.status} • {c.court_name || "Court"} •{" "}
                        {c.filing_date || "Date N/A"}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* NDVI History */}
            <section className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <h3 className="mb-1.5 flex items-center gap-1.5 font-semibold">
                <Leaf className="h-3.5 w-3.5 text-emerald-500" /> NDVI History
              </h3>
              {dossier.ndvi_history.length === 0 ? (
                <p className="text-slate-500 dark:text-slate-400">
                  No NDVI observations linked yet.
                </p>
              ) : (
                <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                  {dossier.ndvi_history.map((n) => (
                    <div
                      key={n.year}
                      className="flex justify-between rounded bg-slate-50 px-2 py-1 dark:bg-slate-950"
                    >
                      <span>{n.year}</span>
                      <span className="font-mono font-semibold">
                        {n.ndvi_mean.toFixed(3)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Recent Climate */}
            <section className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <h3 className="mb-1.5 flex items-center gap-1.5 font-semibold">
                <CloudRain className="h-3.5 w-3.5 text-sky-500" /> Recent Indore
                Climate
              </h3>
              {dossier.climate_recent.length === 0 ? (
                <p className="text-slate-500 dark:text-slate-400">
                  Climate observations not synced yet.
                </p>
              ) : (
                <ul className="space-y-1 text-[11px]">
                  {dossier.climate_recent.slice(0, 5).map((cl) => (
                    <li key={cl.observed_date} className="flex justify-between">
                      <span>{cl.observed_date}</span>
                      <span className="font-mono">
                        {cl.temp_max_c ?? "—"}°C / {cl.precipitation_mm ?? "—"}{" "}
                        mm ({cl.badge})
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* Related Laws */}
            {dossier.related_laws.length > 0 && (
              <section className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                <h3 className="mb-1.5 flex items-center gap-1.5 font-semibold">
                  <FileText className="h-3.5 w-3.5 text-blue-500" /> Related
                  Laws &amp; Corpus
                </h3>
                <ul className="space-y-1 text-[11px]">
                  {dossier.related_laws.map((d) => (
                    <li key={d.doc_id}>
                      <span className="font-medium">{d.title}</span>{" "}
                      <span className="text-slate-400">({d.doc_type})</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {/* Official Government Portal Link-Outs */}
            <section className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <h3 className="mb-2 font-semibold">
                Official Verification Portals (Link-Out Only)
              </h3>
              <div className="flex flex-wrap gap-2">
                <a
                  href={dossier.official_links.mp_bhulekh}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-1 text-[11px] font-medium text-blue-600 hover:underline dark:bg-slate-800 dark:text-blue-400"
                >
                  MP Bhulekh <ExternalLink className="h-3 w-3" />
                </a>
                <a
                  href={dossier.official_links.ecourts}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-1 text-[11px] font-medium text-blue-600 hover:underline dark:bg-slate-800 dark:text-blue-400"
                >
                  eCourts <ExternalLink className="h-3 w-3" />
                </a>
                <a
                  href="https://rcms.mp.gov.in/"
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-1 text-[11px] font-medium text-blue-600 hover:underline dark:bg-slate-800 dark:text-blue-400"
                >
                  MP RCCMS <ExternalLink className="h-3 w-3" />
                </a>
                <a
                  href="https://www.mpigr.gov.in/"
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-1 text-[11px] font-medium text-blue-600 hover:underline dark:bg-slate-800 dark:text-blue-400"
                >
                  MP IGR / Sampada <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            </section>

            {/* Evidence Trail */}
            <section className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-[11px] dark:border-slate-800 dark:bg-slate-950">
              <div className="font-semibold">Evidence Trail</div>
              <p className="mt-1 text-slate-600 dark:text-slate-400">
                Sources: {dossier.evidence_trail.data_sources.join(" • ")}
              </p>
              <p className="mt-1 text-slate-500">
                Retrieved:{" "}
                {new Date(dossier.evidence_trail.retrieved_at).toLocaleString()}
              </p>
              <p className="mt-1 text-amber-700 dark:text-amber-300">
                {dossier.evidence_trail.disclaimer}
              </p>
            </section>
          </>
        )}
      </div>
    </div>
  );
}
