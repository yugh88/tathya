import pathlib

OUT = pathlib.Path(__file__).parent / "html"
OUT.mkdir(exist_ok=True)
CSS = (pathlib.Path(__file__).parent / "base.css").read_text()

RAIL = [
    ("overview", "", "Overview", ""),
    ("docs", "1", "Documents", "7"),
    ("evidence", "2", "Evidence", "201"),
    ("exceptions", "3", "Exceptions", "9"),
    ("analysis", "4", "Analysis", "38"),
    ("policy", "5", "Policy", "17"),
    ("outputs", "6", "Outputs", "4"),
    ("audit", "7", "Review & audit", ""),
]
DONE = {"docs", "evidence"}


def shell(active, body, role="Asha · Analyst", initials="AS", deal="Tonbo Imaging India Ltd", run="Run R-0412 · v3 · data as of 14 Oct 2026, 18:00 IST"):
    items = []
    for key, n, label, c in RAIL:
        on = " on" if key == active else ""
        num = (f'<span class="n{" done" if key in DONE else ""}">{"&#10003;" if key in DONE else n}</span>'
               if n else '<span class="n" style="border:0"></span>')
        cls = "c warn" if key == "exceptions" else "c"
        items.append(f'<a class="{on.strip()}">{num}{label}<span class="{cls}">{c}</span></a>')
    rail = "".join(items)
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="app">
 <header class="top">
  <div class="brand">TATHYA<small>IPO appraisal</small></div>
  <div class="deal"><b>{deal}</b><span class="tag">MAINBOARD</span><span class="muted small">&#9662;</span></div>
  <span class="meta">{run}</span>
  <div class="spacer"></div>
  <span class="env">ap-south-1 · public filings + synthetic limits</span>
  <button class="btn sm">New appraisal</button>
  <span class="role">{role}</span><div class="avatar">{initials}</div>
 </header>
 <nav class="rail">
  <h6>Appraisal</h6>{rail}
  <div class="div"></div>
  <h6>Deals</h6>
  <a><span class="dot" style="background:#C2883A"></span>Tonbo Imaging<span class="c">In review</span></a>
  <a><span class="dot" style="background:#9A9DA4"></span>Milestone Gears<span class="c">Extracting</span></a>
  <a><span class="dot" style="background:#2C6E49"></span>Atomberg Tech<span class="c">Approved</span></a>
 </nav>
 <main>{body}</main>
</div></body></html>"""


def write(name, active, body, **kw):
    (OUT / f"{name}.html").write_text(shell(active, body, **kw))


# ---------------------------------------------------------------- 01 overview
write("01_overview", "overview", """
<div class="head"><div><h1>Overview</h1><p>Where this appraisal stands and what needs a person next.</p></div>
<div class="spacer"></div><button class="btn">Exception report</button><button class="btn primary">Resolve 2 critical items</button></div>

<div class="banner blocked" style="margin-bottom:16px"><span class="chip blk">CONCLUSION BLOCKED</span>
<span><b>2 inputs are uncertain</b> (post-issue market cap, bank holding). The system will not state an eligibility conclusion until a reviewer resolves them.</span>
<div class="spacer"></div><button class="btn sm ghost">See why &rarr;</button></div>

<div class="grid" style="grid-template-columns:1.35fr 1fr">
 <div class="card">
  <div class="card-h"><h3>Progress</h3><span class="sub">7-stage appraisal journey</span></div>
  <table>
   <tr><th style="width:34%">Stage</th><th>Status</th><th class="r">Items</th><th>Owner</th></tr>
   <tr><td>1 · Documents & snapshots</td><td><span class="chip pass">COMPLETE</span></td><td class="r num">7 files · 3 snapshots</td><td class="muted">System</td></tr>
   <tr><td>2 · Evidence extraction</td><td><span class="chip pass">COMPLETE</span></td><td class="r num">198 / 201 found</td><td class="muted">System</td></tr>
   <tr class="sel"><td><b>3 · Exceptions</b></td><td><span class="chip rev">NEEDS REVIEW</span></td><td class="r num">9 open · 2 critical</td><td>Asha (you)</td></tr>
   <tr><td>4 · Analysis</td><td><span class="chip cond">STALE</span></td><td class="r num">38 metrics · 4 depend on open items</td><td class="muted">System</td></tr>
   <tr><td>5 · Policy checks</td><td><span class="chip blk">BLOCKED</span></td><td class="r num">7 mandatory · 10 limits</td><td class="muted">Waits on stage 3</td></tr>
   <tr><td>6 · Outputs</td><td><span class="chip nf">NOT STARTED</span></td><td class="r num">Working · IC note · 2 reports</td><td class="muted">Ravi (reviewer)</td></tr>
   <tr><td>7 · Approval</td><td><span class="chip nf">NOT STARTED</span></td><td class="r num">Maker &ne; checker</td><td class="muted">Meera (approver)</td></tr>
  </table>
 </div>

 <div class="grid" style="align-content:start">
  <div class="card"><div class="card-h"><h3>Open items</h3><span class="sub">by severity</span></div>
   <table>
    <tr><td><span class="chip fail">CRITICAL</span></td><td>Post-issue market cap: RHP and NSE snapshot disagree</td><td class="r"><span class="src">Resolve</span></td></tr>
    <tr><td><span class="chip fail">CRITICAL</span></td><td>Bank's existing holding not in CME summary</td><td class="r"><span class="src">Resolve</span></td></tr>
    <tr><td><span class="chip cond">MAJOR</span></td><td>NSE issue snapshot is 26 h old</td><td class="r"><span class="src">Refresh</span></td></tr>
    <tr><td colspan="3" class="muted small">+ 6 minor &middot; <span class="src">View all 9</span></td></tr>
   </table></div>

  <div class="card"><div class="card-h"><h3>Issue at a glance</h3><span class="sub">every value is cited</span></div>
   <div class="card-b grid g2" style="gap:12px 16px">
    <div><div class="k">Price band</div><div class="v num">&#8377;296 – 311 <span class="src">p.12</span></div></div>
    <div><div class="k">Issue size</div><div class="v num">&#8377;1,500.0 cr <span class="src">p.12</span></div></div>
    <div><div class="k">Fresh issue / OFS</div><div class="v num">&#8377;500.0 / 1,000.0 cr <span class="src">p.13</span></div></div>
    <div><div class="k">Anchor portion</div><div class="v num">&#8377;448.2 cr · 31 investors <span class="src">anchor p.2</span></div></div>
    <div><div class="k">Bidding</div><div class="v num">16 – 18 Oct 2026</div></div>
    <div><div class="k">Rating (CRISIL)</div><div class="v">A+ / Stable <span class="src">rationale p.1</span></div></div>
   </div></div>
 </div>
