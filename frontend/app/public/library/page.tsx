"use client";

import { useEffect, useState } from "react";
import { BookOpen, ExternalLink } from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import { API_BASE_URL } from "@/lib/api";

interface DocItem {
  doc_id: string;
  title: string;
  doc_type: string;
  source_url: string | null;
  publication_date: string | null;
  badge: "REAL" | "DEMO";
}

interface PaperItem {
  paper_id: string;
  title: string;
  publication_year: number | null;
  authors: string;
  doi: string | null;
  landing_url: string;
  badge: "REAL" | "DEMO";
}

export default function PublicLibraryPage() {
  const { t } = useLanguage();
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [papers, setPapers] = useState<PaperItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`${API_BASE_URL}/api/v1/public/library`)
      .then((r) => r.json())
      .then((d: { documents?: DocItem[]; openalex_papers?: PaperItem[] }) => {
        setDocs(d.documents || []);
        setPapers(d.openalex_papers || []);
      })
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-bold">
        <BookOpen className="h-6 w-6 text-blue-600 dark:text-blue-400" />
        {t("Public Research & Policy Library", "सार्वजनिक शोध एवं नीति पुस्तकालय")}
      </h1>
      {loading ? (
        <div className="h-40 animate-pulse rounded-xl bg-slate-100 dark:bg-slate-900" />
      ) : (
        <>
          <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-bold">{t("Platform Policy Summaries", "नीति सारांश दस्तावेज़")} ({docs.length})</h2>
            <ul className="divide-y divide-slate-100 text-xs dark:divide-slate-800">
              {docs.map((d) => (
                <li key={d.doc_id} className="flex items-center justify-between gap-2 py-2.5">
                  <span><b>{d.title}</b> <span className="text-slate-500">({d.doc_type})</span></span>
                  <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800 dark:bg-amber-950 dark:text-amber-300">{d.badge}</span>
                </li>
              ))}
            </ul>
          </section>
          <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-bold">{t("OpenAlex Peer-Reviewed Papers (REAL)", "OpenAlex शोध पत्र (REAL)")} ({papers.length})</h2>
            <ul className="divide-y divide-slate-100 text-xs dark:divide-slate-800">
              {papers.map((p) => (
                <li key={p.paper_id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                  <div>
                    <div className="font-semibold">{p.title}</div>
                    <div className="text-[11px] text-slate-500">{p.authors} • {p.publication_year ?? "—"}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">{p.badge}</span>
                    {p.landing_url && (
                      <a href={p.landing_url} target="_blank" rel="noreferrer" className="text-blue-600 hover:underline dark:text-blue-400">
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  );
}
