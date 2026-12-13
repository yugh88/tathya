import "@fontsource-variable/inter";
import "./tokens.css";
import "./globals.css";
import "./shell.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "TATHYA – IPO appraisal (prototype)",
  description: "Prototype – not an official AU Bank product. Cited extraction, deterministic calculation, clause-referenced policy tests.",
  robots: { index: false, follow: false },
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
