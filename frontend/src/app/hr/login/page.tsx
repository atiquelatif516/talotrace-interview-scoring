"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError, setHrToken, type HRUser } from "@/lib/api";

export default function HrLogin() {
  const router = useRouter();
  const [options, setOptions] = useState<HRUser[]>([]);
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<HRUser[]>("/api/hr/login/options")
      .then((o) => {
        setOptions(o);
        if (o[0]) setEmail(o[0].email);
      })
      .catch(() => setError("Could not reach the API. Is the backend running on port 8000?"));
  }, []);

  async function signIn() {
    setBusy(true);
    setError("");
    try {
      const r = await api<{ token: string }>("/api/hr/login", { method: "POST", body: JSON.stringify({ email }) });
      setHrToken(r.token);
      router.replace("/hr");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-sm flex-1 px-4 py-16">
      <h1 className="text-2xl font-semibold">HR sign in</h1>
      <div className="mt-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
        <strong>Mock sign-in.</strong> No password. Pick a seeded HR user; the API issues a session token that every HR
        request must carry. Candidates do not have one of these.
      </div>
      <label className="mt-6 block text-sm font-medium" htmlFor="email">
        HR user
      </label>
      <select id="email" className="input mt-1" value={email} onChange={(e) => setEmail(e.target.value)}>
        {options.map((o) => (
          <option key={o.id} value={o.email}>
            {o.name} ({o.email})
          </option>
        ))}
      </select>
      {error ? <p className="mt-3 text-sm text-red-700">{error}</p> : null}
      <button className="btn-primary mt-4 w-full justify-center" disabled={busy || !email} onClick={signIn}>
        {busy ? "Signing in…" : "Sign in"}
      </button>
    </main>
  );
}
