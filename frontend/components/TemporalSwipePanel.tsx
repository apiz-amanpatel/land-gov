"use client";

import { useEffect, useState } from "react";
import { CalendarRange, Columns2 } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface TemporalRecord {
  ulpin: string;
  ndvi_mean: number;
  land_use: string;
  circle_rate_inr_sqm: number | null;
}

interface TemporalSnapshot {
  year: number;
  count: number;
  records: TemporalRecord[];
}

interface TemporalSwipePanelProps {
  onYearChange?: (year: number, records: TemporalRecord[]) => void;
}

export default function TemporalSwipePanel({ onYearChange }: TemporalSwipePanelProps) {
  const [year, setYear] = useState(2026);
  const [compareYear, setCompareYear] = useState(2020);
  const [swipePct, setSwipePct] = useState(50);
  const [snapA, setSnapA] = useState<TemporalSnapshot | null>(null);
  const [snapB, setSnapB] = useState<TemporalSnapshot | null>(null);

  useEffect(() => {
    let active = true;
    apiFetch<TemporalSnapshot>(`/api/v1/parcels/temporal?year=${year}`)
      .then((res) => {
        if (!active) return;
        setSnapA(res);
        onYearChange?.(year, res.records);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [year, onYearChange]);

  useEffect(() => {
    let active = true;
    apiFetch<TemporalSnapshot>(`/api/v1/parcels/temporal?year=${compareYear}`)
      .then((res) => {
        if (active) setSnapB(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [compareYear]);

  const meanNdvi = (s: TemporalSnapshot | null) => {
    if (!s || s.records.length === 0) return null;
    const sum = s.records.reduce((acc, r) => acc + r.ndvi_mean, 0);
    return (sum / s.records.length).toFixed(3);
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-sm font-semibold">
          <CalendarRange className="h-4 w-4 text-emerald-600" />
          Temporal NDVI &amp; Swipe Compare
        </div>
        <span className="rounded bg-emerald-50 px-2 py-0.5 text-xs font-mono font-semibold text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
          {year}
        </span>
      </div>

      <div className="mt-3">
        <input
          type="range"
          min={2020}
          max={2026}
          step={1}
          value={year}
          onChange={(e) => setYear(Number(e.target.value))}
          aria-label="Select year"
          className="w-full"
        />
        <div className="flex justify-between text-[10px] text-slate-400">
          <span>2020</span>
          <span>2022</span>
          <span>2024</span>
          <span>2026</span>
        </div>
      </div>

      <div className="mt-4 border-t border-slate-200 pt-3 dark:border-slate-800">
        <div className="flex items-center justify-between text-xs">
          <span className="flex items-center gap-1 font-medium">
            <Columns2 className="h-3.5 w-3.5 text-blue-600" /> Swipe Compare
          </span>
          <select
            value={compareYear}
            onChange={(e) => setCompareYear(Number(e.target.value))}
            aria-label="Compare against year"
            className="rounded border border-slate-300 px-1.5 py-0.5 text-xs dark:border-slate-700 dark:bg-slate-800"
          >
            {[2020, 2021, 2022, 2023, 2024, 2025, 2026].map((y) => (
              <option key={y} value={y}>
                vs {y}
              </option>
            ))}
          </select>
        </div>

        <div className="relative mt-2 h-14 overflow-hidden rounded-lg border border-slate-200 bg-slate-100 text-xs dark:border-slate-700 dark:bg-slate-800">
          <div className="absolute inset-0 flex items-center justify-end pr-3 text-slate-700 dark:text-slate-200">
            <div>
              <div className="font-semibold">{year} Mean NDVI</div>
              <div className="font-mono">{meanNdvi(snapA) ?? "—"}</div>
            </div>
          </div>
          <div
            className="absolute inset-y-0 left-0 flex items-center overflow-hidden bg-emerald-600/90 pl-3 text-white"
            style={{ width: `${swipePct}%` }}
          >
            <div className="whitespace-nowrap">
              <div className="font-semibold">{compareYear} Mean NDVI</div>
              <div className="font-mono">{meanNdvi(snapB) ?? "—"}</div>
            </div>
          </div>
        </div>
        <input
          type="range"
          min={10}
          max={90}
          value={swipePct}
          onChange={(e) => setSwipePct(Number(e.target.value))}
          aria-label="Swipe divider position"
          className="mt-1.5 w-full"
        />
      </div>
    </div>
  );
}
