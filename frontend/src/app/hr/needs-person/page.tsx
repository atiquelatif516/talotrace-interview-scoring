"use client";

import Link from "next/link";
import { ErrorBox, ScoreChip, useHr } from "@/components/hr";
import type { NeedsPersonRow } from "@/lib/api";

export default function NeedsPersonPage() {
  const { data, error, loading } = useHr<NeedsPersonRow[]>("/api/hr/needs-person", 4000);
  return (
    <div>
      <h1 className="text-2xl font-semibold">Answers that need a person</h1>
      <p className="mt-1 text-sm text-slate-600">
        The scorer stepped back on these. None of them has a counted score until HR sets one.
      </p>
      <ErrorBox message={error} />
      {loading ? <p className="mt-4 text-sm text-slate-500">Loading…</p> : null}
      {data && data.length === 0 ? <p className="mt-4 text-sm text-slate-500">Nothing waiting. 🎉</p> : null}
      {data && data.length > 0 ? (
        <div className="card mt-4 overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-3 py-2">Candidate</th>
                <th className="px-3 py-2">Question</th>
                <th className="px-3 py-2">Why</th>
                <th className="px-3 py-2">Provisional</th>
              </tr>
            </thead>
            <tbody>
              {data.map((r) => (
                <tr key={r.answer_id} className="border-t border-slate-100">
                  <td className="px-3 py-2">
                    <Link href={`/hr/candidates/${r.candidate_id}`} className="font-medium hover:underline">{r.candidate_name}</Link>
                    <div className="text-xs text-slate-500">{r.role_name}</div>
                  </td>
                  <td className="px-3 py-2">
                    {r.question_id} {r.kind === "audio" ? <span className="badge bg-sky-100 text-sky-900">audio</span> : null}
                    {!r.is_current ? <span className="badge ml-1 bg-slate-200 text-slate-700">superseded</span> : null}
                  </td>
                  <td className="max-w-lg px-3 py-2 text-slate-700">{r.reason}</td>
                  <td className="px-3 py-2">
                    <ScoreChip score={r.provisional_score} muted title="Model's provisional read, not counted" />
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
