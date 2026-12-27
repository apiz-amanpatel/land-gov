"use client";

import { AlertTriangle, ExternalLink } from "lucide-react";

const OFFICIAL_PORTALS = [
  { label: "MP Bhulekh", href: "https://webgis2.mpbhulekh.gov.in/" },
  { label: "IGRMP", href: "https://www.mpigr.gov.in/" },
  { label: "eCourts India", href: "https://services.ecourts.gov.in/ecourtindia_v6/" },
  { label: "MP RCCMS", href: "https://rcms.mp.gov.in/" },
];

export default function CertifiedCopyNotice({ compact = false }: { compact?: boolean }) {
  return (
    <div
      role="note"
      className={`rounded-xl border border-amber-300 bg-amber-50 text-amber-950 dark:border-amber-800/80 dark:bg-amber-950/40 dark:text-amber-100 ${
        compact ? "p-2.5 text-[11px]" : "px-4 py-3 text-xs"
      }`}
    >
      <div className="flex items-start gap-2">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
        <div className="min-w-0 flex-1 space-y-2">
          <p className="font-medium leading-snug">
            NOT A CERTIFIED COPY — Academic prototype display only. Obtain official certified
            Khasra / B-1 copies from MP Bhulekh, IGRMP, or eCourts India.
          </p>
          <div className="flex flex-wrap gap-1.5">
            {OFFICIAL_PORTALS.map((portal) => (
              <a
                key={portal.href}
                href={portal.href}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded-md border border-amber-400/80 bg-white px-2 py-1 text-[11px] font-semibold text-amber-900 hover:bg-amber-100 dark:border-amber-700 dark:bg-slate-900 dark:text-amber-200 dark:hover:bg-amber-900/40"
              >
                {portal.label}
                <ExternalLink className="h-3 w-3 shrink-0" />
              </a>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
