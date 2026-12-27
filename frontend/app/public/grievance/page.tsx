"use client";

import { useState } from "react";
import { Bell, CheckCircle2, Search, ShieldAlert } from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import { API_BASE_URL } from "@/lib/api";

interface AffectedResult {
  notice: string;
  parcel: { village: string; khasra_number: string; badge: string };
  radius_m: number;
  affected_flag: boolean;
  nearby_corridors: { layer_type: string; name: string; distance_m: number; badge: string }[];
  nearby_projects: { title: string; status: string; distance_m: number; badge: string }[];
}

interface TrackResult {
  tracking_number: string;
  request_type: string;
  village: string;
  status: string;
  resolution_note: string | null;
  created_at: string;
}

export default function PublicGrievancePage() {
  const { t } = useLanguage();
  const [village, setVillage] = useState("Rau");
  const [khasra, setKhasra] = useState("101/1");
  const [affected, setAffected] = useState<AffectedResult | null>(null);

  const [reqType, setReqType] = useState("CORRECTION");
  const [message, setMessage] = useState("");
  const [contact, setContact] = useState("");
  const [honeypot, setHoneypot] = useState("");
  const [submittedTracking, setSubmittedTracking] = useState<string | null>(null);

  const [trackInput, setTrackInput] = useState("");
  const [trackResult, setTrackResult] = useState<TrackResult | null>(null);

  const [watchTarget, setWatchTarget] = useState("Rau");
  const [watchContact, setWatchContact] = useState("");
  const [watchDone, setWatchDone] = useState<string | null>(null);

  const [error, setError] = useState<string | null>(null);

  const checkAffected = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const res = await fetch(
      `${API_BASE_URL}/api/v1/public/affected-check?village=${encodeURIComponent(village)}&khasra=${encodeURIComponent(khasra)}&radius_m=500`
    );
    if (!res.ok) {
      setError((await res.json().catch(() => ({}))).detail || "Parcel not found");
      return;
    }
    setAffected((await res.json()) as AffectedResult);
  };

  const submitGrievance = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const res = await fetch(`${API_BASE_URL}/api/v1/public/grievances`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        request_type: reqType,
        village,
        khasra_number: khasra,
        message,
        contact: contact || undefined,
        website: honeypot,
      }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      setError(body.detail || "Submission failed");
      return;
    }
    setSubmittedTracking(body.tracking_number);
    setTrackInput(body.tracking_number);
    setMessage("");
  };

  const trackStatus = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const res = await fetch(`${API_BASE_URL}/api/v1/public/grievances/${encodeURIComponent(trackInput.trim())}`);
    if (!res.ok) {
      setError("Tracking number not found.");
      setTrackResult(null);
      return;
    }
    setTrackResult((await res.json()) as TrackResult);
  };

  const subscribeWatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const res = await fetch(`${API_BASE_URL}/api/v1/public/watches`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        contact: watchContact,
        target_type: "VILLAGE",
        target_id: watchTarget,
        website: honeypot,
      }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      setError(body.detail || "Watch subscription failed");
      return;
    }
    setWatchDone(body.notice);
    setWatchContact("");
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
          <ShieldAlert className="h-6 w-6 text-blue-600 dark:text-blue-400" />
          {t("Affected Check, Grievances & Alerts", "प्रभावित भूमि जाँच, शिकायत एवं अलर्ट")}
        </h1>
        <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
          {t(
            "Academic prototype service with rate limiting & spam protection. Personal contact info is hashed and never displayed publicly.",
            "रेट लिमिटिंग और स्पैम सुरक्षा के साथ शैक्षणिक प्रोटोटाइप सेवा। व्यक्तिगत संपर्क जानकारी सुरक्षित रूप से हैश की जाती है।"
          )}
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      {/* 1. Is my land affected? */}
      <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-sm font-bold">{t("1. Is My Land Affected? (500 m proximity)", "1. क्या मेरी भूमि प्रभावित है? (500 मी. दायरा)")}</h2>
        <form onSubmit={checkAffected} className="flex flex-wrap gap-2">
          <input value={village} onChange={(e) => setVillage(e.target.value)} placeholder="Village" className="rounded-lg border border-slate-300 px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-800" />
          <input value={khasra} onChange={(e) => setKhasra(e.target.value)} placeholder="Khasra" className="rounded-lg border border-slate-300 px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-800" />
          <button type="submit" className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700">
            {t("Check Proximity", "जाँचें")}
          </button>
        </form>
        {affected && (
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-700 dark:bg-slate-800/60">
            <p className="font-semibold">
              {affected.affected_flag
                ? t("Nearby corridor or pilot site detected within 500 m.", "500 मीटर के भीतर निकटवर्ती मार्ग या पायलट साइट मिली।")
                : t("No mapped corridor or pilot site within 500 m.", "500 मीटर के भीतर कोई मार्ग या पायलट साइट नहीं मिली।")}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-500">{affected.notice}</p>
            <ul className="mt-2 space-y-1 text-[11px]">
              {affected.nearby_corridors.slice(0, 5).map((c, i) => (
                <li key={i}>[{c.badge}] {c.layer_type}: {c.name} ({c.distance_m} m)</li>
              ))}
              {affected.nearby_projects.map((p, i) => (
                <li key={`p-${i}`}>[{p.badge}] Project: {p.title} ({p.distance_m} m)</li>
              ))}
            </ul>
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        {/* 2. Correction Request / Grievance */}
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-bold">{t("2. Correction Request / Grievance", "2. सुधार अनुरोध / शिकायत दर्ज करें")}</h2>
          {submittedTracking && (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-xs text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>
                {t("Tracking Number:", "ट्रैकिंग संख्या:")} <strong>{submittedTracking}</strong>
              </span>
            </div>
          )}
          <form onSubmit={submitGrievance} className="space-y-3 text-xs">
            <select value={reqType} onChange={(e) => setReqType(e.target.value)} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-800">
              <option value="CORRECTION">{t("Correction Request", "सुधार अनुरोध")}</option>
              <option value="GRIEVANCE">{t("Grievance", "शिकायत")}</option>
              <option value="AFFECTED_CHECK">{t("Affected Land Inquiry", "प्रभावित भूमि पूछताछ")}</option>
            </select>
            <textarea required minLength={10} rows={3} value={message} onChange={(e) => setMessage(e.target.value)} placeholder={t("Describe the issue (min 10 characters)...", "समस्या का विवरण लिखें...")} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-800" />
            <input type="text" value={contact} onChange={(e) => setContact(e.target.value)} placeholder={t("Optional email/phone (hashed for privacy)", "वैकल्पिक ईमेल/फ़ोन (गोपनीय)")} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-800" />
            <input type="text" value={honeypot} onChange={(e) => setHoneypot(e.target.value)} className="hidden" tabIndex={-1} autoComplete="off" aria-hidden="true" />
            <button type="submit" className="w-full rounded-lg bg-blue-600 px-4 py-2 font-semibold text-white hover:bg-blue-700">
              {t("Submit & Get Tracking Number", "जमा करें")}
            </button>
          </form>
        </section>

        {/* 3. Track Status + Watch Alerts */}
        <div className="space-y-5">
          <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-sm font-bold">{t("3. Track Request Status", "3. अनुरोध स्थिति जानें")}</h2>
            <form onSubmit={trackStatus} className="flex gap-2 text-xs">
              <input value={trackInput} onChange={(e) => setTrackInput(e.target.value)} placeholder="IND-2026-XXXXXX" className="flex-1 rounded-lg border border-slate-300 px-3 py-2 font-mono dark:border-slate-700 dark:bg-slate-800" />
              <button type="submit" className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-2 font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800">
                <Search className="h-3.5 w-3.5" /> {t("Track", "देखें")}
              </button>
            </form>
            {trackResult && (
              <div className="rounded-lg bg-slate-50 p-3 text-xs dark:bg-slate-800">
                <div><b>{trackResult.tracking_number}</b> — {trackResult.status}</div>
                <div className="text-slate-500">{trackResult.request_type} • {trackResult.village}</div>
                {trackResult.resolution_note && <p className="mt-1">{trackResult.resolution_note}</p>}
              </div>
            )}
          </section>

          <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="flex items-center gap-1.5 text-sm font-bold">
              <Bell className="h-4 w-4 text-blue-600" /> {t("4. Watch Village for Alerts", "4. ग्राम अलर्ट सदस्यता")}
            </h2>
            <form onSubmit={subscribeWatch} className="space-y-2 text-xs">
              <input required value={watchTarget} onChange={(e) => setWatchTarget(e.target.value)} placeholder={t("Village name (e.g. Rau)", "ग्राम का नाम")} className="w-full rounded-lg border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-800" />
              <input required type="email" value={watchContact} onChange={(e) => setWatchContact(e.target.value)} placeholder={t("Your email (hashed for privacy)", "आपका ईमेल")} className="w-full rounded-lg border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-800" />
              <button type="submit" className="w-full rounded-lg border border-blue-600 px-4 py-2 font-semibold text-blue-600 hover:bg-blue-50 dark:border-blue-400 dark:text-blue-400 dark:hover:bg-blue-950/30">
                {t("Subscribe Watch", "अलर्ट सक्रिय करें")}
              </button>
            </form>
            {watchDone && <p className="text-[11px] text-emerald-700 dark:text-emerald-300">{watchDone}</p>}
          </section>
        </div>
      </div>
    </div>
  );
}
