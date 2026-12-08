import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "TATHYA – IPO note & working (prototype)",
  description: "Prototype – not an official AU Bank product. Cited extraction, deterministic calculation, clause-referenced policy tests.",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body><a href="#main" className="sr-only">Skip to content</a>{children}</body>
    </html>
  );
}
