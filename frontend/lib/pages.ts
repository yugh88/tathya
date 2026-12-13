// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useQuery, type QueryClient } from "@tanstack/react-query";
import { api, blobUrl, rq } from "./api";

/** Page images are rendered once on the server at two sizes and cached there; here each is fetched once per session. */
export type PageSize = "s" | "l";
const imgKey = (run: string, doc: string, page: number, size: PageSize) => ["page-img", run, doc, page, size] as const;
const metaKey = (run: string, doc: string, page: number) => ["page-meta", run, doc, page] as const;
const fetchImg = (run: string, doc: string, page: number, size: PageSize) => blobUrl(rq(`/api/docs/${doc}/pages/${page}.png?size=${size}`, run));
const fetchMeta = (run: string, doc: string, page: number) => api<{ width: number; height: number }>(rq(`/api/docs/${doc}/pages/${page}`, run));

export function usePage(run: string, doc: string | undefined, page: number | undefined, size: PageSize = "l") {
  const on = !!doc && !!page;
  const img = useQuery({ queryKey: imgKey(run, doc || "", page || 0, size), queryFn: () => fetchImg(run, doc!, page!, size), enabled: on, staleTime: Infinity, gcTime: 30 * 60_000, retry: false });
  const meta = useQuery({ queryKey: metaKey(run, doc || "", page || 0), queryFn: () => fetchMeta(run, doc!, page!), enabled: on, staleTime: Infinity, retry: false });
  return { url: img.data, dims: meta.data, error: img.error || meta.error, loading: on && (img.isPending || meta.isPending) };
}

export function prefetchPage(qc: QueryClient, run: string, src?: { doc_id?: string; page?: number }, size: PageSize = "l") {
  if (!src?.doc_id || !src.page) return;
  qc.prefetchQuery({ queryKey: imgKey(run, src.doc_id, src.page, size), queryFn: () => fetchImg(run, src.doc_id!, src.page!, size), staleTime: Infinity });
  qc.prefetchQuery({ queryKey: metaKey(run, src.doc_id, src.page), queryFn: () => fetchMeta(run, src.doc_id!, src.page!), staleTime: Infinity });
}