</div>

<div class="card" style="margin-top:16px"><div class="card-h"><h3>Evaluation readiness</h3><span class="sub">measured on this run · each figure opens its evidence</span></div>
 <div class="card-b grid g4" style="grid-template-columns:repeat(7,1fr)">
  <div><div class="k">Extraction</div><div class="v num"><b>98.5%</b> <span class="faint">≥95</span></div></div>
  <div><div class="k">Calculations</div><div class="v num"><b>38/38</b> <span class="faint">100%</span></div></div>
  <div><div class="k">Facts cited</div><div class="v num"><b>124/124</b></div></div>
  <div><div class="k">Policy tests</div><div class="v num"><b>17/17</b> run</div></div>
  <div><div class="k">Note sections</div><div class="v num"><b>9/9</b> drafted</div></div>
  <div><div class="k">Draft time</div><div class="v num"><b>53 min</b> <span class="faint">vs 10.3 h</span></div></div>
  <div><div class="k">Versions</div><div class="v num"><b>v3</b> · 14 edits</div></div>
 </div></div>
""")

# ---------------------------------------------------------------- 02 documents
write("02_documents", "docs", """
<div class="head"><div><h1>Documents & market snapshots</h1><p>Every input is registered with its owner, confidentiality and checksum before anything is read from it.</p></div>
<div class="spacer"></div><button class="btn">Add snapshot</button><button class="btn primary">Upload documents</button></div>

<div class="card">
 <div class="card-h"><h3>Document register</h3><span class="sub">7 files · source hierarchy rank shown left</span><div class="spacer"></div>
 <div class="filters"><span class="fchip on">All</span><span class="fchip">Offer documents</span><span class="fchip">Internal</span><span class="fchip">Templates</span></div></div>
 <table>
  <tr><th>Rank</th><th>Document</th><th>Type</th><th>Version / date</th><th>Source owner</th><th>Confidentiality</th><th>Parsing</th><th>Checksum (SHA-256)</th><th>Ingested</th></tr>
  <tr><td class="num">1</td><td><b>Tonbo_Imaging_RHP.pdf</b><div class="muted small">DOC-0001 · 554 pages</div></td><td>RHP</td><td class="num">RoC filed 09 Oct 2026</td><td>Issuer / BRLM</td><td><span class="chip neutral">Public</span></td><td><span class="chip pass">TEXT 552</span> <span class="chip cond">OCR 2</span></td><td class="mono">9f1c…a07e</td><td class="num small" style="white-space:nowrap">12 Dec, 13:53</td></tr>
  <tr><td class="num">2</td><td><b>NSE_issue_information.pdf</b><div class="muted small">DOC-0002 · 6 pages</div></td><td>Exchange filing</td><td class="num">15 Oct 2026</td><td>NSE</td><td><span class="chip neutral">Public</span></td><td><span class="chip pass">TEXT 6</span></td><td class="mono">41be…99c2</td><td class="num small" style="white-space:nowrap">12 Dec, 13:53</td></tr>
  <tr><td class="num">3</td><td><b>Anchor_intimation_letter.pdf</b><div class="muted small">DOC-0003 · 4 pages</div></td><td>Anchor allocation</td><td class="num">15 Oct 2026</td><td>BRLM</td><td><span class="chip neutral">Public</span></td><td><span class="chip pass">TEXT 4</span></td><td class="mono">c3d0…1b5f</td><td class="num small" style="white-space:nowrap">12 Dec, 13:53</td></tr>
  <tr><td class="num">4</td><td><b>Investment_Policy_extract.pdf</b><div class="muted small">DOC-0004 · 13 pages · scanned</div></td><td>Investment Policy</td><td class="num">Policy v0 (placeholder)</td><td>AU Treasury Risk</td><td><span class="chip fail">Restricted</span></td><td><span class="chip cond">OCR 13</span> <span class="muted small">2 low-conf.</span></td><td class="mono">77a2…e310</td><td class="num small" style="white-space:nowrap">12 Dec, 13:54</td></tr>
  <tr><td class="num">4</td><td><b>CME_summary_30Sep2026.xlsx</b><div class="muted small">DOC-0005</div></td><td>Exposure summary</td><td class="num">as on 30 Sep 2026</td><td>AU Treasury</td><td><span class="chip fail">Restricted</span></td><td><span class="chip pass">TABLE</span></td><td class="mono">0be8…54d1</td><td class="num small" style="white-space:nowrap">12 Dec, 13:54</td></tr>
  <tr><td class="num">—</td><td><b>IPO_Working_template.xlsx</b><div class="muted small">DOC-0006</div></td><td>Output template</td><td class="num">t-2.1</td><td>AU DCM</td><td><span class="chip neutral">Internal</span></td><td><span class="chip pass">MAPPED 46</span></td><td class="mono">e5f7…2a90</td><td class="num small" style="white-space:nowrap">12 Dec, 13:54</td></tr>
  <tr><td class="num">—</td><td><b>IC_Note_template.docx</b><div class="muted small">DOC-0007</div></td><td>Output template</td><td class="num">t-1.4</td><td>AU DCM</td><td><span class="chip neutral">Internal</span></td><td><span class="chip pass">MAPPED 9 sections</span></td><td class="mono">1a6b…f03c</td><td class="num small" style="white-space:nowrap">12 Dec, 13:54</td></tr>
 </table>
</div>

