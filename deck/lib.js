// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
// Deck frame: theme, layouts, data access and drawing helpers for the TATHYA deck.
const fs = require("fs");
const path = require("path");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");

const ROOT = path.resolve(__dirname, "..");
const RUN = JSON.parse(fs.readFileSync(path.join(ROOT, "var/runs/latest.json"), "utf8"));
const EVAL = JSON.parse(fs.readFileSync(path.join(ROOT, "eval/metrics.json"), "utf8"));

const THEME = {
  name: "TATHYA",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B2335", lt1: "FFFFFF", dk2: "1E2A5A", lt2: "F2F4F9",
    accent1: "1E2A5A", accent2: "E8A33D", accent3: "187A4F", accent4: "C2362B", accent5: "6B46C1", accent6: "2563C9",
    hlink: "2563C9", folHlink: "6B46C1",
  },
};
const HEX = THEME.colors;
const MUTED = "5B6478";

function met(id) {
  const m = RUN.metrics.find((x) => x.metric_id === id);
  if (!m) throw new Error("metric missing: " + id);
  return m;
}
function fact(id) {
  const f = RUN.facts[id];
  if (!f) throw new Error("fact missing: " + id);
  return f;
}
function pageOf(id) {
  const f = fact(id);
  return f.source ? `${f.source.file.replace(/_.*$/, "")} p.${f.source.page}` : "n/a";
}
const crore = (rupees) => Number(rupees) / 1e7; // display-unit conversion only

async function icon(Comp, hex, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + hex, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).resize(size, size).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

function defineLayouts(pres) {
  const C = pres.SchemeColor;
  const footer = (dark) => ({
    text: {
      text: "TATHYA · AUreka 2026 · UC2  |  Prototype – not an official AU Bank product",
      options: { x: 0.6, y: 7.05, w: 9, h: 0.3, fontSize: 10, color: dark ? C.background2 : MUTED, margin: 0 },
    },
  });
  pres.defineSlideMaster({
    title: "CONTENT",
    background: { color: C.background1 },
    margin: [0.4, 0.6, 0.6, 0.6],
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.3, w: 12.1, h: 0.85, fontSize: 32, bold: true,
        color: C.text2, valign: "middle", margin: 0 }, text: "" } },
      footer(false),
    ],
    slideNumber: { x: 12.3, y: 7.05, w: 0.5, h: 0.3, fontSize: 10, color: MUTED },
  });
  pres.defineSlideMaster({
    title: "DARK",
    background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.3, w: 12.1, h: 0.85, fontSize: 32, bold: true,
        color: C.background1, valign: "middle", margin: 0 }, text: "" } },
      footer(true),
    ],
    slideNumber: { x: 12.3, y: 7.05, w: 0.5, h: 0.3, fontSize: 10, color: C.background2 },
  });
}

// ---------- drawing helpers (all scheme colours; hex only where pptxgenjs requires it) ----------
function card(pres, slide, x, y, w, h, opt = {}) {
  const C = pres.SchemeColor;
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: 0.08, fill: { color: opt.fill || C.background2 },
    line: { color: opt.line || opt.fill || C.background2, width: opt.lineW || 0.75 },
    shadow: opt.shadow ? { type: "outer", color: "1B2335", opacity: 0.12, blur: 6, offset: 2, angle: 90 } : undefined,
    objectName: opt.name || "card",
  });
}

function text(slide, t, x, y, w, h, o = {}) {
  slide.addText(t, { x, y, w, h, isTextBox: true, margin: o.margin ?? 0, valign: o.valign || "top", fontSize: o.size || 14,
    bold: !!o.bold, italic: !!o.italic, color: o.color, align: o.align || "left", fontFace: o.font,
    paraSpaceAfter: o.paraAfter, objectName: o.name, fit: o.fit, lineSpacingMultiple: o.lsm });
}

function pill(pres, slide, label, x, y, w, color, o = {}) {
  const C = pres.SchemeColor;
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: o.h || 0.32, rectRadius: 0.16, fill: { color },
    line: { color }, objectName: "pill" });
  slide.addText(label, { x, y, w, h: o.h || 0.32, isTextBox: true, margin: 0, fontSize: o.size || 11, bold: true,
    color: o.textColor || C.background1, align: "center", valign: "middle" });
}

function stat(pres, slide, x, y, w, big, label, color, o = {}) {
  const C = pres.SchemeColor;
  text(slide, big, x, y, w, o.bigH || 0.85, { size: o.bigSize || 40, bold: true, color: color || C.text2, font: "Cambria",
    valign: "bottom" });
  text(slide, label, x, y + (o.bigH || 0.85) + 0.05, w, o.labelH || 0.6, { size: o.labelSize || 13, color: o.labelColor || MUTED });
}

module.exports = { THEME, HEX, MUTED, RUN, EVAL, ROOT, met, fact, pageOf, crore, icon, defineLayouts, card, text, pill, stat };
