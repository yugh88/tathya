"use client";
import Link from "next/link";
import { Avatar, Footer } from "./Workspace";

/** Pages outside a workspace (the workspace list, a new analysis): the same top bar and footer, no rail. */
export function Frame({ children }: { children: React.ReactNode }) {
  return (
    <div className="frame">
      <header className="topbar glass">
        <Link href="/" className="wordmark">TATHYA<small lang="hi">तथ्य</small><span className="sr-only">: all IPO workspaces</span></Link>
        <span className="right" />
        <Avatar />
      </header>
      <main className="plain" id="main" tabIndex={-1}><div className="page">{children}</div></main>
      <Footer />
    </div>
  );
}