<div class="grid" style="grid-template-columns:1.4fr 1fr;margin-top:16px">
 <div class="card"><div class="card-h"><h3>Market snapshots</h3><span class="sub">changeable data is only used from approved, time-stamped captures</span></div>
  <table>
   <tr><th>Source</th><th>Captures</th><th>Retrieved</th><th>Age</th><th>Approved by</th><th></th></tr>
   <tr><td><b>NSE · post-anchor parameters</b></td><td>Subscription, anchor book</td><td class="num">15 Oct, 17:42 IST</td><td><span class="chip pass">2 h</span></td><td>Asha</td><td class="r"><span class="src">View capture</span></td></tr>
   <tr><td><b>NSE · issue information</b></td><td>Lot size, dates, price band</td><td class="num">14 Oct, 16:10 IST</td><td><span class="chip cond">26 h · STALE</span></td><td>Asha</td><td class="r"><button class="btn sm">Refresh</button></td></tr>
   <tr><td><b>Price band ad · Financial Express</b></td><td>Scanned advertisement</td><td class="num">12 Oct, 09:00 IST</td><td><span class="chip neutral">static</span></td><td>Asha</td><td class="r"><span class="src">View capture</span></td></tr>
  </table></div>

 <div class="card"><div class="card-h"><h3>Source hierarchy</h3><span class="sub">used to rank, never to silently overwrite</span></div>
  <div class="card-b small" style="line-height:1.9">
   <div><b class="num">1</b>&nbsp; RHP</div>
   <div><b class="num">2</b>&nbsp; Exchange, issuer or lead-manager filings</div>
   <div><b class="num">3</b>&nbsp; Anchor filing</div>
   <div><b class="num">4</b>&nbsp; Investment Policy and internal exposure</div>
   <div><b class="num">5</b>&nbsp; Approved public snapshots</div>
   <div><b class="num">6</b>&nbsp; Previous notes <span class="muted">(format reference only, never evidence)</span></div>
   <div class="muted" style="margin-top:6px;line-height:1.5">When two ranks disagree on a material value, an exception is raised and a reviewer picks the value with a reason.</div>
  </div></div>
</div>
""")

# ---------------------------------------------------------------- 03 evidence
fields = [
 ("Issuer & issue", [
  ("Price band (upper)", "&#8377;311", "per share", "RHP p.12", "pass", "VERIFIED", "99"),
  ("Fresh issue size", "&#8377;500.00 cr", "—", "RHP p.13", "pass", "VERIFIED", "99"),
  ("Offer for sale", "&#8377;1,000.00 cr", "—", "RHP p.13", "pass", "VERIFIED", "98"),
  ("Lot size", "48 shares", "—", "NSE p.2", "pass", "VERIFIED", "97"),
 ]),
 ("Restated financials", [
  ("Revenue from operations", "&#8377;612.40 cr", "FY26", "RHP p.348", "pass", "VERIFIED", "98"),
  ("EBITDA", "&#8377;141.72 cr", "FY26", "RHP p.351", "rev", "CORRECTED", "—"),
  ("Profit after tax", "&#8377;88.06 cr", "FY26", "RHP p.348", "pass", "VERIFIED", "98"),
  ("Total borrowings", "&#8377;64.31 cr", "FY26", "RHP p.346", "cond", "LOW CONF.", "71"),
  ("Net worth", "—", "FY26", "—", "nf", "NOT FOUND", "—"),
 ]),
 ("Valuation", [
  ("Post-issue market cap", "&#8377;4,812.6 cr", "at upper band", "RHP p.112", "fail", "CONFLICT", "—"),
  ("P/E at upper band", "54.6x", "FY26", "calc M-32", "neutral", "CALCULATED", "—"),
 ]),
]
rows = []
for g, fs in fields:
    rows.append(f'<tr><td colspan="4" style="background:var(--sunken);font-size:11px;font-weight:600;color:var(--muted);padding:6px 12px">{g.upper()}</td></tr>')
    for f in fs:
        sel = ' class="sel"' if f[0] == "Total borrowings" else ""
        rows.append(f'<tr{sel}><td>{f[0]}{("<div class=\"muted small\">"+f[2]+"</div>") if f[2]!="—" else ""}</td><td class="r num">{f[1]}</td>'
                    f'<td class="src">{f[3]}</td><td><span class="chip {f[4]}">{f[5]}</span></td></tr>')

write("03_evidence", "evidence", f"""
<div class="head"><div><h1>Evidence</h1><p>Each value sits next to the page it came from. Nothing is shown without a source.</p></div>
<div class="spacer"></div><div class="search">Search 201 fields…</div></div>

<div class="filters" style="margin-bottom:12px">
 <span class="fchip on">All <span class="ct">201</span></span><span class="fchip">Needs review <span class="ct">11</span></span>
 <span class="fchip">Conflicts <span class="ct">3</span></span><span class="fchip">Not found <span class="ct">3</span></span>
 <span class="fchip">Corrected <span class="ct">4</span></span><span class="fchip">Critical only</span>
 <div class="spacer"></div><span class="muted small">Units</span><span class="fchip on">&#8377; crore</span><span class="fchip">&#8377; million</span>
</div>

