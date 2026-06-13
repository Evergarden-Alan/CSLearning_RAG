"""
Document ingestion module for the RAG Agent.
Handles PDF parsing via Docling and native Markdown file reading.

Key features:
- MD5-based incremental caching: skip re-parsing unchanged files
- Process isolation: ProcessPoolExecutor to guard against C++ OOM crashes
- Safe fallback: pypdf/PyMuPDF extraction when Docling crashes
"""

import hashlib
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import List, Optional

import warnings
import time

from src.core.config import (
    RAW_DATA_DIR,
    INTERIM_DATA_DIR,
    DOCLING_PARALLEL_WORKERS,
)

PDF_TIMEOUT_SECONDS = 300  # per-PDF timeout (higher for process isolation overhead)

# Size threshold: PDFs larger than this use pypdf (fast, low memory) instead of Docling.
# Docling's layout model can still OOM on large PDFs even with OCR disabled.
PYPDF_FALLBACK_MB = 20


# ── MD5 incremental cache ────────────────────────────────────────────────────

def compute_file_md5(file_path: Path) -> str:
    """Compute MD5 hex digest of a file's content (chunked read for large files)."""
    hasher = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _interim_path(md5_hash: str) -> Path:
    """Return the cached Markdown path for a given MD5 hash."""
    return INTERIM_DATA_DIR / f"{md5_hash}.md"


def load_cached_markdown(file_path: Path) -> Optional[str]:
    """
    Check if an interim .md file exists for the given document.
    Returns the cached Markdown content, or None if not cached.
    """
    md5_hash = compute_file_md5(file_path)
    cache_path = _interim_path(md5_hash)

    if cache_path.exists():
        content = cache_path.read_text(encoding="utf-8")
        if content.strip():
            return content

    return None


def save_interim_markdown(file_path: Path, markdown: str) -> Path:
    """
    Save parsed Markdown to the interim cache keyed by file MD5.
    Returns the cache file path.
    """
    md5_hash = compute_file_md5(file_path)
    cache_path = _interim_path(md5_hash)
    INTERIM_DATA_DIR.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(markdown, encoding="utf-8")
    return cache_path


# ── Fallback extractors ──────────────────────────────────────────────────────

def _extract_text_with_pypdf(pdf_path: Path) -> str:
    """Extract text page-by-page using pypdf — minimal memory, any PDF size."""
    from pypdf import PdfReader
    reader = PdfReader(str(pdf_path))
    parts = []
    for i, page in enumerate(reader.pages):
        try:
            text = page.extract_text()
            if text and text.strip():
                parts.append(text)
        except Exception:
            continue
    return "\n\n".join(parts)


def _extract_text_with_pymupdf(pdf_path: Path) -> str:
    """Extract text using PyMuPDF (fitz) — faster and more robust than pypdf."""
    import fitz
    doc = fitz.open(str(pdf_path))
    parts = []
    for page in doc:
        try:
            text = page.get_text()
            if text and text.strip():
                parts.append(text)
        except Exception:
            continue
    doc.close()
    return "\n\n".join(parts)


# ── Docling conversion (runs inside a child process) ─────────────────────────

def _convert_pdf_with_docling(pdf_path: Path) -> str:
    """
    Convert a single PDF to Markdown using Docling.
    This function is designed to run in a child process for isolation.

    Uses text-only mode (no OCR, no table structure) to minimize memory.
    """
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    pipeline_options = PdfPipelineOptions()
    pipeline_options.do_ocr = False
    pipeline_options.do_table_structure = False

    converter = DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
        }
    )
    result = converter.convert(str(pdf_path))
    return result.document.export_to_markdown()


