"""Source ingestion module: extracts clean text from pasted prompts or Supabase Storage files."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any, Dict

MAX_SOURCE_CHARS = 45000


def _clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()[:MAX_SOURCE_CHARS]


def _extract_from_pdf(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = []
    for idx, page in enumerate(reader.pages):
        txt = page.extract_text() or ""
        if txt.strip():
            pages.append(f"[Page {idx + 1}]\n{txt.strip()}")
    return "\n\n".join(pages)


def _extract_from_docx(path: Path) -> str:
    import docx

    doc = docx.Document(str(path))
    parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def ingest_job_source(sb: Any, job: Dict[str, Any], work_dir: Path) -> str:
    """Resolve and extract clean text from `raw_text` or uploaded Supabase Storage document."""
    source_type = job.get("source_type", "text")
    raw_text = (job.get("raw_text") or "").strip()
    file_path = (job.get("source_file_path") or "").strip()

    if source_type == "text" and not file_path:
        if not raw_text:
            raise ValueError("Job has source_type='text' but raw_text is empty.")
        return _clean_text(raw_text)

    if not file_path:
        if raw_text:
            return _clean_text(raw_text)
        raise ValueError("Job has source_type='file' but source_file_path is missing.")

    suffix = Path(file_path).suffix.lower() or ".txt"
    data: bytes = sb.storage.from_("job-inputs").download(file_path)

    work_dir.mkdir(parents=True, exist_ok=True)
    local_file = work_dir / f"source_input{suffix}"
    local_file.write_bytes(data)

    if suffix == ".pdf":
        extracted = _extract_from_pdf(local_file)
    elif suffix == ".docx":
        extracted = _extract_from_docx(local_file)
    elif suffix in (".txt", ".md", ".csv", ".json"):
        extracted = local_file.read_text(encoding="utf-8", errors="replace")
    else:
        extracted = local_file.read_text(encoding="utf-8", errors="replace")

    combined = f"{raw_text}\n\n{extracted}".strip() if raw_text else extracted
    cleaned = _clean_text(combined)
    if not cleaned:
        raise ValueError(f"Could not extract any readable text from {file_path}.")
    return cleaned
