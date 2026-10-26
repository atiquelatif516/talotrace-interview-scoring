import Link from "next/link";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center gap-6 px-4 py-16">
      <h1 className="text-3xl font-semibold">Interview scoring</h1>
      <p className="text-slate-600">
        Candidates answer six questions from a personal invite link. A background job suggests a score for each
        answer against the grading guide. HR reviews the suggestion, the reason, and decides.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="card">
          <h2 className="font-medium">Candidates</h2>
          <p className="mt-1 text-sm text-slate-600">
            Open the personal link from your invitation email. It looks like <code>/interview/&lt;token&gt;</code>.
            There is no account to create.
          </p>
          <p className="mt-2 text-xs text-slate-500">
            Email sending is mocked in this build: HR copies the link from the HR area instead.
          </p>
        </div>
        <div className="card">
          <h2 className="font-medium">HR</h2>
          <p className="mt-1 text-sm text-slate-600">See candidates per role, suggested scores, reasons, and override them.</p>
          <Link href="/hr/login" className="btn-primary mt-3">
            HR sign in
          </Link>
        </div>
      </div>
    </main>
  );
}
