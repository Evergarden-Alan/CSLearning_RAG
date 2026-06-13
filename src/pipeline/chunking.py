"""
Specialized chunking module for academic content.

Implements the core business rules:
1. Anti-fracture chunking: never split code blocks (```) or LaTeX math blocks ($$).
2. Large chunk strategy: 2000-4000 token chunks with moderate overlap.
3. PPT metadata cascading: attach parent heading metadata to chunks from slide separators.
"""

import re
from typing import List, Optional, Tuple

from llama_index.core.node_parser import (
    MarkdownNodeParser,
    SentenceSplitter,
)
from llama_index.core.schema import TextNode, BaseNode
from llama_index.core.node_parser import NodeParser

from src.core.config import (
    CHUNK_SIZE,
    CHUNK_OVERLAP,
    MAX_CHUNK_SIZE,
)


# ── Block boundary detection ────────────────────────────────────────────────

# Patterns for protected blocks that must not be split
FENCED_CODE_PATTERN = re.compile(r"```[\s\S]*?```", re.MULTILINE)
DISPLAY_MATH_PATTERN = re.compile(r"\$\$[\s\S]*?\$\$", re.MULTILINE)
SLIDE_SEPARATOR_PATTERN = re.compile(r"^---\s*$", re.MULTILINE)


def find_protected_spans(text: str) -> List[Tuple[int, int, str]]:
    """
    Locate all protected block spans (code fences + display math) in the text.
    Returns list of (start, end, type) tuples.
    """
    spans: List[Tuple[int, int, str]] = []

    for match in FENCED_CODE_PATTERN.finditer(text):
        spans.append((match.start(), match.end(), "code"))
    for match in DISPLAY_MATH_PATTERN.finditer(text):
        spans.append((match.start(), match.end(), "math"))

    spans.sort(key=lambda s: s[0])
    return spans


def is_inside_protected(pos: int, spans: List[Tuple[int, int, str]]) -> bool:
    """Check if a position falls inside any protected block."""
    for start, end, _ in spans:
        if start < pos < end:
            return True
    return False


def find_safe_boundary(text: str, ideal_pos: int, spans: List[Tuple[int, int, str]]) -> int:
    """
    Given an ideal split position, find the nearest safe boundary
    that does NOT fall inside a protected block.

    Searches backward then forward for a paragraph break (double newline).
    """
    if not is_inside_protected(ideal_pos, spans):
        return ideal_pos

    # Search backward
    for pos in range(ideal_pos, max(ideal_pos - 500, 0), -1):
        if not is_inside_protected(pos, spans) and text[pos:pos+2] == "\n\n":
            return pos

    # Search forward
    for pos in range(ideal_pos, min(ideal_pos + 500, len(text))):
        if not is_inside_protected(pos, spans) and text[pos:pos+2] == "\n\n":
            return pos

    return ideal_pos  # fallback


# ── PPT Metadata Extraction ─────────────────────────────────────────────────

def extract_slide_metadata(markdown_text: str) -> List[dict]:
    """
    Parse a PPT-exported Markdown file for slide boundaries and headings.

    When a `---` slide separator is detected, look backward for the
    highest-level heading (H1 > H2 > H3) to attach as slide metadata.

    Returns list of dicts with keys: 'start_line', 'end_line', 'heading'.
    """
    lines = markdown_text.split("\n")
    slides: List[dict] = []
    slide_start = 0
    current_heading: Optional[str] = None

    heading_pattern = re.compile(r"^(#{1,3})\s+(.+)$")
    current_level = 99  # init with a value > any real heading level

    for i, line in enumerate(lines):
        # Track headings — prefer the highest-level (smallest # count)
        m = heading_pattern.match(line)
        if m:
            level = len(m.group(1))
            title = m.group(2).strip()
            if current_heading is None:
                current_heading = title
                current_level = level
            elif level < current_level:  # lower number = higher heading level
                current_heading = title
                current_level = level

        # Slide separator
        if SLIDE_SEPARATOR_PATTERN.match(line) and i > slide_start:
            slides.append({
                "start_line": slide_start,
                "end_line": i,
                "heading": current_heading or "",
            })
            slide_start = i + 1
            # Heading may persist across slides if no new heading appears

    # Final slide
    if slide_start < len(lines):
        slides.append({
            "start_line": slide_start,
            "end_line": len(lines),
            "heading": current_heading or "",
        })

    return slides


def apply_ppt_metadata(nodes: List[TextNode], markdown_text: str) -> List[TextNode]:
    """
    For PPT-originated markdown files, detect slide boundaries and
    cascade the highest-level heading as metadata onto each node.
    """
    slides = extract_slide_metadata(markdown_text)
    if len(slides) <= 1:
        return nodes  # no slide separators found, skip

    lines = markdown_text.split("\n")
    # Build line-offset-to-slide mapping
    slide_by_line: List[Tuple[int, int, Optional[str]]] = []
    for s in slides:
        slide_by_line.append((s["start_line"], s["end_line"], s["heading"]))

    for node in nodes:
        if not hasattr(node, "metadata"):
            node.metadata = {}
        # Estimate which slide this node belongs to by checking content position
        node_start = markdown_text.find(node.text[:100]) if node.text else -1
        if node_start >= 0:
            node_line = markdown_text[:node_start].count("\n")
            for start_l, end_l, heading in slide_by_line:
                if start_l <= node_line < end_l and heading:
                    node.metadata["slide_heading"] = heading
                    node.metadata["is_ppt_content"] = True
                    break

    return nodes


