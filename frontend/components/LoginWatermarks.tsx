// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
// Sign-in background: faint line drawings of market motifs (listing bell, bull, candlesticks, rupee coin, rising chart,
// prospectus pages, verified shield). Original drawings, no third-party marks or emblems. Decorative only: hidden from
// assistive technology and from pointer events.

import type { ReactElement } from "react";

const ICONS: Record<string, ReactElement> = {
  bell: (
    <g>
      <circle cx="50" cy="9" r="4" />
      <path d="M50 13 V22" />
      <path d="M28 72 C28 42 34 24 50 24 C66 24 72 42 72 72 Z" />
      <path d="M20 72 H80" />
      <circle cx="50" cy="81" r="6" />
      <path d="M16 36 Q9 47 16 58 M84 36 Q91 47 84 58 M8 30 Q-2 47 8 64 M92 30 Q102 47 92 64" />
    </g>
  ),
  bull: (
    <g>
      <path d="M38 40 C26 40 14 34 12 18 C20 28 30 30 40 32" />
      <path d="M62 40 C74 40 86 34 88 18 C80 28 70 30 60 32" />
      <path d="M38 36 C44 32 56 32 62 36 L64 62 C62 80 38 80 36 62 Z" />
      <path d="M38 44 L24 48 L37 53 M62 44 L76 48 L63 53" />
      <circle cx="44" cy="68" r="2.5" /><circle cx="56" cy="68" r="2.5" />
      <path d="M44 52 L47 56 M56 52 L53 56" />
    </g>
  ),
  candles: (
    <g>
      <path d="M14 20 V80" /><rect x="8" y="34" width="12" height="30" rx="1.5" />
      <path d="M36 10 V70" /><rect x="30" y="22" width="12" height="34" rx="1.5" />
      <path d="M58 30 V92" /><rect x="52" y="44" width="12" height="32" rx="1.5" />
      <path d="M80 6 V60" /><rect x="74" y="14" width="12" height="30" rx="1.5" />
    </g>
  ),
  coin: (
    <g>
      <circle cx="50" cy="50" r="42" /><circle cx="50" cy="50" r="34" />
      <path d="M36 30 H64 M36 40 H64 M42 30 C58 30 60 52 42 52 H38 L60 72" />
    </g>
  ),
  chart: (
    <g>
      <path d="M8 92 H94 M8 92 V8" />
      <path d="M8 74 H94 M8 56 H94 M8 38 H94" strokeDasharray="3 5" />
      <path d="M12 80 L32 62 L48 70 L68 42 L88 24" />
      <path d="M77 22 L88 24 L86 35" />
    </g>
  ),
  pages: (
    <g>
      <rect x="22" y="14" width="58" height="76" rx="3" />
      <path d="M14 24 V96 H70" />
      <path d="M32 30 H70 M32 40 H70 M32 50 H62 M32 60 H70 M32 70 H56" />
    </g>
  ),
  shield: (
    <g>
      <path d="M50 8 L84 20 V46 C84 70 68 86 50 94 C32 86 16 70 16 46 V20 Z" />
      <path d="M34 50 L46 62 L68 38" />
    </g>
  ),
};

// [icon, x, y, size, rotation, opacity] in a 1440 x 900 frame; several sit half off the edge on purpose.
const PLACED: [string, number, number, number, number, number][] = [
  ["bell", 630, 40, 180, -12, 0.9],
  ["candles", 1290, 40, 230, 0, 0.8],
  ["shield", 980, -40, 170, 8, 0.55],
  ["bull", -120, 690, 300, -6, 0.75],
  ["coin", 660, 640, 210, 10, 0.7],
  ["chart", 1180, 660, 300, 0, 0.8],
  ["pages", 330, 180, 150, 9, 0.5],
];

export default function LoginWatermarks() {
  return (
    <svg className="login-wm" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">
      {PLACED.map(([k, x, y, s, r, o]) => (
        <g key={k} transform={`translate(${x} ${y}) rotate(${r} ${s / 2} ${s / 2}) scale(${s / 100})`} opacity={o}
           fill="none" stroke="currentColor" strokeWidth={1.6 * (100 / s) * 1.6} strokeLinecap="round" strokeLinejoin="round">
          {ICONS[k]}
        </g>
      ))}
    </svg>
  );
}
