"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, API_URL, getHrToken, hrApi, STATUS_LABEL, type JobStatus } from "@/lib/api";

/** Fetch an HR resource; `reload` re-fetches. Polls when `pollMs` is set so job statuses update live. */
export function useHr<T>(path: string | null, pollMs = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    if (!path) return;
    let cancelled = false;
    hrApi<T>(path)
      .then((d) => {
        if (cancelled) return;
        setData(d);
        setError("");
      })
      .catch((e) => {
        if (cancelled) return;
        setError(e instanceof ApiError ? e.message : "Could not reach the API");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [path, version]);

  useEffect(() => {
    if (!pollMs) return;
    const id = setInterval(() => setVersion((v) => v + 1), pollMs);
    return () => clearInterval(id);
  }, [pollMs]);

  return { data, error, loading, reload };
}

const STATUS_CLASS: Record<JobStatus, string> = {
  queued: "bg-slate-100 text-slate-700",
  scored: "bg-emerald-100 text-emerald-800",
  failed: "bg-red-100 text-red-800",
  needs_person: "bg-amber-100 text-amber-900",
};

export function StatusBadge({ status }: { status: JobStatus | null | undefined }) {
  if (!status) return <span className="badge bg-slate-100 text-slate-500">No job</span>;
  return <span className={`badge ${STATUS_CLASS[status]}`}>{STATUS_LABEL[status]}</span>;
}

export function ScoreChip({ score, muted, title }: { score: number | null | undefined; muted?: boolean; title?: string }) {
  if (score == null) return <span className="text-slate-400" title={title}>—</span>;
  const pass = score >= 3;
  return (
    <span
      title={title}
      className={`inline-flex h-7 min-w-7 items-center justify-center rounded-md px-1 text-sm font-semibold ${
        muted ? "border border-dashed border-slate-300 text-slate-500" : pass ? "bg-emerald-600 text-white" : "bg-slate-300 text-slate-900"
      }`}
    >
      {score}
    </span>
  );
}

/** <audio> cannot send an Authorization header, so fetch the file with the HR token and play the blob. */
export function HrAudio({ path }: { path: string }) {
  const [src, setSrc] = useState<string>("");
  const [err, setErr] = useState("");
  useEffect(() => {
    let url = "";
    fetch(`${API_URL}${path}`, { headers: { Authorization: `Bearer ${getHrToken() ?? ""}` } })
      .then(async (r) => {
        if (!r.ok) throw new Error(`${r.status}`);
        url = URL.createObjectURL(await r.blob());
        setSrc(url);
      })
      .catch(() => setErr("Audio could not be loaded"));
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [path]);
  if (err) return <p className="text-sm text-red-700">{err}</p>;
  if (!src) return <p className="text-sm text-slate-500">Loading audio…</p>;
  return <audio controls src={src} className="w-full" />;
}

export function ErrorBox({ message }: { message: string }) {
  if (!message) return null;
  return <p className="rounded-md bg-red-50 p-3 text-sm text-red-800">{message}</p>;
}
