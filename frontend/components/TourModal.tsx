"use client";

import { useState } from "react";
import {
  X,
  ChevronLeft,
  ChevronRight,
  Database,
  KeyRound,
  Lightbulb,
  Map,
  Sliders,
  Sparkles,
} from "lucide-react";

interface TourModalProps {
  open: boolean;
  onClose: () => void;
}

const STEPS = [
  {
    title: "1. Authentic Indore Cadastral GIS Map",
    icon: Map,
    body: "Explore contiguous, shared-boundary demo parcels across Rau, Bijalpura, Hukmakhedi, and Rangwasa. Search by village + khasra, draw/measure polygons and corridors, toggle heatmaps/temporal swipe, and import digitized GeoJSON or Shapefile village maps.",
  },
  {
    title: "2. Data Hub & Provenance Badges",
    icon: Database,
    body: "Inspect 12 Indore connectors (OpenStreetMap, Bhuvan WMS, data.gov.in, Sentinel-2, ESA WorldCover, Open-Meteo, SRTM, Census 2011, OpenAlex, India Code, plus link-out-only MP Bhulekh/eCourts). Every record shows REAL or DEMO provenance and Village Data Quality Scores.",
  },
  {
    title: "3. Repository, Hybrid Search & AI Assistant",
    icon: Sparkles,
    body: "Search legal documents and papers via hybrid pgvector + BM25 search. Use the AI Research Assistant for cited synthesis (with deterministic no-key extractive fallback), 3-year NDVI trend forecasting, and Hindi/English plain-language parcel summaries.",
  },
  {
    title: "4. Policy Simulations & Corridor What-If",
    icon: Sliders,
    body: "Adjust circle rate, buffer width, and compensation multipliers with ±15% uncertainty bands, explicit formulas, assumptions, and Evidence Trails. Keep parcels A, B, C values aligned so DHI remains 1.898.",
  },
  {
    title: "5. Workspaces, Analytics & Innovation",
    icon: Lightbulb,
    body: "Collaborate inside shared workspaces with roles and map-pinned comments, inspect multi-year NDVI trends and explainable DHI/diversion factor breakdowns, and review Indore pilot programs in the Innovation Portal.",
  },
  {
    title: "6. RBAC, Admin Approvals & OGC APIs",
    icon: KeyRound,
    body: "Self-registered users wait in the Admin Console approval queue. Masked roles (PUBLIC, INDUSTRY_EXPERT) always see \"hidden for your role\" for court cases across the API, map, exports, and OGC API – Features endpoints. Scoped API keys are rate-limited via Redis.",
  },
];

export default function TourModal({ open, onClose }: TourModalProps) {
  const [step, setStep] = useState(0);
  if (!open) return null;

  const current = STEPS[step];
  const Icon = current.icon;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600/10 text-blue-600 dark:bg-blue-500/20 dark:text-blue-400">
              <Icon className="h-5 w-5" />
            </div>
            <div>
              <span className="text-xs font-medium text-blue-600 dark:text-blue-400">
                Guided Demo Tour • Step {step + 1} of {STEPS.length}
              </span>
              <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
                {current.title}
              </h2>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close tour"
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <p className="mt-4 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
          {current.body}
        </p>

        <div className="mt-6 flex items-center justify-between">
          <div className="flex gap-1.5">
            {STEPS.map((_, idx) => (
              <span
                key={idx}
                className={`h-1.5 rounded-full transition-all ${
                  idx === step ? "w-6 bg-blue-600" : "w-2 bg-slate-300 dark:bg-slate-700"
                }`}
              />
            ))}
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={step === 0}
              onClick={() => setStep((s) => Math.max(0, s - 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              <ChevronLeft className="h-4 w-4" /> Back
            </button>
            {step < STEPS.length - 1 ? (
              <button
                type="button"
                onClick={() => setStep((s) => Math.min(STEPS.length - 1, s + 1))}
                className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
              >
                Next <ChevronRight className="h-4 w-4" />
              </button>
            ) : (
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
              >
                Finish Tour
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
