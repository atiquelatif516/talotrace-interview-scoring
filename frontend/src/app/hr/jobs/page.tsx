"use client";

import Link from "next/link";
import { ErrorBox, StatusBadge, useHr } from "@/components/hr";
import { fmtDate, STATUS_LABEL, type JobBoard, type JobStatus } from "@/lib/api";

const ORDER: JobStatus[] = ["queued", "scored", "failed", "needs_person"];

export default function JobsPage() {
  const { data, error, loading } = useHr<JobBoard>("/api/hr/jobs", 3000);
  return (
    <div>
      <h1 className="text-2xl font-semibold">Scoring jobs</h1>
      <p className="mt-1 text-sm text-slate-600">One job per answer. Refreshes every few seconds.</p>
      <ErrorBox message={error} />
      {loading ? <p className="mt-4 text-sm text-slate-500">Loading…</p> : null}
      {data ? (
        <>
          <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4">
            {ORDER.map((s) => (
              <div key={s} className="card">
                <div className="text-xs uppercase tracking-wide text-slate-500">{STATUS_LABEL[s]}</div>
                <div className="text-2xl font-semibold">{data.counts[s]}</div>
              </div>
            ))}
          </div>
          <div className="card mt-4 overflow-x-auto p-0">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Candidate</th>
                  <th className="px-3 py-2">Question</th>
                  <th className="px-3 py-2">Detail</th>
                  <th className="px-3 py-2">Updated</th>
                </tr>
              </thead>
              <tbody>
                {data.jobs.map((r) => (
                  <tr key={r.job.id} className="border-t border-slate-100">
                    <td className="px-3 py-2"><StatusBadge status={r.job.status} /></td>
                    <td className="px-3 py-2">
                      <Link href={`/hr/candidates/${r.candidate_id}`} className="hover:underline">{r.candidate_name}</Link>
                      <div className="text-xs text-slate-500">{r.role_name}</div>
                    </td>
                    <td className="px-3 py-2">
                      {r.question_id} {r.kind === "audio" ? <span className="badge bg-sky-100 text-sky-900">audio</span> : null}
                      {!r.is_current ? <span className="badge ml-1 bg-slate-200 text-slate-700">superseded</span> : null}
                    </td>
                    <td className="max-w-md px-3 py-2 text-xs text-slate-600">
                      {r.job.status === "failed" ? <span className="text-red-800">{r.job.last_error}</span> : null}
                      {r.job.status === "needs_person" ? r.job.needs_person_reason : null}
                      {r.job.attempts > 1 ? <span className="ml-1 text-slate-400">(attempt {r.job.attempts})</span> : null}
                    </td>
                    <td className="px-3 py-2 text-xs text-slate-500">{fmtDate(r.job.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
    </div>
  );
}
