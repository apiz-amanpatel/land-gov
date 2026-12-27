"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Bell,
  ExternalLink,
  FileText,
  MapPin,
  Satellite,
  Search,
  ShieldAlert,
} from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import CertifiedCopyNotice from "@/components/CertifiedCopyNotice";
import { API_BASE_URL } from "@/lib/api";
import type { ParcelFeature, ParcelFeatureCollection } from "@/lib/types";

const ParcelMap = dynamic(() => import("@/components/ParcelMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-80 items-center justify-center rounded-xl border border-slate-200 bg-slate-100 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-900">
      Loading Indore public map...
    </div>
  ),
});

interface KnowYourLandData {
  notice: string;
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
    area_sqm: number;
    building_share_2023?: number | null;
    pressure?: number | null;
    cadastral_verified: boolean;
    verification_status: string;
    data_source: string;
    badge: "REAL" | "DEMO";
  };
  geometry?: ParcelFeature["geometry"];
  disputes: { cases_masked: boolean; mask_reason: string };
  elevation_and_climate: {
    elevation_m: number | null;
    flood_risk_band: string | null;
    latest_climate: {
      observed_date: string;
      temp_max_c: number | null;
      temp_min_c: number | null;
      precipitation_mm: number | null;
      source: string;
      badge: string;
    } | null;
  };
  ndvi_latest: {
    scene_id: string;
    image_date: string;
    cloud_cover_pct: number | null;
    ndvi_mean: number;
    pixel_count: number;
    badge: string;
  } | null;
  nearby_infrastructure: { layer_type: string; name: string; distance_m: number; badge: string }[];
  nearby_projects: { title: string; status: string; distance_m: number; badge: string }[];
  plain_language: { en: string; hi: string };
  official_links: { mp_bhulekh: string; ecourts: string; igrmp: string };
}

