"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getHrToken, hrApi, setHrToken, type HRUser } from "@/lib/api";

export default function HrLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<HRUser | null>(null);
  const [checked, setChecked] = useState(false);
  const isLogin = pathname === "/hr/login";

  useEffect(() => {
    if (isLogin) return;
    if (!getHrToken()) {
      router.replace("/hr/login");
      return;
    }
    hrApi<HRUser>("/api/hr/me")
      .then(setUser)
      .catch(() => {
        setHrToken(null);
        router.replace("/hr/login");
      })
      .finally(() => setChecked(true));
  }, [isLogin, router, pathname]);

  if (isLogin) return <>{children}</>;
  if (!checked || !user) return <main className="p-8 text-sm text-slate-500">Checking sign-in…</main>;

  const nav = [
    ["/hr", "Roles"],
    ["/hr/jobs", "Scoring jobs"],
    ["/hr/needs-person", "Needs a person"],
    ["/hr/report", "Agreement report"],
  ] as const;

  return (
    <div className="flex min-h-full flex-1 flex-col">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex w-full max-w-6xl items-center gap-6 px-4 py-3">
          <Link href="/hr" className="font-semibold">
            HR · Interview scoring
          </Link>
          <nav className="flex gap-4 text-sm">
            {nav.map(([href, label]) => (
              <Link
                key={href}
                href={href}
                className={pathname === href ? "font-medium text-slate-900 underline" : "text-slate-600 hover:text-slate-900"}
              >
                {label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm text-slate-600">
            <span title="Mock sign-in">
              {user.name} <span className="badge bg-amber-100 text-amber-900">mock sign-in</span>
            </span>
            <button
              className="btn-secondary"
              onClick={() => {
                setHrToken(null);
                router.replace("/hr/login");
              }}
            >
              Sign out
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">{children}</main>
    </div>
  );
}
