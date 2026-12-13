# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Create the default IC-note template (styles, header, footer). A real AU sample can replace it via config/tathya.yaml."""
import pathlib

from docx import Document
from docx.shared import Cm, Pt, RGBColor

ROOT = pathlib.Path(__file__).resolve().parents[1]
d = Document()
st = d.styles["Normal"]
st.font.name, st.font.size = "Calibri", Pt(10)
for name, size in (("Title", 20), ("Heading 1", 14), ("Heading 2", 12)):
    s = d.styles[name]
    s.font.name, s.font.size, s.font.color.rgb = "Cambria", Pt(size), RGBColor(0x1E, 0x2A, 0x5A)
sec = d.sections[0]
sec.left_margin = sec.right_margin = Cm(2)
sec.top_margin = sec.bottom_margin = Cm(1.8)
sec.header.paragraphs[0].text = "TATHYA · IC Note DRAFT · Prototype – not an official AU Bank product · Confidential when populated with internal data"
sec.footer.paragraphs[0].text = "Every number is cited to file and page or computed by the TATHYA Decimal engine. Recommendation fields are human-only."
for p in (sec.header.paragraphs[0], sec.footer.paragraphs[0]):
    for r in p.runs:
        r.font.size = Pt(7.5)
        r.font.color.rgb = RGBColor(0x5B, 0x64, 0x78)
d.add_paragraph("")
out = ROOT / "templates" / "ic_note_template.docx"
d.save(out)
print("wrote", out)
