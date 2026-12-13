// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useEffect, useRef, useState } from "react";
import { usePage, type PageSize } from "@/lib/pages";

/** A source page at a fixed aspect ratio (no layout shift), lazily loaded, with the stored coordinates highlighted.
 *  With a highlight it opens zoomed onto the cited region; "Whole page" shows all of it. */
export function PageView({ run, src, size = "l", alt, boxes, height = 560 }: {
  run: string; src?: { doc_id?: string; page?: number; bbox?: number[] | null; file?: string }; size?: PageSize; alt?: string; boxes?: number[][]; height?: number;
}) {
  const { url, dims, error } = usePage(run, src?.doc_id, src?.page, size);
  const marks = boxes || (src?.bbox ? [src.bbox] : []);
  const [zoom, setZoom] = useState(marks.length ? 2.2 : 1);
  const box = useRef<HTMLDivElement>(null);
  const ratio = dims ? dims.height / dims.width : 1.414;
  useEffect(() => { // centre the first highlight in view
    const el = box.current;
    if (!el || !dims || !marks.length) return;
    const b = marks[0], w = el.clientWidth * zoom, h = w * ratio;
    el.scrollLeft = Math.max(0, ((b[0] + b[2]) / 2 / dims.width) * w - el.clientWidth / 2);
    el.scrollTop = Math.max(0, ((b[1] + b[3]) / 2 / dims.height) * h - el.clientHeight / 2);
  }, [dims, zoom, ratio]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!src?.page) return <div className="pageph empty" style={{ height }}><b>No source page.</b>This value was not located in the documents, and is never estimated.</div>;
  if (error) return <div className="pageph empty" style={{ height }}><b>Page not shown.</b>{(error as Error).message}</div>;
  return (
    <div>
      <div ref={box} className="pagescroll" style={{ height: zoom === 1 ? undefined : height }} data-testid="page">
        <div className="pagebox" style={{ aspectRatio: `1 / ${ratio}`, width: `${zoom * 100}%` }}>
          {url && dims ? (
            <>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={url} alt={alt || `${src.file} page ${src.page}`} decoding="async" />
              {marks.map((b, i) => (
                <div key={i} className="hl" data-testid="highlight" style={{
                  left: `${(b[0] / dims.width) * 100}%`, top: `${(b[1] / dims.height) * 100}%`,
                  width: `${((b[2] - b[0]) / dims.width) * 100}%`, height: `${((b[3] - b[1]) / dims.height) * 100}%` }} />
              ))}
            </>
          ) : <div className="sk" style={{ position: "absolute", inset: 0 }} aria-label="Loading page" />}
        </div>
      </div>
      {marks.length > 0 && (
        <div className="row xs" style={{ marginTop: 6, gap: 6 }} role="group" aria-label="Page zoom">
          <button className="fchip" aria-pressed={zoom > 1} onClick={() => setZoom(2.2)}>Zoom to value</button>
          <button className="fchip" aria-pressed={zoom === 1} onClick={() => setZoom(1)}>Whole page</button>
        </div>
      )}
    </div>
  );
}