def _convert_pdf_worker(pdf_path: Path) -> dict:
    """
    Worker function for ProcessPoolExecutor.
    Must be a top-level function (picklable).

    Strategy:
    1. Check MD5 cache → return cached if exists
    2. If PDF > threshold, use pypdf directly (bypass Docling)
    3. Otherwise, run Docling in this child process
    4. On success, save to interim cache
    """
    pdf_path = Path(pdf_path)  # ensure Path type after pickle transfer

    # ── Step 1: Check incremental cache ──
    cached = load_cached_markdown(pdf_path)
    if cached is not None:
        print(f"  [cached] {pdf_path.name} (MD5 match, skipping parse)")
        return {
            "filename": pdf_path.name,
            "path": str(pdf_path),
            "markdown": cached,
        }

    # ── Step 2: Size check ──
    size_mb = pdf_path.stat().st_size / (1024 * 1024)

    if size_mb > PYPDF_FALLBACK_MB:
        # Large PDF → pypdf directly
        print(f"  [pypdf] {pdf_path.name} ({size_mb:.0f}MB)")
        text = _extract_text_with_pypdf(pdf_path)
        save_interim_markdown(pdf_path, text)
        print(f"  -> {len(text)} chars")
        return {
            "filename": pdf_path.name,
            "path": str(pdf_path),
            "markdown": text,
        }

    # ── Step 3: Docling conversion ──
    print(f"  [docling] {pdf_path.name} ({size_mb:.0f}MB)")
    try:
        markdown = _convert_pdf_with_docling(pdf_path)
        save_interim_markdown(pdf_path, markdown)
        print(f"  -> {len(markdown)} chars")
        return {
            "filename": pdf_path.name,
            "path": str(pdf_path),
            "markdown": markdown,
        }
    except Exception as e:
        # ── Step 4: Fallback on Docling crash ──
        print(f"  [fallback] {pdf_path.name}: Docling failed ({e}), trying PyMuPDF...")
        try:
            text = _extract_text_with_pymupdf(pdf_path)
        except Exception:
            print(f"  [fallback] PyMuPDF also failed, trying pypdf...")
            text = _extract_text_with_pypdf(pdf_path)

        if text.strip():
            save_interim_markdown(pdf_path, text)
            print(f"  -> {len(text)} chars (fallback)")
        else:
            print(f"  [FAIL] {pdf_path.name}: all extractors returned empty text")

        return {
            "filename": pdf_path.name,
            "path": str(pdf_path),
            "markdown": text,
        }


# ── Serial Ingestion ─────────────────────────────────────────────────────────

def convert_pdf_to_markdown(pdf_path: Path) -> str:
    """
    Convert a single PDF file to Markdown (serial, in-process).
    Uses MD5 cache if available. For direct use without process isolation.

    - PDFs ≤ 20MB: Docling text-only (layout analysis, no OCR)
    - PDFs > 20MB: pypdf raw text extraction (fast, avoids Docling OOM)
    """
    cached = load_cached_markdown(pdf_path)
    if cached is not None:
        print(f"  [cached] {pdf_path.name}")
        return cached

    size_mb = pdf_path.stat().st_size / (1024 * 1024)

    try:
        if size_mb > PYPDF_FALLBACK_MB:
            print(f"  [pypdf] {pdf_path.name} ({size_mb:.0f}MB)")
            text = _extract_text_with_pypdf(pdf_path)
        else:
            print(f"  [docling] {pdf_path.name} ({size_mb:.0f}MB)")
            text = _convert_pdf_with_docling(pdf_path)

        if text.strip():
            save_interim_markdown(pdf_path, text)
        print(f"  -> {len(text)} chars")
        return text
    except Exception as e:
        print(f"  [FAIL] {pdf_path.name}: {e}")
        return ""


def ingest_pdf_directory(directory: Optional[Path] = None) -> List[dict]:
    """
    Walk through a directory and convert all PDF files to Markdown (serial).

    Args:
        directory: Directory containing PDF files. Defaults to RAW_DATA_DIR.

    Returns:
        List of dicts with keys: 'filename', 'path', 'markdown'.
    """
    target_dir = directory or RAW_DATA_DIR
    results: List[dict] = []

    for pdf_file in sorted(target_dir.rglob("*.pdf")):
        print(f"[ingestion] Converting: {pdf_file.name}")
        markdown = convert_pdf_to_markdown(pdf_file)
        results.append({
            "filename": pdf_file.name,
            "path": str(pdf_file),
            "markdown": markdown,
        })
        print(f"  -> {len(markdown)} characters of Markdown produced")

    return results


# ── Parallel PDF Ingestion (Process Isolation) ───────────────────────────────

