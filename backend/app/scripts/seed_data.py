"""Idempotent seed script for chunking and indexing Markdown guides into knowledge_base."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.knowledge_base import KnowledgeBaseArticle
from app.services.embeddings import EmbeddingService, get_embedding_service

ALLOWED_CATEGORIES: frozenset[str] = frozenset(
    {"runbook", "postmortem", "faq", "known_issue"}
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class ParsedGuide:
    """Structured metadata and content parsed from a Markdown troubleshooting guide."""

    source: str
    title: str
    category: str
    service: str | None
    error_codes: list[str]
    tags: list[str]
    content: str


def estimate_tokens(text: str) -> int:
    """Estimate token count deterministically from word count (~1.3 tokens/word)."""
    words = text.split()
    if not words:
        return 0
    return max(1, round(len(words) * 1.3))


def _tail_overlap_text(text: str, overlap_tokens: int) -> str:
    """Extract roughly `overlap_tokens` trailing tokens worth of words from `text`."""
    if overlap_tokens <= 0:
        return ""
    words = text.split()
    if not words:
        return ""
    word_count = max(1, int(overlap_tokens / 1.3))
    return " ".join(words[-word_count:])


def _split_oversized_block(block: str, max_tokens: int) -> list[str]:
    """Split a block exceeding `max_tokens` along sentence or word boundaries."""
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(block) if s.strip()]
    if len(sentences) <= 1:
        max_words = max(1, int(max_tokens / 1.3))
        words = block.split()
        return [
            " ".join(words[i : i + max_words])
            for i in range(0, len(words), max_words)
        ]

    segments: list[str] = []
    current_parts: list[str] = []
    for sentence in sentences:
        if estimate_tokens(sentence) > max_tokens:
            if current_parts:
                segments.append(" ".join(current_parts))
                current_parts = []
            segments.extend(_split_oversized_block(sentence, max_tokens))
            continue

        candidate = " ".join([*current_parts, sentence]) if current_parts else sentence
        if current_parts and estimate_tokens(candidate) > max_tokens:
            segments.append(" ".join(current_parts))
            current_parts = [sentence]
        else:
            current_parts.append(sentence)

    if current_parts:
        segments.append(" ".join(current_parts))
    return segments


def chunk_markdown(
    text: str,
    min_tokens: int = 300,
    max_tokens: int = 500,
    overlap_tokens: int = 60,
) -> list[str]:
    """Split Markdown text into ~300-500 token chunks with trailing overlap."""
    normalized = text.replace("\r\n", "\n").strip()
    if not normalized:
        return []

    if estimate_tokens(normalized) <= max_tokens:
        return [normalized]

    raw_blocks = [b.strip() for b in re.split(r"\n\s*\n", normalized) if b.strip()]
    blocks: list[str] = []
    for block in raw_blocks:
        if estimate_tokens(block) > max_tokens:
            blocks.extend(_split_oversized_block(block, max_tokens))
        else:
            blocks.append(block)

    chunks: list[str] = []
    current_blocks: list[str] = []

    for block in blocks:
        candidate = "\n\n".join([*current_blocks, block]) if current_blocks else block
        candidate_tokens = estimate_tokens(candidate)

        if current_blocks and candidate_tokens > max_tokens:
            chunk_text = "\n\n".join(current_blocks).strip()
            chunks.append(chunk_text)
            overlap = _tail_overlap_text(chunk_text, overlap_tokens)
            if overlap and estimate_tokens(f"{overlap}\n\n{block}") <= max_tokens:
                current_blocks = [overlap, block]
            else:
                current_blocks = [block]
        else:
            current_blocks.append(block)

    if current_blocks:
        final_chunk = "\n\n".join(current_blocks).strip()
        if (
            chunks
            and estimate_tokens(final_chunk) < min_tokens // 2
            and estimate_tokens(f"{chunks[-1]}\n\n{final_chunk}") <= max_tokens
        ):
            chunks[-1] = f"{chunks[-1]}\n\n{final_chunk}".strip()
        else:
            chunks.append(final_chunk)

    return chunks


def _extract_metadata_field(lines: list[str], prefix: str) -> str | None:
    """Extract a `**Key:** value` metadata value from leading lines of a guide."""
    lowered_prefix = prefix.lower()
    for line in lines[:20]:
        stripped = line.strip()
        if stripped.lower().startswith(lowered_prefix):
            return stripped[len(prefix) :].strip()
    return None


def _split_csv_field(raw: str | None) -> list[str]:
    """Parse a comma-separated metadata field into a deduplicated list."""
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def parse_markdown_guide(file_path: Path, sample_root: Path) -> ParsedGuide:
    """Parse a Markdown troubleshooting guide into structured metadata and text."""
    content = file_path.read_text(encoding="utf-8").strip()
    lines = content.splitlines()

    title = file_path.stem.replace("_", " ").title()
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# "):
            title = stripped[2:].strip()
            break

    raw_category = (_extract_metadata_field(lines, "**Category:**") or "runbook").lower()
    category = raw_category if raw_category in ALLOWED_CATEGORIES else "runbook"
    service = _extract_metadata_field(lines, "**Service:**")
    error_codes = _split_csv_field(_extract_metadata_field(lines, "**Error Codes:**"))
    tags = _split_csv_field(_extract_metadata_field(lines, "**Tags:**"))
    source = file_path.relative_to(sample_root).as_posix()

    return ParsedGuide(
        source=source,
        title=title,
        category=category,
        service=service,
        error_codes=error_codes,
        tags=tags,
        content=content,
    )


def seed_knowledge_base(
    db: Session,
    embedding_service: EmbeddingService,
    docs_dir: Path | None = None,
) -> dict[str, int]:
    """Chunk, embed, and idempotently upsert Markdown guides into `knowledge_base`."""
    sample_root = (
        docs_dir.parent
        if docs_dir is not None
        else Path(__file__).resolve().parents[2] / "sample_data"
    )
    resolved_docs_dir = docs_dir if docs_dir is not None else sample_root / "docs"
    guide_files = sorted(resolved_docs_dir.glob("*.md"))

    stats = {
        "files_processed": 0,
        "chunks_created": 0,
        "chunks_updated": 0,
        "chunks_deleted": 0,
    }

    for file_path in guide_files:
        guide = parse_markdown_guide(file_path, sample_root)
        chunks = chunk_markdown(guide.content)
        if not chunks:
            continue

        embeddings = embedding_service.embed_batch(chunks)

        existing_rows = list(
            db.scalars(
                select(KnowledgeBaseArticle).where(
                    KnowledgeBaseArticle.source == guide.source
                )
            ).all()
        )
        existing_by_index = {row.chunk_index: row for row in existing_rows}

        for idx, (chunk_text, vector) in enumerate(zip(chunks, embeddings, strict=True)):
            existing = existing_by_index.get(idx)
            if existing is not None:
                existing.title = guide.title
                existing.content = chunk_text
                existing.category = guide.category
                existing.service = guide.service
                existing.error_codes = guide.error_codes
                existing.tags = guide.tags
                existing.embedding = vector
                stats["chunks_updated"] += 1
            else:
                db.add(
                    KnowledgeBaseArticle(
                        source=guide.source,
                        chunk_index=idx,
                        title=guide.title,
                        content=chunk_text,
                        category=guide.category,
                        service=guide.service,
                        error_codes=guide.error_codes,
                        tags=guide.tags,
                        embedding=vector,
                    )
                )
                stats["chunks_created"] += 1

        for stale_idx, stale_row in existing_by_index.items():
            if stale_idx >= len(chunks):
                db.delete(stale_row)
                stats["chunks_deleted"] += 1

        stats["files_processed"] += 1

    db.commit()
    return stats


def main() -> None:
    """CLI entry point for `python -m app.scripts.seed_data`."""
    embedding_service = get_embedding_service()
    with SessionLocal() as db:
        summary = seed_knowledge_base(db=db, embedding_service=embedding_service)
    print(f"Knowledge base seeding complete: {summary}")


if __name__ == "__main__":
    main()
