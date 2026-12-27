"use client";

import { useParams } from "next/navigation";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowLeft, MapPin, MessageSquarePlus } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { apiFetch } from "@/lib/api";
import type { UserProfile } from "@/lib/types";

interface CommentItem {
  comment_id: string;
  body: string;
  ulpin: string | null;
  lon: number | null;
  lat: number | null;
  author_name: string;
  author_role: string;
  created_at: string;
}

function WorkspaceDetail({ user }: { user: UserProfile }) {
  const params = useParams<{ id: string }>();
  const wsId = params?.id;
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [body, setBody] = useState("");
  const [ulpin, setUlpin] = useState("23000000000001");
  const [lon, setLon] = useState("75.802");
  const [lat, setLat] = useState("22.641");
  const [error, setError] = useState<string | null>(null);

  const loadComments = () => {
    if (!wsId) return;
    apiFetch<CommentItem[]>(`/api/v1/workspaces/${wsId}/comments`)
      .then(setComments)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load comments"));
  };

  useEffect(() => {
    loadComments();
  }, [wsId]);

  const submitComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!body.trim() || !wsId) return;
    setError(null);
    try {
      await apiFetch(`/api/v1/workspaces/${wsId}/comments`, {
        method: "POST",
        body: JSON.stringify({
          body: body.trim(),
          ulpin: ulpin.trim() || null,
          lon: lon ? Number(lon) : null,
          lat: lat ? Number(lat) : null,
        }),
      });
      setBody("");
      loadComments();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to post comment");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <Link
            href="/workspaces"
            className="inline-flex items-center gap-1 text-xs text-blue-600 hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Workspaces
          </Link>
          <h1 className="mt-1 text-xl font-bold">Workspace Sandbox &amp; Map-Pinned Notes</h1>
          <p className="text-xs text-slate-500">
            Signed in as {user.full_name} ({user.role}) • Workspace ID: {wsId}
          </p>
        </div>
      </div>

      <form
        onSubmit={submitComment}
        className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex items-center gap-1.5 text-sm font-semibold">
          <MessageSquarePlus className="h-4 w-4 text-blue-600" /> Add Map-Pinned Comment
        </div>
        <textarea
          rows={3}
          required
          placeholder="Add a policy note or observation pinned to a parcel or coordinate..."
          value={body}
          onChange={(e) => setBody(e.target.value)}
          className="w-full rounded-lg border border-slate-300 p-2.5 text-xs dark:border-slate-700 dark:bg-slate-800"
        />
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
          <input
            type="text"
            placeholder="ULPIN (optional)"
            value={ulpin}
            onChange={(e) => setUlpin(e.target.value)}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
          />
          <input
            type="text"
            placeholder="Longitude"
            value={lon}
            onChange={(e) => setLon(e.target.value)}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
          />
          <input
            type="text"
            placeholder="Latitude"
            value={lat}
            onChange={(e) => setLat(e.target.value)}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
          />
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
          >
            Post Pinned Note
          </button>
        </div>
      </form>

      {error && <p className="text-xs text-red-600">{error}</p>}

      <div className="space-y-3">
        {comments.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-xs text-slate-500 dark:border-slate-700">
            No map-pinned comments yet.
          </div>
        ) : (
          comments.map((c) => (
            <div
              key={c.comment_id}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold">
                  {c.author_name}{" "}
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-normal text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                    {c.author_role}
                  </span>
                </span>
                <span className="text-[11px] text-slate-400">
                  {new Date(c.created_at).toLocaleString()}
                </span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-700 dark:text-slate-200">
                {c.body}
              </p>
              {(c.ulpin || (c.lat !== null && c.lon !== null)) && (
                <div className="mt-2 inline-flex items-center gap-1.5 rounded bg-blue-50 px-2 py-0.5 text-[11px] text-blue-700 dark:bg-blue-950 dark:text-blue-300">
                  <MapPin className="h-3 w-3" />
                  {c.ulpin ? `ULPIN ${c.ulpin}` : ""}
                  {c.lat !== null && c.lon !== null
                    ? ` (${c.lat.toFixed(4)}°N, ${c.lon.toFixed(4)}°E)`
                    : ""}
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}

export default function WorkspaceDetailPage() {
  return <AuthGuard>{(user) => <WorkspaceDetail user={user} />}</AuthGuard>;
}