export default function PublicMapPage() {
  const { lang, t } = useLanguage();
  const [fc, setFc] = useState<ParcelFeatureCollection | null>(null);
  const [village, setVillage] = useState("Rau");
  const [khasra, setKhasra] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [focusFeature, setFocusFeature] = useState<ParcelFeature | null>(null);
  const [dossier, setDossier] = useState<KnowYourLandData | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingDossier, setLoadingDossier] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadParcels = async (v?: string, k?: string) => {
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({ limit: "300" });
    if (v?.trim()) qs.set("village", v.trim());
    if (k?.trim()) qs.set("khasra", k.trim());
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/public/parcels?${qs.toString()}`);
      if (!res.ok) throw new Error(`Failed (${res.status})`);
      const data = (await res.json()) as ParcelFeatureCollection;
      setFc(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load parcels");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const qVillage = sp.get("village") || "Rau";
    const qKhasra = sp.get("khasra") || "";
    const qUlpin = sp.get("ulpin") || "";
    setVillage(qVillage);
    setKhasra(qKhasra);
    loadParcels(qVillage, qKhasra);
    if (qUlpin || qKhasra) {
      lookupParcel({ ulpin: qUlpin || undefined, village: qVillage, khasra: qKhasra || undefined });
    }
  }, []);

  const lookupParcel = async (params: { ulpin?: string; village?: string; khasra?: string }) => {
    setLoadingDossier(true);
    setError(null);
    const qs = new URLSearchParams();
    if (params.ulpin) qs.set("ulpin", params.ulpin);
    if (params.village) qs.set("village", params.village);
    if (params.khasra) qs.set("khasra", params.khasra);
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/public/know-your-land?${qs.toString()}`);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "Parcel not found");
      }
      const data = (await res.json()) as KnowYourLandData;
      setDossier(data);
      if (data.parcel.ulpin) setSelected([data.parcel.ulpin]);
      if (data.geometry) {
        const feat: ParcelFeature = {
          type: "Feature",
          geometry: data.geometry,
          properties: {
            ulpin: data.parcel.ulpin,
            village: data.parcel.village,
            khasra_number: data.parcel.khasra_number,
            survey_number: data.parcel.khasra_number,
            district: "Indore",
            state_code: "MP",
            land_use: data.parcel.land_use,
            area_hectares: data.parcel.area_hectares,
            owner_count: 0,
            cadastral_verified: data.parcel.cadastral_verified,
            is_demo: data.parcel.badge === "DEMO",
            badge: data.parcel.badge,
          },
        };
        setFocusFeature(feat);
        setFc((prev) => {
          if (!prev) return { type: "FeatureCollection", features: [feat] };
          const exists = prev.features.some((f) => f.properties.ulpin === feat.properties.ulpin);
          return exists ? prev : { ...prev, features: [...prev.features, feat] };
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lookup failed");
    } finally {
      setLoadingDossier(false);
    }
  };

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    loadParcels(village, khasra);
    if (village.trim() || khasra.trim()) {
      lookupParcel({ village, khasra });
    }
  };

  return (
    <div className="space-y-5">
      <CertifiedCopyNotice />
      <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200">
        {t(
          "Academic prototype — not an official record. Owner names and personal data are never shown publicly.",
          "शैक्षणिक प्रोटोटाइप — यह आधिकारिक रिकॉर्ड नहीं है। मालिक के नाम और व्यक्तिगत डेटा सार्वजनिक रूप से नहीं दिखाए जाते।"
        )}
      </div>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
            <MapPin className="h-6 w-6 text-neutral-800 dark:text-neutral-200" />
            {t("Know Your Land (Indore)", "अपनी भूमि जानें (इंदौर)")}
          </h1>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            {t(
              "Search by village and khasra number or click any parcel on the map.",
              "ग्राम और खसरा संख्या से खोजें या मानचित्र पर किसी भी भूखंड पर क्लिक करें।"
            )}
          </p>
        </div>

        <form onSubmit={handleSearch} className="flex w-full flex-wrap gap-2 sm:w-auto">
          <input
            type="text"
            value={village}
            onChange={(e) => setVillage(e.target.value)}
            placeholder={t("Village (e.g. Rau)", "ग्राम (जैसे Rau)")}
            className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 sm:w-44"
          />
          <input
            type="text"
            value={khasra}
            onChange={(e) => setKhasra(e.target.value)}
            placeholder={t("Khasra (e.g. 101/1)", "खसरा (जैसे 101/1)")}
            className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 sm:w-36"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-lg bg-neutral-900 px-4 py-2 text-xs font-semibold text-white hover:bg-neutral-800 dark:bg-neutral-100 dark:text-neutral-950"
          >
            <Search className="h-3.5 w-3.5" /> {t("Search", "खोजें")}
          </button>
        </form>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <div className="h-[460px] overflow-hidden rounded-xl border border-slate-200 dark:border-slate-800 lg:col-span-2">
          {loading && !fc ? (
            <div className="flex h-full items-center justify-center bg-slate-100 text-xs text-slate-500 dark:bg-slate-900">
              {t("Loading parcels...", "भूखंड लोड हो रहे हैं...")}
            </div>
          ) : (
            <ParcelMap
              data={fc}
              colorMetric="land_use"
              layerOpacity={0.28}
              selectedUlpins={selected}
              focusFeature={focusFeature}
              onToggleSelect={(u) => lookupParcel({ ulpin: u })}
              onInspect={(feat: ParcelFeature) =>
                lookupParcel({
                  ulpin: feat.properties.ulpin || undefined,
                  village: feat.properties.village,
                  khasra: feat.properties.khasra_number || feat.properties.survey_number,
                })
              }
            />
          )}
        </div>

        {/* Know Your Land Details Panel */}
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
          {loadingDossier ? (
            <div className="space-y-2 py-8">
              <div className="h-5 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
              <div className="h-16 animate-pulse rounded bg-slate-100 dark:bg-slate-800/70" />
            </div>
          ) : !dossier ? (
            <div className="py-10 text-center text-xs text-slate-500 dark:text-slate-400">
              {t(
                "Click a parcel on the map or search by village + khasra to view its land summary, climate risk, satellite NDVI, and nearby projects.",
                "भूखंड का विवरण, जलवायु जोखिम, उपग्रह NDVI और निकटवर्ती परियोजनाएं देखने के लिए मानचित्र पर क्लिक करें या खोजें।"
              )}
            </div>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold text-slate-900 dark:text-white">
                    {dossier.parcel.village} — {t("Khasra", "खसरा")} {dossier.parcel.khasra_number}
                  </h2>
                  <p className="font-mono text-[11px] text-slate-500">
                    ULPIN: {dossier.parcel.ulpin || t("Unknown", "अज्ञात")}
                  </p>
                </div>
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                    dossier.parcel.badge === "REAL"
                      ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                      : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                  }`}
                >
                  {dossier.parcel.badge}
                </span>
              </div>

              <div className="rounded-lg border border-blue-200 bg-blue-50/70 p-3 leading-relaxed text-slate-800 dark:border-blue-900 dark:bg-blue-950/40 dark:text-slate-100">
                {lang === "hi" ? dossier.plain_language.hi : dossier.plain_language.en}
              </div>

              <dl className="grid grid-cols-2 gap-2 text-[11px]">
                <div className="rounded border border-slate-100 p-2 dark:border-slate-800">
                  <dt className="text-slate-500">{t("Area", "क्षेत्रफल")}</dt>
                  <dd className="font-semibold">
                    {dossier.parcel.area_hectares.toFixed(4)} ha ({dossier.parcel.area_sqm.toLocaleString()} m²)
                  </dd>
                </div>
                <div className="rounded border border-slate-100 p-2 dark:border-slate-800">
                  <dt className="text-slate-500">{t("Land Use", "भूमि उपयोग")}</dt>
                  <dd className="font-semibold">
                    {dossier.parcel.land_cover_label || dossier.parcel.land_use}
                  </dd>
                </div>
                {dossier.parcel.tehsil && (
                  <div className="rounded border border-slate-100 p-2 dark:border-slate-800">
                    <dt className="text-slate-500">{t("Tehsil", "तहसील")}</dt>
                    <dd className="font-semibold">{dossier.parcel.tehsil}</dd>
                  </div>
                )}
                {dossier.parcel.building_share_2023 !== undefined &&
                  dossier.parcel.building_share_2023 !== null && (
                    <div className="rounded border border-slate-100 p-2 dark:border-slate-800">
                      <dt className="text-slate-500">{t("Buildings (2023)", "भवन (2023)")}</dt>
                      <dd className="font-semibold">
                        {(dossier.parcel.building_share_2023 * 100).toFixed(1)}%
                      </dd>
                    </div>
                  )}
                {dossier.parcel.pressure !== undefined &&
                  dossier.parcel.pressure !== null && (
                    <div className="col-span-2 rounded border border-slate-100 p-2 dark:border-slate-800">
                      <dt className="text-slate-500">
                        {t("Building Pressure Score (not legal diversion)", "भवन दबाव स्कोर (कानूनी डायवर्जन नहीं)")}
                      </dt>
                      <dd className="font-semibold">
                        {(dossier.parcel.pressure * 100).toFixed(1)} / 100
                      </dd>
                    </div>
                  )}
                <div className="rounded border border-slate-100 p-2 dark:border-slate-800">
                  <dt className="text-slate-500">{t("Elevation / Flood", "ऊँचाई / बाढ़ जोखिम")}</dt>
                  <dd className="font-semibold">
                    {dossier.elevation_and_climate.elevation_m !== null
                      ? `${dossier.elevation_and_climate.elevation_m.toFixed(1)} m (${dossier.elevation_and_climate.flood_risk_band})`
                      : t("Not sampled", "उपलब्ध नहीं")}
                  </dd>
                </div>
                <div className="rounded border border-slate-100 p-2 dark:border-slate-800">
                  <dt className="text-slate-500">{t("Court Cases", "न्यायालय प्रकरण")}</dt>
                  <dd className="font-semibold text-amber-700 dark:text-amber-300">
                    {dossier.disputes.mask_reason}
                  </dd>
                </div>
              </dl>

              {dossier.ndvi_latest && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-2.5 text-[11px] dark:border-emerald-900 dark:bg-emerald-950/30">
                  <div className="flex items-center gap-1 font-semibold text-emerald-800 dark:text-emerald-300">
                    <Satellite className="h-3.5 w-3.5" />
                    Sentinel-2 NDVI ({dossier.ndvi_latest.badge}): {dossier.ndvi_latest.ndvi_mean.toFixed(3)}
                  </div>
                  <div className="mt-0.5 text-slate-600 dark:text-slate-400">
                    {dossier.ndvi_latest.image_date} • Cloud {dossier.ndvi_latest.cloud_cover_pct?.toFixed(1) ?? "—"}% • {dossier.ndvi_latest.pixel_count.toLocaleString()} px
                  </div>
                </div>
              )}

              {dossier.nearby_infrastructure.length > 0 && (
                <div>
                  <h3 className="mb-1 font-semibold">{t("Nearby Infrastructure (OSM REAL)", "निकटवर्ती अवसंरचना (OSM REAL)")}</h3>
                  <ul className="space-y-1 text-[11px] text-slate-600 dark:text-slate-300">
                    {dossier.nearby_infrastructure.slice(0, 4).map((inf, idx) => (
                      <li key={idx} className="flex justify-between">
                        <span className="truncate">{inf.name}</span>
                        <span className="shrink-0 text-slate-400">{inf.distance_m} m</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                {dossier.parcel.badge === "REAL" && dossier.parcel.ulpin && (
                  <a
                    href={`${API_BASE_URL}/api/v1/fields/${encodeURIComponent(dossier.parcel.ulpin)}/report.pdf`}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-2.5 py-1.5 text-[11px] font-medium text-white hover:bg-emerald-800"
                  >
                    <FileText className="h-3 w-3" /> {t("PDF Report", "PDF रिपोर्ट")}
                  </a>
                )}
                <Link
                  href={`/public/grievance?village=${encodeURIComponent(dossier.parcel.village)}&khasra=${encodeURIComponent(dossier.parcel.khasra_number)}`}
                  className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1.5 text-[11px] font-medium text-white dark:bg-slate-100 dark:text-slate-900"
                >
                  <ShieldAlert className="h-3 w-3" /> {t("Affected / Grievance", "प्रभावित / शिकायत")}
                </Link>
                <Link
                  href={`/public/grievance?watch=${encodeURIComponent(dossier.parcel.ulpin || dossier.parcel.village)}`}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-[11px] font-medium dark:border-slate-700"
                >
                  <Bell className="h-3 w-3" /> {t("Watch", "अलर्ट")}
                </Link>
                <a
                  href={dossier.official_links.mp_bhulekh}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-600 hover:underline dark:text-blue-400"
                >
                  MP Bhulekh <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
