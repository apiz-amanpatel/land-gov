"use client";

import { useEffect, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  Brain,
  Briefcase,
  Calculator,
  ChevronLeft,
  ChevronRight,
  Compass,
  Database,
  ExternalLink,
  FileText,
  Home,
  MapPin,
  ShieldCheck,
  X,
} from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import type { UserProfile } from "@/lib/types";

interface TourModalProps {
  open: boolean;
  isFirstTime?: boolean;
  user?: UserProfile | null;
  onClose: () => void;
}

interface TourStep {
  id: string;
  route: string;
  icon: typeof Home;
  titleEn: string;
  titleHi: string;
  bodyEn: string;
  bodyHi: string;
  tipEn: string;
  tipHi: string;
  minRole?: "SIGNED_IN" | "ANALYST" | "ADMIN";
}

const ALL_STEPS: TourStep[] = [
  {
    id: "welcome",
    route: "/",
    icon: Home,
    titleEn: "Welcome — How This Portal Works",
    titleHi: "स्वागत है — यह पोर्टल कैसे काम करता है",
    bodyEn:
      "This is an academic decision-support prototype for Indore District (not an official land record). Every dataset is clearly labelled REAL or DEMO. Use the top bar to switch English/हिंदी or Light/Dark mode anytime.",
    bodyHi:
      "यह इंदौर जिले के लिए एक शैक्षणिक निर्णय-सहायता प्रोटोटाइप है (आधिकारिक भू-अभिलेख नहीं)। प्रत्येक डेटा पर स्पष्ट रूप से REAL या DEMO टैग है। ऊपर बार से कभी भी English/हिंदी या लाइट/डार्क मोड बदलें।",
    tipEn: "Sidebar sections can be minimized or expanded individually.",
    tipHi: "साइडबार के सभी सेक्शन को आप अपनी सुविधा अनुसार छोटा या बड़ा कर सकते हैं।",
  },
  {
    id: "know-your-land",
    route: "/public/map",
    icon: MapPin,
    titleEn: "Know Your Land (No Login Needed)",
    titleHi: "अपनी भूमि जानें (लॉगिन आवश्यक नहीं)",
    bodyEn:
      "Search by village and khasra number or click a parcel directly on the map. View land use, area, real Sentinel-2 NDVI, real OSM nearby infrastructure, elevation/climate context, and plain-language explanations.",
    bodyHi:
      "ग्राम और खसरा संख्या से खोजें या मानचित्र पर किसी भी भूखंड पर क्लिक करें। भूमि उपयोग, क्षेत्रफल, वास्तविक Sentinel-2 NDVI, निकटवर्ती OSM सुविधाएँ और सरल भाषा में विवरण देखें।",
    tipEn: "Owner names and personal data are never shown publicly. Masked roles see \"hidden for your role\".",
    tipHi: "मालिक के नाम और व्यक्तिगत डेटा सार्वजनिक रूप से कभी नहीं दिखाए जाते।",
  },
  {
    id: "projects",
    route: "/projects",
    icon: Briefcase,
    titleEn: "Real PARIVESH Project Tracker",
    titleHi: "वास्तविक PARIVESH परियोजना ट्रैकर",
    bodyEn:
      "Filter and inspect 234 real Indore environmental approval proposals sourced from PARIVESH (ODbL 1.0). Analyze proposals by year, sector, and sub-district.",
    bodyHi:
      "PARIVESH (ODbL 1.0) से प्राप्त इंदौर के 234 वास्तविक पर्यावरणीय स्वीकृति प्रस्तावों को वर्ष, क्षेत्र और तहसील के अनुसार फ़िल्टर व विश्लेषित करें।",
    tipEn: "Environmental approval does NOT mean construction is ongoing or finished.",
    tipHi: "पर्यावरणीय स्वीकृति का अर्थ निर्माण शुरू या पूरा होना नहीं है।",
  },
  {
    id: "calculator",
    route: "/public/calculator",
    icon: Calculator,
    titleEn: "Duty Calculator & Citizen Grievance",
    titleHi: "स्टाम्प कैलकुलेटर एवं नागरिक शिकायत",
    bodyEn:
      "Estimate stamp duty and registration fees using uploaded published guideline rates with source dates. Citizens can also submit corrections, lodge grievances with a tracking number, or watch a parcel for alerts.",
    bodyHi:
      "अपलोड की गई आधिकारिक गाइडलाइन दरों से स्टाम्प ड्यूटी और पंजीयन शुल्क का अनुमान लगाएँ। आप ट्रैकिंग नंबर सहित शिकायत दर्ज कर सकते हैं या भूखंड अलर्ट चालू कर सकते हैं।",
    tipEn: "Visit Grievance & Alerts anytime under the Citizen Portal section.",
    tipHi: "नागरिक पोर्टल सेक्शन में 'शिकायत एवं अलर्ट' कभी भी खोलें।",
  },
  {
    id: "records",
    route: "/land-records",
    icon: FileText,
    titleEn: "Land Records (Khasra / B-1 & Maker-Checker)",
    titleHi: "भू-अभिलेख (खसरा / B-1 एवं मेकर-चेकर)",
    bodyEn:
      "Signed-in users can view Khasra and B-1 style records, mutation/diversion status, encumbrances, and version history. Official roles enter records or upload CSVs through maker-checker approval.",
    bodyHi:
      "लॉगिन उपयोगकर्ता खसरा और B-1 दृश्य, नामांतरण/डायवर्सन स्थिति और इतिहास देख सकते हैं। अधिकारी मेकर-चेकर स्वीकृति प्रक्रिया से डेटा जोड़ सकते हैं।",
    tipEn: "Every printout is marked NOT A CERTIFIED COPY with links to MP Bhulekh & eCourts.",
    tipHi: "प्रत्येक प्रति 'प्रमाणित प्रति नहीं' चिह्नित है और आधिकारिक पोर्टल से जुड़ी है।",
    minRole: "SIGNED_IN",
  },
  {
    id: "models",
    route: "/models",
    icon: Brain,
    titleEn: "ML Approval Time Model & Formula Indices",
    titleHi: "ML स्वीकृति समय मॉडल एवं सूत्र सूचकांक",
    bodyEn:
      "Explore our trained CoxPH survival model (C-index 0.7125 vs 0.5000 baseline) estimating probability of approval within 180 and 365 days, with SHAP feature explanations and similar past projects.",
    bodyHi:
      "हमारे प्रशिक्षित CoxPH सर्वाइवल मॉडल (C-index 0.7125 बनाम 0.5000 बेसलाइन) से 180 और 365 दिनों में स्वीकृति की संभावना और SHAP व्याख्या देखें।",
    tipEn: "DHI and Diversion remain transparent deterministic formula scores alongside the ML model.",
    tipHi: "ML मॉडल के साथ DHI और डायवर्सन पारदर्शी सूत्र-आधारित सूचकांक हैं।",
    minRole: "ANALYST",
  },
  {
    id: "data-hub",
    route: "/data-hub",
    icon: Database,
    titleEn: "Honest Data Hub & Analysis Tools",
    titleHi: "डेटा हब एवं विश्लेषण उपकरण",
    bodyEn:
      "Every connector reports SYNCED only when real records are fetched and stored in PostgreSQL; otherwise FAILED or API_KEY_REQUIRED with the reason. Upload CSV/GeoJSON in Analysis Tools to profile and chart data.",
    bodyHi:
      "डेटा हब में प्रत्येक स्रोत तभी SYNCED दिखता है जब वास्तविक डेटा PostgreSQL में सहेजा जाए। विश्लेषण उपकरण में CSV/GeoJSON अपलोड कर चार्ट बनाएँ।",
    tipEn: "Admins also see Admin Console & API Keys under the Administration section.",
    tipHi: "प्रशासक को प्रशासन सेक्शन में एडमिन कंसोल और API कुंजियाँ दिखाई देती हैं।",
    minRole: "ANALYST",
  },
  {
    id: "roles",
    route: "/admin",
    icon: ShieldCheck,
    titleEn: "Administration, Approvals & Privacy",
    titleHi: "प्रशासन, स्वीकृतियाँ एवं गोपनीयता",
    bodyEn:
      "Approve newly registered accounts, review audit logs, manage scoped Redis rate-limited API keys, and verify OGC API – Features endpoints. Role masking applies everywhere automatically.",
    bodyHi:
      "नए पंजीकृत खातों को स्वीकृत करें, ऑडिट लॉग देखें, API कुंजियाँ प्रबंधित करें और OGC एंडपॉइंट जांचें। रोल मास्किंग हर जगह स्वतः लागू होती है।",
    tipEn: "You can reopen this guided tour anytime from the sidebar.",
    tipHi: "आप इस मार्गदर्शिका को साइडबार से कभी भी दोबारा खोल सकते हैं।",
    minRole: "ADMIN",
  },
];

