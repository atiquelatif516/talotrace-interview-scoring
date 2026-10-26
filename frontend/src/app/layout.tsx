import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Interview scoring",
  description: "Candidate interview answers with suggested scores for HR",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col bg-slate-50 text-slate-900">{children}</body>
    </html>
  );
}
