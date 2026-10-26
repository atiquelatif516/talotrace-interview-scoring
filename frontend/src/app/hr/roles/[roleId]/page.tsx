"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ErrorBox, ScoreChip, useHr } from "@/components/hr";
import { fmtDate, type CandidateRow } from "@/lib/api";

export default function RoleCandidates() {
  const { roleId } = useParams<{ roleId: string }>();
  const { data, error, loading } = useHr<CandidateRow[]>(`/api/hr/roles/${roleId}/candidates`, 4000);
  const [copied, setCopied] = useState<string>("");

  function copyLink(c: CandidateRow) {
    const url = `${window.location.origin}${c.invite_path}`;
    navigator.clipboard?.writeText(url).then(() => {
      setCopied(c.id);
      setTimeout(() => setCopied(""), 1500);
    });
  }

  return (
    <div>
      <Link href="/hr" className="text-sm text-slate-500 hover:underline">← All roles</Link>
      <h1 className="mt-1 text-2xl font-semibold">Candidates</h1>
      <p className="mt-1 text-sm text-slate-600">
        Ordered so you read the right ones first: anything that needs a person or failed is on top, then the strongest
        average score. Averages only count scores that are confirmed (scored by the model, or set by HR).
      </p>
      <ErrorBox message={error} />
      {loading ? <p className="mt-4 text-sm text-slate-500">Loading…</p> : null}
      {data && data.length === 0 ? <p className="mt-4 text-sm text-slate-500">No candidates for this role yet.</p> : null}
      {data && data.length > 0 ? (
        <div className="card mt-4 overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-3 py-2">Candidate</th>
                <th className="px-3 py-2">Answers</th>
                <th className="px-3 py-2">Avg score</th>
                <th className="px-3 py-2">Attention</th>
                <th className="px-3 py-2">Last answer</th>
                <th className="px-3 py-2">Invite link</th>
              </tr>
            </thead>
            <tbody>
              {data.map((c) => (
                <tr key={c.id} className="border-t border-slate-100 hover:bg-slate-50">
                  <td className="px-3 py-2">
                    <Link href={`/hr/candidates/${c.id}`} className="font-medium hover:underline">
                      {c.name}
                    </Link>
                    <div className="text-xs text-slate-500">{c.email}</div>
                  </td>
                  <td className="px-3 py-2">
                    {c.answered_questions}/{c.total_questions}
                    {c.has_audio ? <span className="badge ml-2 bg-sky-100 text-sky-900">audio</span> : null}
                  </td>
                  <td className="px-3 py-2">
                    <span className="inline-flex items-center gap-2">
                      <ScoreChip score={c.avg_effective_score == null ? null : Math.round(c.avg_effective_score * 10) / 10} />
                      <span className="text-xs text-slate-500">{c.counted_scores} counted</span>
                    </span>
                  </td>
                  <td className="px-3 py-2 text-xs">
                    {c.needs_person ? <span className="badge bg-amber-100 text-amber-900">{c.needs_person} needs a person</span> : null}{" "}
                    {c.failed ? <span className="badge bg-red-100 text-red-800">{c.failed} failed</span> : null}{" "}
                    {c.queued ? <span className="badge bg-slate-100 text-slate-700">{c.queued} queued</span> : null}
                    {!c.needs_person && !c.failed && !c.queued ? <span className="text-slate-400">—</span> : null}
                  </td>
                  <td className="px-3 py-2 text-xs text-slate-500">{fmtDate(c.last_submitted_at) || "—"}</td>
                  <td className="px-3 py-2">
                    <button className="btn-secondary px-2 py-1 text-xs" onClick={() => copyLink(c)} title="Email sending is mocked: copy the personal link instead">
                      {copied === c.id ? "Copied" : "Copy link"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
