# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Ownership marks: shown by the API's health responses and written into generated outputs' document properties."""

OWNER = "Yugh Juneja"
SOURCE = "https://github.com/yugh88/tathya"
COPYRIGHT = "TATHYA (c) 2026 Yugh Juneja. All rights reserved."
NOTICE = f"{COPYRIGHT} Source: {SOURCE}"


def ownership() -> dict:
    return {"owner": OWNER, "copyright": COPYRIGHT, "source": SOURCE}


def stamp_docx(doc, title: str) -> None:
    """Word core properties (LibreOffice carries author, title, subject and keywords into the PDF)."""
    cp = doc.core_properties
    cp.author = OWNER
    cp.last_modified_by = OWNER
    cp.title = title
    cp.subject = NOTICE
    cp.comments = NOTICE
    cp.keywords = "TATHYA"
    cp.identifier = SOURCE


def stamp_xlsx(wb, title: str) -> None:
    """Excel document properties."""
    p = wb.properties
    p.creator = OWNER
    p.lastModifiedBy = OWNER
    p.title = title
    p.subject = NOTICE
    p.description = NOTICE
    p.keywords = "TATHYA"
    p.identifier = SOURCE