# ── Custom Academic Node Parser ─────────────────────────────────────────────

class AcademicNodeParser(NodeParser):
    """
    Custom node parser for academic content.

    Combines MarkdownNodeParser (for code block awareness) with
    additional LaTeX block protection and large-chunk settings.
    """

    def __init__(
        self,
        chunk_size: int = CHUNK_SIZE,
        chunk_overlap: int = CHUNK_OVERLAP,
        include_metadata: bool = True,
    ):
        super().__init__(include_metadata=include_metadata)
        self._markdown_parser = MarkdownNodeParser()
        self._splitter = SentenceSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            paragraph_separator="\n\n",
        )

    @classmethod
    def class_name(cls) -> str:
        return "AcademicNodeParser"

    def _parse_nodes(
        self,
        nodes: List[BaseNode],
        show_progress: bool = False,
        **kwargs,
    ) -> List[BaseNode]:
        """Parse nodes through the two-stage pipeline."""
        all_nodes: List[BaseNode] = []

        for node in nodes:
            text = node.get_content()
            source_file = node.metadata.get("file_name", "") if hasattr(node, "metadata") else ""

            # Stage 1: Parse Markdown structure (handles code blocks)
            md_nodes = self._markdown_parser.get_nodes_from_documents([node])  # type: ignore[arg-type]

            # Stage 2: Split with size constraints + LaTeX protection
            for md_node in md_nodes:
                md_text = md_node.get_content()
                protected_spans = find_protected_spans(md_text)

                if len(md_text) <= CHUNK_SIZE:
                    # Short enough, keep as-is
                    new_node = TextNode(
                        text=md_text,
                        metadata={
                            **(md_node.metadata or {}),
                            "source_file": source_file,
                        },
                    )
                    all_nodes.append(new_node)
                else:
                    # Need splitting — use SentenceSplitter but verify boundaries
                    split_nodes = self._splitter.get_nodes_from_documents([md_node])  # type: ignore[arg-type]
                    for sn in split_nodes:
                        sn_text = sn.get_content()
                        # Verify no protected block is fractured
                        if self._is_valid_chunk(sn_text, protected_spans):
                            new_node = TextNode(
                                text=sn_text,
                                metadata={
                                    **(sn.metadata or {}),
                                    "source_file": source_file,
                                },
                            )
                            all_nodes.append(new_node)

        return all_nodes

    @staticmethod
    def _is_valid_chunk(text: str, protected_spans: List[Tuple[int, int, str]]) -> bool:
        """
        Check if a chunk fragments any protected block.
        A chunk is invalid if it contains an unclosed code fence or display math delimiter.
        """
        # Count code fences — must be even (complete pairs)
        fence_matches = re.findall(r"```", text)
        if len(fence_matches) % 2 != 0:
            return False

        # Count display math delimiters — must be even
        math_matches = re.findall(r"\$\$", text)
        if len(math_matches) % 2 != 0:
            return False

        return True


# ── Pipeline ────────────────────────────────────────────────────────────────

def chunk_documents(
    documents: List[dict],
    is_ppt: bool = False,
) -> List[TextNode]:
    """
    Main chunking pipeline: parse → split → embed.

    Args:
        documents: List of dicts from ingestion, each with 'content'/'markdown' and 'filename'.
        is_ppt: Whether these are PPT-exported Markdown files (enables metadata cascading).

    Returns:
        List of TextNode objects ready for vector storage.
    """
    parser = AcademicNodeParser()
    all_nodes: List[TextNode] = []

    for doc in documents:
        content = doc.get("content") or doc.get("markdown", "")
        filename = doc.get("filename", "unknown")

        if not content.strip():
            continue

        # Create an initial node for the parser
        raw_node = TextNode(
            text=content,
            metadata={"file_name": filename},
        )

        nodes = parser.get_nodes_from_documents([raw_node])

        # Apply PPT metadata cascading if applicable
        if is_ppt:
            nodes = apply_ppt_metadata(nodes, content)  # type: ignore[assignment]

        all_nodes.extend(nodes)  # type: ignore[arg-type]
        print(f"[chunking] '{filename}': {len(nodes)} chunks produced")

    return all_nodes


# ── Diagnostic helper ───────────────────────────────────────────────────────

def inspect_nodes(nodes: List[TextNode], max_nodes: int = 3):
    """
    Print diagnostic information about chunked nodes.
    Shows content preview, metadata, and protected block status.
    """
    print("\n" + "=" * 60)
    print(f"Node Inspection — {len(nodes)} total nodes, showing {min(max_nodes, len(nodes))}")
    print("=" * 60)

    for i, node in enumerate(nodes[:max_nodes]):
        text = node.text or ""
        has_code = "```" in text
        has_math = "$$" in text

        print(f"\n--- Node {i+1} ---")
        print(f"  Length: {len(text)} chars")
        print(f"  Has code block: {has_code}")
        print(f"  Has display math: {has_math}")
        if node.metadata:
            print(f"  Metadata: {node.metadata}")
        print(f"  Content preview (first 400 chars):")
        print(f"  {'-' * 40}")
        for line in text[:400].split("\n"):
            print(f"  | {line}")
        print(f"  {'-' * 40}")

        # Check for fracture
        fence_count = text.count("```")
        math_count = text.count("$$")
        if fence_count % 2 != 0:
            print(f"  ⚠ WARNING: Unclosed code fence detected! (``` count: {fence_count})")
        if math_count % 2 != 0:
            print(f"  ⚠ WARNING: Unclosed display math detected! ($$ count: {math_count})")

    print("\n" + "=" * 60)
