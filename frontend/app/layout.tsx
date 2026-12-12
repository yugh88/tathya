import "./tokens.css";
import "./globals.css";
import "./workspace.css";
import type { Metadata } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";

const jakarta = Plus_Jakarta_Sans({ subsets: ["latin"], weight: ["400", "500", "600", "700"], variable: "--font-jakarta", display: "swap" });

export const metadata: Metadata = {
  title: "TATHYA – IPO note & working (prototype)",
  description: "Prototype – not an official AU Bank product. Cited extraction, deterministic calculation, clause-referenced policy tests.",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={jakarta.variable}>
      <body>
        <a href="#main" className="sr-only skip">Skip to content</a>
        <div className="blobs" aria-hidden="true"><i className="b1" /><i className="b2" /><i className="b3" /></div>
        {children}
      </body>
    </html>
  );
}
