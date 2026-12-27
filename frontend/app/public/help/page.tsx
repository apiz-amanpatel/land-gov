"use client";

import { HelpCircle } from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";

export default function PublicHelpPage() {
  const { t } = useLanguage();
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <h1 className="flex items-center gap-2 text-2xl font-bold">
        <HelpCircle className="h-6 w-6 text-blue-600 dark:text-blue-400" />
        {t("Help & Frequently Asked Questions", "सहायता एवं सामान्य प्रश्न")}
      </h1>
      <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 text-sm dark:border-slate-800 dark:bg-slate-900">
        <div>
          <h2 className="font-semibold">{t("Is this an official government land record?", "क्या यह आधिकारिक सरकारी भूमि रिकॉर्ड है?")}</h2>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
            {t(
              "No. This is an academic B.Tech minor project prototype for Indore District. Always obtain certified copies from official portals: MP Bhulekh (webgis2.mpbhulekh.gov.in), IGRMP, and eCourts India.",
              "नहीं। यह इंदौर जिले के लिए एक शैक्षणिक प्रोटोटाइप है। प्रमाणित प्रतियों के लिए हमेशा आधिकारिक MP Bhulekh, IGRMP और eCourts पोर्टल का उपयोग करें।"
            )}
          </p>
        </div>
        <div>
          <h2 className="font-semibold">{t("What do REAL and DEMO badges mean?", "REAL और DEMO बैज का क्या अर्थ है?")}</h2>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
            {t(
              "REAL indicates data fetched from verified open sources (OpenStreetMap, Open-Meteo, OpenAlex, Sentinel-2 L2A, SRTM). DEMO indicates synthetic prototype data used for demonstration.",
              "REAL सत्यापित ओपन स्रोतों (OpenStreetMap, Open-Meteo, OpenAlex, Sentinel-2 L2A, SRTM) से प्राप्त डेटा है। DEMO केवल प्रदर्शन के लिए सिंथेटिक डेटा है।"
            )}
          </p>
        </div>
        <div>
          <h2 className="font-semibold">{t("Why are court cases and owner names hidden?", "न्यायालयीन प्रकरण और मालिक के नाम क्यों छिपाए गए हैं?")}</h2>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
            {t(
              "To protect citizen privacy, owner names and personal identifiers are never shown publicly, and litigation details are role-masked ('hidden for your role') for public and industry accounts.",
              "नागरिक गोपनीयता की रक्षा के लिए मालिक के नाम कभी सार्वजनिक नहीं किए जाते, और मुकदमे के विवरण सार्वजनिक भूमिका के लिए छिपाए जाते हैं।"
            )}
          </p>
        </div>
      </div>
    </div>
  );
}
