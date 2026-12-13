// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
import "@fontsource-variable/inter";
import "./tokens.css";
import "./globals.css";
import "./shell.css";
import type { Metadata } from "next";
import { OWNER, OWNER_ID, SOURCE } from "@/lib/owner";

export const metadata: Metadata = {
  title: "TATHYA – IPO appraisal (prototype)",
  description: "Prototype – not an official AU Bank product. Cited extraction, deterministic calculation, clause-referenced policy tests.",
  robots: { index: false, follow: false },
  authors: [{ name: OWNER, url: SOURCE }],
  creator: OWNER,
  other: { copyright: "TATHYA (c) 2026 Yugh Juneja. All rights reserved.", "tathya-owner": OWNER_ID, "tathya-source": SOURCE },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a href="#main" className="sr-only skip">Skip to content</a>
        {children}
      </body>
    </html>
  );
}
