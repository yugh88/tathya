#!/usr/bin/env bash
# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
# Re-creates inputs/public/ from official public sources (snapshots, one request each).
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-backend/.venv/bin/python}
s() { $PY scripts/snapshot.py "$@" >/dev/null && echo "ok  $2"; }
s "https://www.sebi.gov.in/sebi_data/attachdocs/oct-2026/1791778947564.pdf" tonbo_RHP_2026-10-10_SEBI.pdf --kind rhp --source-owner "SEBI (issuer filing)"
s "https://live.jmfl.com/od/UploadedFiles/CA86AB52-0D43-437A-8D1C-6E475C6CEF01.pdf" tonbo_jmfl_CA86AB52.pdf --kind rhp_copy --source-owner "JM Financial (BRLM)"
s "https://www.sebi.gov.in/sebi_data/commondocs/oct-2026/Tonbo%20Imaging%20India%20Limited-Abridged%20Prospectus_p.pdf" tonbo_abridged_prospectus_SEBI.pdf --kind abridged_prospectus --source-owner "SEBI (issuer filing)"
s 'https://www.bseindia.com/downloads/UploadDocs/Notices/Attach/AnchorIntimationLetter$043bc1d8-35cb-4a88-aa42-389c8342f730.pdf' tonbo_anchor_intimation_letter_BSE.pdf --kind anchor_filing --source-owner "BSE (issuer filing)"
s "https://www.bseindia.com/downloads/UploadDocs/Notices/20261014-45/20261014-45.pdf" tonbo_bse_notice_20261014-45.pdf --kind exchange_notice --source-owner "BSE"
s "https://tonboimaging.com/main/wp-content/uploads/2026/10/Prospectus.pdf" tonbo_Prospectus_final_issuer.pdf --kind prospectus --source-owner "Issuer website"
s "https://live.jmfl.com/od/UploadedFiles/55F3FDCC-7B72-4954-B824-A344BF8C6086.pdf" tonbo_jmfl_55F3FDCC.pdf --kind basis_of_allotment_ad --source-owner "JM Financial (BRLM)"
s "https://www.bseindia.com/xml-data/corpfiling/AttachHis/fae1e8ae-0419-44b7-a4b7-69f29ec5690a.pdf" tonbo_bse_corpfiling_fae1e8ae.pdf --kind post_listing_disclosure --source-owner "BSE (issuer filing)"
