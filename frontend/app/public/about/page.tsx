"use client";

import { Info } from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";

export default function PublicAboutPage() {
  const { t } = useLanguage();
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-900 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200">
        {t("Academic Prototype — Not an Official Record", "शैक्षणिक प्रोटोटाइप — आधिकारिक रिकॉर्ड नहीं")}
      </div>
      <h1 className="flex items-center gap-2 text-2xl font-bold">
        <Info className="h-6 w-6 text-blue-600 dark:text-blue-400" />
        {t("About the Platform", "प्लेटफ़ॉर्म के बारे में")}
      </h1>
      <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 text-xs leading-relaxed text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
        <p>
          {t(
            "This B.Tech minor project explores how open GIS, satellite remote sensing (Sentinel-2 L2A, SRTM), real climate/research feeds (Open-Meteo, OpenAlex), transparent rule-based scores (DHI Eq. 3.2, Diversion Eq. 3.1), and role-based privacy controls can support evidence-based land governance in Indore District.",
            "यह बी.टेक माइनर प्रोजेक्ट इंदौर जिले में साक्ष्य-आधारित भूमि शासन के लिए ओपन GIS, उपग्रह डेटा (Sentinel-2, SRTM), जलवायु/शोध स्रोत (Open-Meteo, OpenAlex), पारदर्शी स्कोर और गोपनीयता नियंत्रण को जोड़ता है।"
          )}
        </p>
        <p>
          {t(
            "No official government portals are scraped, no CAPTCHA or login gates are bypassed, and no missing statistics, rates, or legal citations are fabricated.",
            "किसी भी आधिकारिक सरकारी पोर्टल को स्क्रैप नहीं किया जाता, किसी CAPTCHA को बायपास नहीं किया जाता और कोई भी अनुपलब्ध दर या आँकड़ा गढ़ा नहीं जाता।"
          )}
        </p>
      </div>
    </div>
  );
}
