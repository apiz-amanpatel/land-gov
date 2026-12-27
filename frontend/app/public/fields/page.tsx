"use client";

import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import CertifiedCopyNotice from "@/components/CertifiedCopyNotice";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
type Village = { village_code: string; village: string; tehsil: string; fields: number };
type Props = { khasra_no: string; ulpin: string; village: string; area_ha: number; pressure: number | null; building_share_2023: number };

const control = "rounded-lg border border-slate-300 bg-white p-2 text-slate-900 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100";

export default function RealFieldMap() {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const [villages, setVillages] = useState<Village[]>([]);
  const [code, setCode] = useState("");
  const [khasra, setKhasra] = useState("");
  const [picked, setPicked] = useState<Props | null>(null);
  const [message, setMessage] = useState("Loading villages…");
  const [ready, setReady] = useState(false);
  const [source, setSource] = useState("");

  useEffect(() => {
    const m = new maplibregl.Map({
      container: box.current!, center: [75.83, 22.65], zoom: 11,
      style: {
        version: 8,
        sources: { base: { type: "raster", tileSize: 256, attribution: "Imagery © Esri",
          tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"] } },
        layers: [{ id: "base", type: "raster", source: "base" }],
      },
    });
    m.addControl(new maplibregl.NavigationControl());
    m.on("load", () => {
      m.addSource("f", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addLayer({ id: "fill", type: "fill", source: "f", paint: {
        "fill-opacity": 0.55,
        "fill-color": ["interpolate", ["linear"], ["coalesce", ["get", "pressure"], -1],
          -1, "#94a3b8", -0.001, "#94a3b8", 0, "#2c7bb6", 0.05, "#ffffbf", 0.2, "#d7191c"] } });
      m.addLayer({ id: "line", type: "line", source: "f", paint: { "line-color": "#ffffff", "line-width": 0.7 } });
      m.on("click", "fill", (e) => setPicked(e.features?.[0]?.properties as unknown as Props));
      setReady(true);
    });
    map.current = m;
    fetch(`${API}/api/v1/fields/villages`).then((r) => r.json()).then((v: Village[]) => {
      setVillages(v);
      const rau = v.find((x) => x.tehsil === "Rau");
      setCode((rau ?? v[0])?.village_code ?? "");
      setMessage(v.length ? "" : "No fields loaded. Run: python -m app.scripts.load_cadastral");
    }).catch(() => setMessage("Could not reach the server."));
    return () => m.remove();
  }, []);

  async function show(number = "") {
    if (!code) return;
    setMessage("Loading fields…");
    const query = new URLSearchParams({ village_code: code, ...(number && { khasra: number }) });
    const res = await fetch(`${API}/api/v1/fields?${query}`);
    const data = await res.json();
    if (!res.ok) return setMessage(data.detail ?? "Request failed");
    (map.current!.getSource("f") as maplibregl.GeoJSONSource).setData(data);
    const bounds = new maplibregl.LngLatBounds();
    JSON.stringify(data.features.map((f: { geometry: unknown }) => f.geometry))
      .match(/\[-?\d+\.?\d*,-?\d+\.?\d*\]/g)?.forEach((p) => bounds.extend(JSON.parse(p)));
    map.current!.fitBounds(bounds, { padding: 30, maxZoom: 18 });
    setSource(data.source);
    setPicked(number ? data.features[0].properties : null);
    setMessage(`${data.features.length} fields`);
  }

  useEffect(() => { if (ready) void show(); }, [ready, code]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="space-y-3 p-4 text-slate-900 dark:text-slate-100">
      <CertifiedCopyNotice />
      <h1 className="text-2xl font-semibold">Real khasra map, Indore</h1>
      <div className="flex flex-wrap gap-2">
        <select aria-label="Village" className={control} value={code} onChange={(e) => setCode(e.target.value)}>
          {villages.map((v) => <option key={v.village_code} value={v.village_code}>{v.tehsil} › {v.village} ({v.fields})</option>)}
        </select>
        <input aria-label="Khasra number" placeholder="Khasra number" className={control} value={khasra} onChange={(e) => setKhasra(e.target.value)} />
        <button onClick={() => show(khasra.trim())} className="rounded-lg bg-blue-600 px-4 text-white">Find</button>
        <span role="status" className="self-center text-sm">{message}</span>
      </div>
      <div ref={box} className="h-[65vh] w-full overflow-hidden rounded-xl" />
      {picked && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-300 bg-white p-3 text-sm dark:border-slate-700 dark:bg-slate-900">
          <p>
            <b>Khasra {picked.khasra_no}</b>, {picked.village}.{" "}
            {picked.ulpin ? <>ULPIN <span className="font-mono">{picked.ulpin}</span>. </> : null}
            Area {Number(picked.area_ha).toFixed(3)} ha.
            {" "}Buildings cover {(picked.building_share_2023 * 100).toFixed(0)}% (2023).
            {picked.pressure != null && ` Building pressure score ${(picked.pressure * 100).toFixed(1)} of 100.`}
          </p>
          <div className="flex flex-wrap gap-2">
            <Link
              href={`/public/map?village=${encodeURIComponent(picked.village)}&khasra=${encodeURIComponent(picked.khasra_no)}${picked.ulpin ? `&ulpin=${encodeURIComponent(picked.ulpin)}` : ""}`}
              className="rounded-lg bg-neutral-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-neutral-800 dark:bg-neutral-100 dark:text-neutral-950"
            >
              Open Full Report
            </Link>
            {picked.ulpin && (
              <a
                href={`${API}/api/v1/fields/${encodeURIComponent(picked.ulpin)}/report.pdf`}
                target="_blank"
                rel="noreferrer"
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-100 dark:hover:bg-slate-800"
              >
                Download PDF
              </a>
            )}
          </div>
        </div>
      )}
      <p className="text-sm">Colour shows how often similar farmland had buildings by 2023 (blue low, red high, grey not farmland). It is not a legal diversion status. {source}</p>
    </div>
  );
}