def ingest_pdf_parallel(
    directory: Optional[Path] = None,
    max_workers: int = DOCLING_PARALLEL_WORKERS,
) -> List[dict]:
    """
    Walk through a directory and convert all PDF files to Markdown — in parallel.

    Uses ProcessPoolExecutor for process isolation. Each child process runs
    Docling independently, so a C++ std::bad_alloc crash in one worker does
    not bring down the main process. The worker internally catches exceptions
    and falls back to pypdf/PyMuPDF.

    Args:
        directory: Directory containing PDF files. Defaults to RAW_DATA_DIR.
        max_workers: Number of PDFs to process concurrently.

    Returns:
        List of dicts with keys: 'filename', 'path', 'markdown'.
    """
    target_dir = directory or RAW_DATA_DIR
    pdf_files = sorted(target_dir.rglob("*.pdf"))

    if not pdf_files:
        return []

    print(f"[ingestion] Parallel converting {len(pdf_files)} PDFs "
          f"(workers={max_workers}, mode=process-isolated)...")

    results: List[dict] = []
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(_convert_pdf_worker, pf): pf for pf in pdf_files}
        for future in as_completed(futures):
            pf = futures[future]
            try:
                results.append(future.result(timeout=PDF_TIMEOUT_SECONDS))
            except Exception as e:
                # Process-level crash (ProcessBroken, std::bad_alloc, etc.)
                print(f"[ingestion] PROCESS CRASH converting {pf.name}: {e}")
                print(f"[ingestion] Falling back to pypdf in main process...")
                try:
                    text = _extract_text_with_pymupdf(pf)
                except Exception:
                    text = _extract_text_with_pypdf(pf)
                if text.strip():
                    save_interim_markdown(pf, text)
                results.append({
                    "filename": pf.name,
                    "path": str(pf),
                    "markdown": text,
                })

    return results


# ── Markdown Reading ─────────────────────────────────────────────────────────

def read_markdown_file(md_path: Path) -> str:
    """
    Read a native Markdown file (e.g., exported PPT) from disk.
    Uses MD5 cache if available.

    Args:
        md_path: Path to the .md file.

    Returns:
        Raw text content of the file.
    """
    if not md_path.exists():
        raise FileNotFoundError(f"Markdown file not found: {md_path}")

    cached = load_cached_markdown(md_path)
    if cached is not None:
        print(f"  [cached] {md_path.name}")
        return cached

    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()
    return content


def ingest_markdown_directory(directory: Optional[Path] = None) -> List[dict]:
    """
    Walk through a directory and read all Markdown (.md) files.

    Args:
        directory: Directory containing .md files. Defaults to RAW_DATA_DIR.

    Returns:
        List of dicts with keys: 'filename', 'path', 'content'.
    """
    target_dir = directory or RAW_DATA_DIR
    results: List[dict] = []

    for md_file in sorted(target_dir.rglob("*.md")):
        print(f"[ingestion] Reading Markdown: {md_file.name}")
        content = read_markdown_file(md_file)
        results.append({
            "filename": md_file.name,
            "path": str(md_file),
            "content": content,
        })
        print(f"  -> {len(content)} characters read")

    return results


# ── Combined Ingestion ───────────────────────────────────────────────────────

def ingest_all(directory: Optional[Path] = None) -> dict:
    """
    Ingest both PDF and Markdown files from a directory (serial).
    Returns a dict with keys 'pdfs' and 'markdowns'.
    """
    target_dir = directory or RAW_DATA_DIR
    print(f"[ingestion] Scanning directory: {target_dir}")
    pdfs = ingest_pdf_directory(target_dir)
    markdowns = ingest_markdown_directory(target_dir)
    print(f"[ingestion] Done. {len(pdfs)} PDFs, {len(markdowns)} Markdown files ingested.")
    return {"pdfs": pdfs, "markdowns": markdowns}


def ingest_all_parallel(
    directory: Optional[Path] = None,
    pdf_workers: int = DOCLING_PARALLEL_WORKERS,
) -> dict:
    """
    Ingest both PDF (parallel, process-isolated) and Markdown files from a directory.
    Returns a dict with keys 'pdfs' and 'markdowns'.

    Uses ProcessPoolExecutor for crash-safe parallel PDF processing.

    Args:
        directory: Directory containing documents. Defaults to RAW_DATA_DIR.
        pdf_workers: Number of PDFs to process concurrently.
    """
    target_dir = directory or RAW_DATA_DIR
    print(f"[ingestion] Scanning directory: {target_dir}")
    pdfs = ingest_pdf_parallel(target_dir, max_workers=pdf_workers)
    markdowns = ingest_markdown_directory(target_dir)
    print(f"[ingestion] Done. {len(pdfs)} PDFs, {len(markdowns)} Markdown files ingested.")
    return {"pdfs": pdfs, "markdowns": markdowns}
