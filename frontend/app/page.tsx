"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";
import { ArrowRight, BookOpen, FolderKanban, HelpCircle, Map, Sliders } from "lucide-react";
import TourModal from "@/components/TourModal";

const LivePreviewMap = dynamic(() => import("@/components/LivePreviewMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-72 items-center justify-center rounded-xl border border-slate-200 bg-slate-100 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-900 sm:h-80">
      Loading live map preview...
    </div>
  ),
});

export default function HomePage() {
  const [tourOpen, setTourOpen] = useState(false);

  const features = [
    {
      icon: Map,
      title: "Interactive Cadastral GIS",
      desc: "400+ mock parcels across 4 Indore villages with MapLibre basemaps, OSM context layers, and PostGIS spatial queries.",
    },
    {
      icon: Sliders,
      title: "Policy Simulation Sandbox",
      desc: "Run asynchronous Dispute Hazard Index (Eq. 3.2) and Agricultural Diversion (Eq. 3.1) models with advisory disclaimers.",
    },
    {
      icon: BookOpen,
      title: "Hybrid Legal & Policy Search",
      desc: "Combined pgvector semantic embeddings and BM25 lexical ranking over indexed legal summaries and policy briefs.",
    },
    {
      icon: FolderKanban,
      title: "Role-Based Workspaces",
      desc: "Collaborate across 6 RBAC roles with automatic litigation masking, SHA-256 dataset provenance, and audit logging.",
    },
  ];

  return (
    <div className="space-y-8 py-4">
      <section className="grid grid-cols-1 items-center gap-8 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900 lg:grid-cols-2 lg:p-8">
        <div className="space-y-4">
          <span className="inline-block rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700 dark:bg-blue-950 dark:text-blue-300">
            B.Tech Minor Project • Evidence-Based Land Governance DSS
          </span>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-4xl">
            National Digital Platform for Land Governance
          </h1>
          <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
            An analytical Decision Support System uniting 14-digit ULPIN cadastral
            polygons, multi-year NDVI trends, role-masked litigation records, and
            hybrid legal search for evidence-based policymaking.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/map"
              className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-700"
            >
              Open GIS Workspace <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/login"
              className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              Sign In
            </Link>
            <button
              type="button"
              onClick={() => setTourOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              <HelpCircle className="h-4 w-4" /> Guided Tour
            </button>
          </div>
        </div>

        <LivePreviewMap />
      </section>

      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {features.map((f) => {
          const Icon = f.icon;
          return (
            <div
              key={f.title}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600/10 text-blue-600 dark:bg-blue-500/20 dark:text-blue-400">
                <Icon className="h-5 w-5" />
              </div>
              <h2 className="mt-3 text-sm font-semibold text-slate-900 dark:text-white">
                {f.title}
              </h2>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                {f.desc}
              </p>
            </div>
          );
        })}
      </section>

      <TourModal open={tourOpen} onClose={() => setTourOpen(false)} />
    </div>
  );
}
