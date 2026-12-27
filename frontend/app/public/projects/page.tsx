"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Briefcase, ExternalLink } from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import { API_BASE_URL } from "@/lib/api";

interface PublicProject {
  program_id: string;
  proposal_number?: string | null;
  title: string;
  program_type: string;
  village: string;
  status: string;
  land_area_ha?: number | null;
  application_date?: string | null;
  proposal_url?: string | null;
  badge: "REAL" | "DEMO";
}

function statusPill(st: string): string {
  switch (st) {
    case "APPROVED":
      return "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300";
    case "REJECTED":
      return "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300";
    case "PENDING":
      return "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300";
    case "TOR_ONLY":
      return "bg-neutral-200 text-neutral-800 dark:bg-neutral-800 dark:text-neutral-200";
    default:
      return "bg-neutral-100 text-neutral-600 dark:bg-neutral-800 dark:text-neutral-400";
  }
}

export default function PublicProjectsPage() {
  const { t } = useLanguage();
  const [projects, setProjects] = useState<PublicProject[]>([]);
  const [totalIndore, setTotalIndore] = useState(0);
  const [snapshotDate, setSnapshotDate] = useState<string | null>(null);
  const [licence, setLicence] = useState("ODbL 1.0");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`${API_BASE_URL}/api/v1/public/projects`)
      .then((r) => r.json())
      .then((d: { projects?: PublicProject[]; total_indore?: number; snapshot_date?: string; licence?: string }) => {
        setProjects(d.projects || []);
        setTotalIndore(d.total_indore || 0);
        setSnapshotDate(d.snapshot_date || null);
        setLicence(d.licence || "ODbL 1.0");
      })
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-amber-900 dark:border-amber-800/70 dark:bg-[#211d16] dark:text-amber-200">
        {t(
          "Source: Real PARIVESH Madhya Pradesh environmental approvals (ODbL 1.0). Environmental approval does NOT mean construction is ongoing or finished.",
          "स्रोत: वास्तविक PARIVESH मध्य प्रदेश पर्यावरणीय स्वीकृतियाँ (ODbL 1.0)। पर्यावरणीय स्वीकृति का अर्थ निर्माण शुरू या पूरा होना नहीं है।"
        )}
      </div>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
            <Briefcase className="h-6 w-6" />
            {t("Public Project Tracker — Indore", "सार्वजनिक परियोजना ट्रैकर — इंदौर")}
          </h1>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            {t(
              `Showing latest ${projects.length} of ${totalIndore} Indore proposals • Snapshot: ${snapshotDate || "—"} • Licence: ${licence}`,
              `इंदौर के ${totalIndore} में से नवीनतम ${projects.length} प्रस्ताव • स्नैपशॉट: ${snapshotDate || "—"} • लाइसेंस: ${licence}`
            )}
          </p>
        </div>
        <Link
          href="/projects"
          className="rounded-lg bg-neutral-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-neutral-800 dark:bg-neutral-100 dark:text-neutral-950"
        >
          {t("Open Map & Charts", "मानचित्र एवं चार्ट खोलें")}
        </Link>
      </div>

      {loading ? (
        <div className="grid gap-4 md:grid-cols-3">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div key={i} className="h-32 animate-pulse rounded-xl bg-slate-100 dark:bg-slate-800" />
          ))}
        </div>
      ) : projects.length === 0 ? (
        <p className="text-xs text-slate-500">{t("No proposals loaded yet.", "अभी कोई प्रस्ताव उपलब्ध नहीं है।")}</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {projects.map((p) => (
            <div
              key={p.program_id}
              className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <h2 className="line-clamp-2 text-sm font-semibold text-slate-900 dark:text-white">
                    {p.title}
                  </h2>
                  <span className="shrink-0 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                    {p.badge}
                  </span>
                </div>
                <p className="mt-1 truncate text-xs text-slate-500 dark:text-slate-400">
                  {p.program_type} • {p.village}
                </p>
              </div>
              <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5 text-[11px] dark:border-slate-800">
                <span className={`rounded px-1.5 py-0.5 font-semibold ${statusPill(p.status)}`}>
                  {p.status}
                </span>
                <span className="text-slate-500 dark:text-slate-400">
                  {p.application_date || "—"}
                </span>
                {p.proposal_url && (
                  <a
                    href={p.proposal_url}
                    target="_blank"
                    rel="noreferrer"
                    className="text-neutral-700 hover:underline dark:text-neutral-300"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