export default function TourModal({
  open,
  isFirstTime = false,
  user = null,
  onClose,
}: TourModalProps) {
  const router = useRouter();
  const pathname = usePathname();
  const { t } = useLanguage();
  const [step, setStep] = useState(0);
  const [autoFollow, setAutoFollow] = useState(true);

  const steps = useMemo(() => {
    const isAdmin = Boolean(user?.is_admin);
    const isAnalyst = Boolean(user && (user.role !== "PUBLIC" || user.is_admin));
    return ALL_STEPS.filter((s) => {
      if (!s.minRole) return true;
      if (s.minRole === "SIGNED_IN") return Boolean(user);
      if (s.minRole === "ANALYST") return isAnalyst;
      if (s.minRole === "ADMIN") return isAdmin;
      return true;
    });
  }, [user]);

  useEffect(() => {
    if (open) {
      setStep(0);
    }
  }, [open]);

  if (!open || steps.length === 0) return null;

  const safeStep = Math.min(step, steps.length - 1);
  const current = steps[safeStep];
  const Icon = current.icon;
  const isLast = safeStep === steps.length - 1;

  const goToStep = (nextIdx: number) => {
    const clamped = Math.max(0, Math.min(steps.length - 1, nextIdx));
    setStep(clamped);
    const targetRoute = steps[clamped].route;
    if (autoFollow && targetRoute && pathname !== targetRoute) {
      router.push(targetRoute);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="false"
      aria-label={t("On-Portal Guided Tour", "पोर्टल मार्गदर्शिका")}
      className="fixed bottom-4 right-4 z-50 w-[calc(100vw-2rem)] max-w-md rounded-2xl border border-neutral-300 bg-white/98 p-5 shadow-2xl backdrop-blur-sm dark:border-neutral-700 dark:bg-[#1a1b1e]/98"
    >
      <div className="h-1 -mx-5 -mt-5 mb-4 rounded-t-2xl bg-gradient-to-r from-[#FF9933] via-neutral-200 to-[#138808] dark:via-neutral-700" />

      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-neutral-100 text-neutral-900 dark:bg-[#25272a] dark:text-neutral-100">
            <Icon className="h-4.5 w-4.5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-medium text-neutral-500 dark:text-neutral-400">
              <Compass className="h-3.5 w-3.5" />
              <span>
                {t(
                  `Step ${safeStep + 1} of ${steps.length}`,
                  `चरण ${safeStep + 1} / ${steps.length}`
                )}
              </span>
              {user && (
                <span className="rounded bg-neutral-100 px-1.5 py-0.5 text-[10px] font-semibold text-neutral-700 dark:bg-[#25272a] dark:text-neutral-300">
                  {user.is_admin ? "ADMIN" : user.role}
                </span>
              )}
            </div>
            <h2 className="mt-0.5 text-sm font-bold text-neutral-900 dark:text-white">
              {t(current.titleEn, current.titleHi)}
            </h2>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label={t("Close tour", "मार्गदर्शिका बंद करें")}
          className="rounded-lg p-1 text-neutral-400 hover:bg-neutral-100 hover:text-neutral-700 dark:hover:bg-[#25272a] dark:hover:text-neutral-200"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {isFirstTime && safeStep === 0 && (
        <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-[11px] font-medium text-amber-900 dark:border-amber-800/70 dark:bg-[#211d16] dark:text-amber-200">
          {t(
            "First-time login guide — follow these quick steps right inside the live portal.",
            "पहली बार लॉगिन मार्गदर्शिका — सीधे पोर्टल के अंदर इन चरणों को देखें।"
          )}
        </div>
      )}

      <p className="mt-3 text-xs leading-relaxed text-neutral-700 dark:text-neutral-300">
        {t(current.bodyEn, current.bodyHi)}
      </p>

      <div className="mt-2.5 rounded-lg bg-neutral-100 px-3 py-2 text-[11px] text-neutral-600 dark:bg-[#25272a] dark:text-neutral-300">
        <strong className="text-neutral-800 dark:text-neutral-100">
          {t("Tip: ", "सुझाव: ")}
        </strong>
        {t(current.tipEn, current.tipHi)}
      </div>

      <div className="mt-3 flex items-center justify-between gap-2 text-[11px] text-neutral-500 dark:text-neutral-400">
        <label className="inline-flex cursor-pointer items-center gap-1.5">
          <input
            type="checkbox"
            checked={autoFollow}
            onChange={(e) => setAutoFollow(e.target.checked)}
            className="h-3.5 w-3.5 rounded border-neutral-400"
          />
          {t("Walk through pages live", "पेज अपने-आप खोलें")}
        </label>
        <button
          type="button"
          onClick={() => router.push(current.route)}
          className="inline-flex items-center gap-1 font-medium text-neutral-800 hover:underline dark:text-neutral-200"
        >
          {t("Open page", "पेज खोलें")} <ExternalLink className="h-3 w-3" />
        </button>
      </div>

      <div className="mt-4 flex items-center justify-between gap-2 border-t border-neutral-200 pt-3 dark:border-neutral-800">
        <div className="flex items-center gap-1">
          {steps.map((s, idx) => (
            <button
              key={s.id}
              type="button"
              aria-label={`Step ${idx + 1}`}
              onClick={() => goToStep(idx)}
              className={`h-1.5 rounded-full transition-all ${
                idx === safeStep
                  ? "w-5 bg-neutral-900 dark:bg-neutral-100"
                  : "w-1.5 bg-neutral-300 hover:bg-neutral-400 dark:bg-neutral-700"
              }`}
            />
          ))}
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg px-2 py-1.5 text-[11px] font-medium text-neutral-500 hover:bg-neutral-100 dark:text-neutral-400 dark:hover:bg-[#25272a]"
          >
            {t("Skip", "छोड़ें")}
          </button>
          <button
            type="button"
            disabled={safeStep === 0}
            onClick={() => goToStep(safeStep - 1)}
            className="inline-flex items-center gap-0.5 rounded-lg border border-neutral-300 px-2.5 py-1.5 text-[11px] font-medium text-neutral-700 hover:bg-neutral-100 disabled:opacity-40 dark:border-neutral-700 dark:text-neutral-200 dark:hover:bg-[#25272a]"
          >
            <ChevronLeft className="h-3.5 w-3.5" /> {t("Back", "पीछे")}
          </button>
          {!isLast ? (
            <button
              type="button"
              onClick={() => goToStep(safeStep + 1)}
              className="inline-flex items-center gap-0.5 rounded-lg bg-neutral-900 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-neutral-800 dark:bg-neutral-100 dark:text-neutral-950 dark:hover:bg-neutral-200"
            >
              {t("Next", "आगे")} <ChevronRight className="h-3.5 w-3.5" />
            </button>
          ) : (
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg bg-emerald-700 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-emerald-600"
            >
              {t("Finish", "समाप्त")}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