<div class="grid" style="grid-template-columns:440px 1fr;gap:16px;align-items:start">
 <div class="card"><table>
  <tr><th>Field</th><th class="r">Value</th><th>Source</th><th>Status</th></tr>
  {''.join(rows)}
 </table></div>

 <div class="card">
  <div class="card-h"><h3>Total borrowings</h3><span class="chip cond">LOW CONFIDENCE</span><span class="tag">CRITICAL FIELD</span>
   <div class="spacer"></div><span class="muted small">2 of 11 to review</span><button class="btn sm">&larr;</button><button class="btn sm">&rarr;</button></div>
  <div style="display:grid;grid-template-columns:1fr 270px">
   <div style="padding:14px 16px;border-right:1px solid var(--line-2)">
    <div class="muted small" style="margin-bottom:8px">RHP · Restated Statement of Assets and Liabilities · page 346 of 554 <span class="faint">· text layer</span></div>
    <div style="background:#fff;border:1px solid var(--line);border-radius:4px;padding:18px 22px;font-family:'DejaVu Serif',serif;font-size:11.5px;color:#333;height:430px;overflow:hidden">
     <div style="text-align:center;font-weight:bold;margin-bottom:4px">RESTATED STATEMENT OF ASSETS AND LIABILITIES</div>
     <div style="text-align:center;font-size:10.5px;margin-bottom:12px">(All amounts in &#8377; lakhs, unless otherwise stated)</div>
     <table style="font-size:11px">
      <tr><td style="padding:4px 6px;border-bottom:1px solid #999"><b>Particulars</b></td><td style="padding:4px 6px;border-bottom:1px solid #999;text-align:right"><b>31 Mar 2026</b></td><td style="padding:4px 6px;border-bottom:1px solid #999;text-align:right"><b>31 Mar 2025</b></td><td style="padding:4px 6px;border-bottom:1px solid #999;text-align:right"><b>31 Mar 2024</b></td></tr>
      <tr><td style="padding:4px 6px;border:0;white-space:nowrap">Non-current liabilities</td><td style="border:0"></td><td style="border:0"></td><td style="border:0"></td></tr>
      <tr><td style="padding:4px 6px 4px 18px;border:0;white-space:nowrap">(i) Borrowings</td><td style="padding:4px 6px;text-align:right;border:0;background:var(--hl);outline:2px solid var(--hl-line);outline-offset:-1px">4,118.52</td><td style="padding:4px 6px;text-align:right;border:0">3,904.10</td><td style="padding:4px 6px;text-align:right;border:0">2,870.44</td></tr>
      <tr><td style="padding:4px 6px 4px 18px;border:0;white-space:nowrap">(ii) Lease liabilities</td><td style="padding:4px 6px;text-align:right;border:0">612.08</td><td style="padding:4px 6px;text-align:right;border:0">540.77</td><td style="padding:4px 6px;text-align:right;border:0">498.19</td></tr>
      <tr><td style="padding:4px 6px;border:0;white-space:nowrap">Current liabilities</td><td style="border:0"></td><td style="border:0"></td><td style="border:0"></td></tr>
      <tr><td style="padding:4px 6px 4px 18px;border:0;white-space:nowrap">(i) Borrowings</td><td style="padding:4px 6px;text-align:right;border:0;background:var(--hl);outline:2px solid var(--hl-line);outline-offset:-1px">2,312.61</td><td style="padding:4px 6px;text-align:right;border:0">2,101.35</td><td style="padding:4px 6px;text-align:right;border:0">1,760.02</td></tr>
      <tr><td style="padding:4px 6px 4px 18px;border:0;white-space:nowrap">(ii) Trade payables</td><td style="padding:4px 6px;text-align:right;border:0">5,904.33</td><td style="padding:4px 6px;text-align:right;border:0">4,880.91</td><td style="padding:4px 6px;text-align:right;border:0">3,995.20</td></tr>
     </table>
     <div style="margin-top:14px;font-size:10.5px;color:#666">Note 18 and Note 22 form part of these restated statements…</div>
    </div>
   </div>
   <div style="padding:14px 16px">
    <div class="k">Extracted value</div><div style="font-size:20px;font-weight:600" class="num">&#8377;64.31 cr</div>
    <div class="muted small" style="margin-bottom:12px">= (4,118.52 + 2,312.61) lakhs &divide; 100 · FY26 · restated, consolidated</div>
    <div class="grid g2" style="gap:10px;margin-bottom:12px">
     <div><div class="k">Unit on page</div><div class="v">&#8377; lakhs</div></div>
     <div><div class="k">Period</div><div class="v">31 Mar 2026</div></div>
     <div><div class="k">Confidence</div><div class="v num">71% · rule + model agree</div></div>
     <div><div class="k">Why low</div><div class="v">2 lines summed</div></div>
    </div>
    <div class="k">Verbatim quote</div>
    <div class="small" style="background:var(--sunken);border:1px solid var(--line-2);border-radius:4px;padding:8px;margin-bottom:14px">"(i) Borrowings 4,118.52" · "(i) Borrowings 2,312.61"</div>
    <div style="display:flex;gap:8px;margin-bottom:10px"><button class="btn primary">Confirm</button><button class="btn">Correct value</button></div>
    <button class="btn ghost sm" style="padding:0">Add comment</button>
    <div style="border-top:1px solid var(--line-2);margin-top:12px;padding-top:10px" class="muted small">Used by: Debt / equity, Net debt, Interest cover &middot; <span class="src">3 metrics</span></div>
   </div>
  </div>
 </div>
</div>
""")

# ---------------------------------------------------------------- 04 exceptions
write("04_exceptions", "exceptions", """
<div class="head"><div><h1>Exceptions</h1><p>Anything the system will not decide on its own. Each one closes only with a reviewer's choice and reason.</p></div>
<div class="spacer"></div><button class="btn">Download exception report</button></div>

<div class="filters" style="margin-bottom:12px">
 <span class="fchip on">Open <span class="ct">9</span></span><span class="fchip">Resolved <span class="ct">14</span></span>
 <span style="width:12px"></span>
 <span class="fchip">Conflicting values <span class="ct">3</span></span><span class="fchip">Missing fields <span class="ct">3</span></span>
 <span class="fchip">Stale market data <span class="ct">1</span></span><span class="fchip">Low confidence <span class="ct">1</span></span>
 <span class="fchip">Unsupported calculation <span class="ct">1</span></span><span class="fchip">Policy breach <span class="ct">0</span></span>
</div>

<div class="grid" style="grid-template-columns:1fr 470px;align-items:start">
 <div class="card"><table>
  <tr><th>Severity</th><th>Type</th><th>Item</th><th>Blocks</th><th>Raised</th></tr>
  <tr class="sel"><td><span class="chip fail">CRITICAL</span></td><td>Conflict</td><td><b>Post-issue market cap</b><div class="muted small">RHP &#8377;4,812.6 cr vs NSE snapshot &#8377;4,798.9 cr</div></td><td class="small">Policy check 2</td><td class="num small">13:54</td></tr>
  <tr><td><span class="chip fail">CRITICAL</span></td><td>Missing</td><td><b>Bank's existing holding</b><div class="muted small">Not in CME summary as on 30 Sep 2026</div></td><td class="small">Policy check 5</td><td class="num small">13:54</td></tr>
  <tr><td><span class="chip cond">MAJOR</span></td><td>Stale</td><td><b>NSE issue information</b><div class="muted small">Snapshot 26 h old; threshold 24 h</div></td><td class="small">Lot size, dates</td><td class="num small">13:54</td></tr>
  <tr><td><span class="chip cond">MAJOR</span></td><td>Conflict</td><td><b>Anchor portion</b><div class="muted small">Anchor letter &#8377;448.2 cr vs NSE &#8377;448.0 cr</div></td><td class="small">Anchor analysis</td><td class="num small">13:54</td></tr>
  <tr><td><span class="chip cond">MAJOR</span></td><td>Unsupported calc</td><td><b>ROCE FY24</b><div class="muted small">Capital employed period not comparable</div></td><td class="small">Financial analysis</td><td class="num small">13:55</td></tr>
  <tr><td><span class="chip neutral">MINOR</span></td><td>Missing</td><td><b>Net worth FY26</b><div class="muted small">Non-critical; derivable from equity lines</div></td><td class="small">—</td><td class="num small">13:54</td></tr>
  <tr><td><span class="chip neutral">MINOR</span></td><td>Low confidence</td><td><b>Total borrowings FY26</b><div class="muted small">Sum of 2 lines, confidence 71%</div></td><td class="small">3 metrics</td><td class="num small">13:54</td></tr>
  <tr><td colspan="5" class="muted small">2 more minor</td></tr>
 </table></div>

 <div class="card">
  <div class="card-h"><h3>Resolve: Post-issue market cap</h3><span class="chip fail">CRITICAL</span></div>
  <div class="card-b">
   <div class="muted small" style="margin-bottom:10px">Sources disagree by &#8377;13.7 cr (0.28%). The policy threshold is &#8377;2,000 cr, so both values pass, but the system does not choose.</div>
   <table style="border:1px solid var(--line);border-radius:6px;margin-bottom:14px">
    <tr><th></th><th>Source</th><th>Rank</th><th class="r">Value</th></tr>
    <tr class="sel"><td><input type="radio" checked></td><td>RHP p.112<div class="muted small">Basis for offer price</div></td><td class="num">1</td><td class="r num"><b>&#8377;4,812.6 cr</b></td></tr>
    <tr><td><input type="radio"></td><td>NSE snapshot<div class="muted small">14 Oct, 16:10 · stale</div></td><td class="num">5</td><td class="r num">&#8377;4,798.9 cr</td></tr>
    <tr><td><input type="radio"></td><td>Enter another value</td><td></td><td class="r faint">—</td></tr>
   </table>
   <div class="k">Rationale (required)</div>
   <div style="border:1px solid var(--accent-line);border-radius:6px;padding:8px 10px;min-height:70px;margin-bottom:6px;box-shadow:0 0 0 3px var(--accent-weak)">RHP is the primary source; NSE figure uses pre-anchor share count. Difference does not affect check 2.</div>
   <div class="faint small" style="margin-bottom:14px">Recorded with your name, time and version. The original values are kept.</div>
   <div style="display:flex;gap:8px"><button class="btn primary">Accept RHP value</button><button class="btn">Escalate to reviewer</button></div>
   <div style="border-top:1px solid var(--line-2);margin-top:14px;padding-top:10px" class="small muted">After this: Policy check 2 re-runs · IC note section 3 and Working tab "Valuation" are marked for regeneration.</div>
  </div>
 </div>
</div>
""")

# ---------------------------------------------------------------- 05 analysis
mets = [
 ("Growth & margins", [
  ("Revenue CAGR FY24–26", "24.6%", "(612.40 / 394.22)^(1/2) − 1", "Revenue FY26, FY24", "pass", "OK"),
  ("EBITDA margin FY26", "23.1%", "EBITDA / Revenue", "141.72 / 612.40", "rev", "INPUT CORRECTED"),
  ("PAT margin FY26", "14.4%", "PAT / Revenue", "88.06 / 612.40", "pass", "OK"),
 ]),
 ("Leverage & returns", [
  ("Debt / equity FY26", "0.12x", "Total borrowings / Net worth", "64.31 / —", "nf", "INPUT MISSING"),
  ("ROE FY26", "17.9%", "PAT / avg. equity", "88.06 / 491.8", "pass", "OK"),
  ("ROCE FY24", "—", "EBIT / capital employed", "period mismatch", "fail", "NOT COMPARABLE"),
 ]),
 ("Valuation", [
  ("P/E at upper band", "54.6x", "Post-issue mcap / PAT", "4,812.6 / 88.06", "cond", "DEPENDS ON OPEN"),
  ("EV / EBITDA", "33.6x", "(mcap + debt − cash) / EBITDA", "4,812.6 + 64.3 − 113.9", "cond", "DEPENDS ON OPEN"),
 ]),
 ("Anchor & allocation", [
  ("Anchor top-5 concentration", "46.2%", "Top-5 allocation / anchor book", "207.1 / 448.2", "pass", "OK"),
  ("Proposed AU allotment", "&#8377;25.0 cr", "Bid qty × upper band", "803,858 × 311", "pass", "OK"),
 ]),
]
mrows = []
for g, ms in mets:
    mrows.append(f'<tr><td colspan="6" style="background:var(--sunken);font-size:11px;font-weight:600;color:var(--muted);padding:6px 12px">{g.upper()}</td></tr>')
    for m in ms:
        sel = ' class="sel"' if m[0].startswith("EV") else ""
        mrows.append(f'<tr{sel}><td>{m[0]}</td><td class="r num"><b>{m[1]}</b></td><td class="mono">{m[2]}</td><td class="num small">{m[3]}</td><td><span class="chip {m[4]}">{m[5]}</span></td><td class="r src">Lineage</td></tr>')

write("05_analysis", "analysis", f"""
<div class="head"><div><h1>Analysis</h1><p>Deterministic calculations on unrounded values. Every result shows its formula and where each input came from.</p></div>
<div class="spacer"></div><span class="muted small">Period basis</span><span class="fchip on">FY26</span><span class="fchip">3-year</span></div>

<div class="banner warn" style="margin-bottom:14px"><b>4 metrics depend on open exceptions.</b> They are shown, but will not appear as final in outputs until the inputs are resolved.<div class="spacer"></div><span class="src">Go to exceptions &rarr;</span></div>

<div class="grid" style="grid-template-columns:1fr 400px;align-items:start">
 <div class="card"><table>
  <tr><th>Metric</th><th class="r">Result</th><th>Formula</th><th>Inputs</th><th>Status</th><th></th></tr>
  {''.join(mrows)}
 </table></div>

 <div class="card"><div class="card-h"><h3>EV / EBITDA · lineage</h3><span class="chip cond">DEPENDS ON OPEN</span></div>
  <div class="card-b">
   <div style="font-size:20px;font-weight:600" class="num">33.6x</div>
   <div class="mono" style="margin:4px 0 14px">(4,812.6 + 64.31 − 113.92) / 141.72 = 33.61</div>
   <table style="border:1px solid var(--line);border-radius:6px">
    <tr><th>Input</th><th class="r">Value</th><th>Source</th></tr>
    <tr><td>Post-issue market cap<div class="small" style="color:var(--fail)">open conflict</div></td><td class="r num">4,812.60</td><td class="src">RHP p.112</td></tr>
    <tr><td>Total borrowings FY26</td><td class="r num">64.31</td><td class="src">RHP p.346</td></tr>
    <tr><td>Cash & equivalents FY26</td><td class="r num">113.92</td><td class="src">RHP p.347</td></tr>
    <tr><td>EBITDA FY26<div class="small" style="color:var(--rev)">corrected by Asha, v2</div></td><td class="r num">141.72</td><td class="src">RHP p.351</td></tr>
   </table>
   <div class="grid g2" style="gap:10px;margin-top:14px">
    <div><div class="k">Unit</div><div class="v">times (x)</div></div><div><div class="k">Period</div><div class="v">FY26, post-issue</div></div>
    <div><div class="k">Rounding</div><div class="v">display only, 1 dp</div></div><div><div class="k">Guards</div><div class="v">denominator &gt; 0 &#10003;</div></div>
   </div>
  </div></div>
</div>
""")

# ---------------------------------------------------------------- 06 policy
checks = [
 ("1", "Credit rating at least BBB− (stable)", "§4.2(a)", "BBB− stable", "A+ / Stable", "pass", "PASS"),
 ("2", "Post-issue market cap at least &#8377;2,000 cr", "§4.2(b)", "&#8377;2,000 cr", "&#8377;4,812.6 cr *", "rev", "MANUAL REVIEW"),
 ("3", "Profitable in each of preceding 3 years", "§4.2(c)", "PAT &gt; 0, FY24–26", "88.1 / 61.4 / 32.9", "pass", "PASS"),
 ("4", "Post-issue free float at least 10%", "§4.2(d)", "10%", "27.4%", "pass", "PASS"),
 ("5", "Bank holding below 1% post-issue", "§4.3(a)", "&lt; 1%", "input missing", "blk", "BLOCKED"),
 ("6", "Industry / group allotment within &#8377;50 cr", "§4.3(b)", "&#8377;50 cr", "&#8377;25.0 cr", "pass", "PASS"),
 ("7", "Stop-loss 5% from acquisition price", "§5.1", "5%", "trigger at &#8377;295.45", "cond", "CONDITIONAL"),
]
crow = "".join(f'<tr{" class=\"sel\"" if c[0]=="5" else ""}><td class="num muted">{c[0]}</td><td>{c[1]}</td><td class="src">{c[2]}</td><td class="num">{c[3]}</td><td class="num">{c[4]}</td><td><span class="chip {c[5]}">{c[6]}</span></td></tr>' for c in checks)
limits = [
 ("Single issuer limit", "&#8377;25.0 / 50.0 cr", 50, ""),
 ("Annual IPO investment limit (FY27)", "&#8377;312.5 / 400.0 cr", 78, "w"),
 ("Capital market exposure (incl. this bid)", "&#8377;1,742 / 1,900 cr", 92, "d"),
 ("Sector: defence electronics", "&#8377;61.0 / 150.0 cr", 41, ""),
]
lrow = "".join(f'<tr><td>{l[0]}</td><td class="r num">{l[1]}</td><td style="width:180px"><div class="bar"><i class="{l[3]}" style="width:{l[2]}%"></i></div></td><td class="r num">{100-l[2]}% headroom</td></tr>' for l in limits)

write("06_policy", "policy", f"""
<div class="head"><div><h1>Policy checks</h1><p>Rules come from the Investment Policy with exact clause references. The system reports; it never concludes when inputs are uncertain.</p></div>
<div class="spacer"></div><span class="tag">POLICY v0 · SYNTHETIC LIMITS</span><button class="btn">Re-run checks</button></div>

<div class="banner blocked" style="margin-bottom:14px"><span class="chip blk">NO AUTOMATED CONCLUSION</span><span>Check 5 has a missing input and check 2 has an unresolved source conflict. Status will update when both close.</span></div>

<div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Mandatory checks</h3><span class="sub">4 pass · 1 conditional · 1 manual review · 1 blocked</span></div>
 <table><tr><th style="width:30px">#</th><th>Rule</th><th>Clause</th><th>Threshold</th><th>Actual</th><th>Status</th></tr>{crow}</table>
 <div class="card-b small muted" style="border-top:1px solid var(--line-2)">* value under exception E-01. Reviewer note on check 7: stop-loss applies from acquisition price on allotment; monitoring set up in Treasury system, not here.</div>
</div>

<div class="card"><div class="card-h"><h3>Limits, utilisation and headroom</h3><span class="sub">from CME summary as on 30 Sep 2026, including this proposed bid</span></div>
 <table><tr><th>Limit</th><th class="r">Used / limit</th><th>Utilisation</th><th class="r">Headroom</th></tr>{lrow}</table>
</div>
""")

# ---------------------------------------------------------------- 07 outputs (IC note)
write("07_outputs", "outputs", """
<div class="head"><div><h1>Outputs</h1><p>Drafts built from the approved templates. Facts, calculations and written narrative are labelled differently and every fact carries its page.</p></div>
<div class="spacer"></div><button class="btn">Regenerate stale sections (2)</button><button class="btn primary">Send for approval</button></div>

<div class="grid g4" style="margin-bottom:16px">
 <div class="card card-b"><div class="k">IC Note draft</div><div class="v"><b>v3</b> · 9 sections · 2 stale</div><div class="small" style="margin-top:6px"><span class="src">Word</span> · <span class="src">PDF</span></div></div>
 <div class="card card-b"><div class="k">IPO Working</div><div class="v"><b>v3</b> · 12 tabs · live formulas</div><div class="small" style="margin-top:6px"><span class="src">Excel</span></div></div>
 <div class="card card-b"><div class="k">Exception report</div><div class="v"><b>9 open</b> · 14 resolved</div><div class="small" style="margin-top:6px"><span class="src">PDF</span> · <span class="src">CSV</span></div></div>
 <div class="card card-b"><div class="k">Audit trail</div><div class="v"><b>62 events</b> · hash-chained</div><div class="small" style="margin-top:6px"><span class="src">CSV</span></div></div>
</div>

<div class="grid" style="grid-template-columns:290px 1fr;align-items:start">
 <div class="card"><div class="card-h"><h3>IC Note sections</h3></div>
  <table>
   <tr><td>1 Executive summary</td><td class="r"><span class="chip pass">OK</span></td></tr>
   <tr><td>2 Company & industry</td><td class="r"><span class="chip pass">OK</span></td></tr>
   <tr class="sel"><td><b>3 Issue details</b></td><td class="r"><span class="chip cond">STALE</span></td></tr>
   <tr><td>4 Financial analysis</td><td class="r"><span class="chip rev">IN REVIEW</span></td></tr>
   <tr><td>5 Strengths</td><td class="r"><span class="chip pass">OK</span></td></tr>
   <tr><td>6 Risks</td><td class="r"><span class="chip pass">OK</span></td></tr>
   <tr><td>7 Valuation</td><td class="r"><span class="chip cond">STALE</span></td></tr>
   <tr><td>8 Anchor assessment</td><td class="r"><span class="chip pass">OK</span></td></tr>
   <tr><td>9 Compliance & recommendation</td><td class="r"><span class="chip blk">BLOCKED</span></td></tr>
  </table></div>

 <div class="card">
  <div class="card-h"><h3>3 · Issue details</h3><span class="chip cond">STALE</span><span class="muted small">market cap changed after exception E-01</span><div class="spacer"></div>
   <span class="small muted" style="display:flex;gap:12px;align-items:center"><span><span class="dot" style="background:#27467A"></span> Extracted fact</span><span><span class="dot" style="background:#2C6E49"></span> Calculated</span><span><span class="dot" style="background:#B07A1E"></span> AI narrative</span></span>
   <button class="btn sm">Regenerate section</button></div>
  <div class="card-b" style="padding:20px 28px;font-size:13.5px;line-height:1.75;max-width:900px">
   <p style="margin-bottom:12px"><span style="border-bottom:2px solid #27467A">Tonbo Imaging India Limited is offering equity shares at a price band of &#8377;296–311 per share</span><sup class="src"> RHP p.12</sup>, <span style="border-bottom:2px solid #27467A">comprising a fresh issue of &#8377;500.00 cr and an offer for sale of &#8377;1,000.00 cr</span><sup class="src"> RHP p.13</sup>. <span style="border-bottom:2px solid #2C6E49">At the upper band the post-issue market capitalisation is &#8377;4,812.6 cr</span><sup class="src"> calc M-31</sup>.</p>
   <p style="margin-bottom:12px"><span style="border-bottom:2px solid #27467A">The minimum bid is 48 shares</span><sup class="src"> NSE p.2</sup>; <span style="border-bottom:2px solid #27467A">the anchor portion of &#8377;448.2 cr was allotted to 31 investors on 15 October 2026</span><sup class="src"> Anchor p.2</sup>.</p>
   <p style="background:#FBF5E9;border-left:2px solid #B07A1E;padding:6px 10px;margin-bottom:12px"><span class="tag" style="margin-right:6px">AI NARRATIVE · NOT A FACT</span>The issue is weighted towards secondary sale, with two-thirds of proceeds going to selling shareholders rather than the company.</p>
   <div class="muted small" style="border-top:1px solid var(--line-2);padding-top:10px">Reviewer status: <b>Draft</b> · Not applicable for this issue: Market maker (mainboard) — marked N/A in Working</div>
  </div>
  <div style="display:flex;gap:8px;padding:12px 16px;border-top:1px solid var(--line-2)"><button class="btn">Comment</button><button class="btn">Edit narrative</button><div class="spacer"></div><button class="btn primary">Mark section reviewed</button></div>
 </div>
</div>
""", role="Ravi · Reviewer", initials="RV")

# ---------------------------------------------------------------- 08 audit
write("08_audit", "audit", """
<div class="head"><div><h1>Review & audit</h1><p>Who changed what, from which page, and why. Source data is never overwritten; every change is a new version.</p></div>
<div class="spacer"></div><button class="btn">Export audit log (CSV)</button><button class="btn primary">Approve v3 for IC</button></div>

<div class="grid" style="grid-template-columns:300px 1fr;align-items:start">
 <div class="grid" style="align-content:start">
  <div class="card"><div class="card-h"><h3>Approval</h3></div>
   <div class="card-b small" style="line-height:2">
    <div style="display:flex"><span>Maker</span><span class="spacer"></span><b>Asha</b>&nbsp;<span class="chip pass">SUBMITTED</span></div>
    <div style="display:flex"><span>Checker</span><span class="spacer"></span><b>Ravi</b>&nbsp;<span class="chip pass">REVIEWED</span></div>
    <div style="display:flex"><span>Approver</span><span class="spacer"></span><b>Meera</b>&nbsp;<span class="chip rev">PENDING</span></div>
    <div class="muted" style="line-height:1.5;margin-top:6px">Approval is disabled for anyone who edited this version. Enforced by the server, not just this screen.</div>
   </div></div>
  <div class="card"><div class="card-h"><h3>Versions</h3></div>
   <table>
    <tr class="sel"><td><b>v3</b><div class="muted small">12 Dec 15:20 · Ravi</div></td><td class="small">Market cap resolved; sections 3, 7 regenerated</td></tr>
    <tr><td><b>v2</b><div class="muted small">12 Dec 14:41 · Asha</div></td><td class="small">EBITDA corrected; 3 fields confirmed</td></tr>
    <tr><td><b>v1</b><div class="muted small">12 Dec 13:55 · System</div></td><td class="small">First draft from run R-0412</td></tr>
   </table>
   <div class="card-b" style="border-top:1px solid var(--line-2)"><button class="btn sm">Compare v2 &rarr; v3</button></div></div>
 </div>

 <div class="card">
  <div class="card-h"><h3>Audit log</h3><span class="sub">62 events · chain intact</span><div class="spacer"></div>
   <div class="filters"><span class="fchip on">All</span><span class="fchip">Corrections</span><span class="fchip">Resolutions</span><span class="fchip">Approvals</span><span class="fchip">System</span></div></div>
  <table>
   <tr><th>Time</th><th>Actor</th><th>Action</th><th>Field / object</th><th>Source</th><th class="r">Before</th><th class="r">After</th><th>Rationale</th><th>Ver.</th></tr>
   <tr><td class="num small">15:20:04</td><td>Ravi</td><td>Regenerated</td><td>IC note §3, §7</td><td class="muted">—</td><td class="r muted">—</td><td class="r muted">—</td><td class="small">After E-01 resolution</td><td>v3</td></tr>
   <tr class="sel"><td class="num small">15:18:47</td><td>Ravi</td><td>Resolved conflict</td><td>Post-issue market cap</td><td class="src">RHP p.112</td><td class="r num small">4,812.6 | 4,798.9</td><td class="r num"><b>4,812.6</b></td><td class="small">RHP primary; NSE uses pre-anchor count</td><td>v3</td></tr>
   <tr><td class="num small">14:41:10</td><td>Asha</td><td>Corrected</td><td>EBITDA FY26</td><td class="src">RHP p.351</td><td class="r num">139.08</td><td class="r num"><b>141.72</b></td><td class="small">Model omitted other income adj. per note 31</td><td>v2</td></tr>
   <tr><td class="num small">14:38:22</td><td>Asha</td><td>Confirmed</td><td>Total borrowings FY26</td><td class="src">RHP p.346</td><td class="r num">64.31</td><td class="r num">64.31</td><td class="small">Both lines checked</td><td>v2</td></tr>
   <tr><td class="num small">14:30:51</td><td>Asha</td><td>Comment</td><td>Risk factor 14</td><td class="src">RHP p.41</td><td class="r muted">—</td><td class="r muted">—</td><td class="small">Customer concentration worth a line in §6</td><td>v1</td></tr>
   <tr><td class="num small">13:55:02</td><td>System</td><td>Draft created</td><td>Run R-0412</td><td class="muted">7 docs</td><td class="r muted">—</td><td class="r muted">—</td><td class="small">Templates t-2.1, t-1.4</td><td>v1</td></tr>
   <tr><td class="num small">13:53:40</td><td>System</td><td>Ingested</td><td>DOC-0001…0007</td><td class="muted">checksums</td><td class="r muted">—</td><td class="r muted">—</td><td class="small">Restricted docs visible to DCM role only</td><td>v1</td></tr>
  </table>
 </div>
</div>
""", role="Meera · Approver", initials="MG")

# ---------------------------------------------------------------- 09 new appraisal
write("09_new_appraisal", "", """
<div class="head"><div><h1>New appraisal · Milestone Gears Ltd</h1><p>Uploaded 14:02 · run R-0418 · the existing Tonbo appraisal is untouched.</p></div>
<div class="spacer"></div><button class="btn">Cancel run</button></div>

<div class="grid" style="grid-template-columns:420px 1fr;align-items:start">
 <div class="card"><div class="card-h"><h3>Pipeline</h3><span class="sub">1 min 48 s so far</span></div>
  <table>
   <tr><td><span class="chip pass">DONE</span></td><td>Register & checksum<div class="muted small">3 files · 612 pages</div></td><td class="r num small">2 s</td></tr>
   <tr><td><span class="chip pass">DONE</span></td><td>Parse & OCR<div class="muted small">608 text · 4 OCR</div></td><td class="r num small">9 s</td></tr>
   <tr><td><span class="chip pass">DONE</span></td><td>Locate sections<div class="muted small">31 of 33 sections mapped</div></td><td class="r num small">3 s</td></tr>
   <tr class="sel"><td><span class="chip rev">RUNNING</span></td><td><b>Extract & verify</b><div style="margin-top:6px" class="bar"><i style="width:64%"></i></div><div class="muted small" style="margin-top:4px">83 of 129 fields checked</div></td><td class="r num small">1 m 34 s</td></tr>
   <tr><td><span class="chip nf">QUEUED</span></td><td>Calculate</td><td></td></tr>
   <tr><td><span class="chip nf">QUEUED</span></td><td>Policy checks</td><td></td></tr>
   <tr><td><span class="chip nf">QUEUED</span></td><td>Draft outputs</td><td></td></tr>
  </table></div>

 <div class="card"><div class="card-h"><h3>Coverage so far</h3><span class="sub">values appear as they are verified against their page</span></div>
  <div class="card-b grid g4" style="border-bottom:1px solid var(--line-2)">
   <div><div class="k">Verified</div><div style="font-size:22px;font-weight:600" class="num">61</div></div>
   <div><div class="k">Needs review</div><div style="font-size:22px;font-weight:600;color:var(--rev)" class="num">14</div></div>
   <div><div class="k">Not found</div><div style="font-size:22px;font-weight:600;color:var(--muted)" class="num">8</div></div>
   <div><div class="k">Remaining</div><div style="font-size:22px;font-weight:600;color:var(--faint)" class="num">46</div></div>
  </div>
  <table>
   <tr><th>Field</th><th class="r">Value</th><th>Source</th><th>Status</th><th></th></tr>
   <tr><td>Price band (upper)</td><td class="r num">&#8377;222</td><td class="src">RHP p.9</td><td><span class="chip pass">VERIFIED</span></td><td></td></tr>
   <tr><td>Revenue from operations FY26</td><td class="r num">&#8377;1,046.3 cr</td><td class="src">RHP p.287</td><td><span class="chip pass">VERIFIED</span></td><td></td></tr>
   <tr><td>Total borrowings FY26</td><td class="r num">&#8377;212.8 cr</td><td class="src">RHP p.285</td><td><span class="chip rev">REVIEW</span></td><td class="r small muted">consistency check failed</td></tr>
   <tr><td>Promoter holding post-issue</td><td class="r faint">—</td><td class="faint">—</td><td><span class="chip nf">NOT FOUND</span></td><td class="r"><button class="btn sm">Search with model</button></td></tr>
   <tr><td>Objects of the issue (total)</td><td class="r faint">—</td><td class="faint">—</td><td><span class="chip nf">NOT FOUND</span></td><td class="r"><button class="btn sm">Search with model</button></td></tr>
  </table>
  <div class="card-b small muted" style="border-top:1px solid var(--line-2)">"Search with model" sends only the public RHP pages for that field. Anything it returns goes to review with its quote; it is never auto-verified.</div>
 </div>
</div>
""", deal="Milestone Gears Ltd", run="Run R-0418 · v0 · processing")
print("built", len(list(OUT.glob("*.html"))))
