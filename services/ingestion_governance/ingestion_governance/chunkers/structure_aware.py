"""Structure-aware chunker — one chunk per leaf Markdown section.

Walks the heading hierarchy (`#`..`######`) and emits one chunk per block of
body text, tagged with its full heading path (e.g. "PTO Policy > Accrual
Rates > Full-Time Employees"). Tables and lists stay intact inside whichever
section they belong to, since splitting only happens on heading lines.
"""

from __future__ import annotations

import re

from contracts import ChunkRecord, ChunkStrategy, DocumentRecord

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


class StructureAwareChunker:
    strategy_name: ChunkStrategy = "structure_aware"

    def chunk(self, document: DocumentRecord, text: str) -> list[ChunkRecord]:
        chunks: list[ChunkRecord] = []
        for index, (section_path, body) in enumerate(_split_sections(text)):
            body = body.strip()
            if not body:
                continue
            chunks.append(
                ChunkRecord(
                    chunk_id=f"{document.doc_id}-struct-{index}",
                    doc_id=document.doc_id,
                    text=body,
                    chunk_strategy="structure_aware",
                    acl_roles=document.acl_roles,
                    section_path=section_path,
                    token_count=len(body.split()),
                )
            )
        return chunks


def _split_sections(text: str) -> list[tuple[str, str]]:
    heading_stack: list[tuple[int, str]] = []
    sections: list[tuple[str, str]] = []
    current_lines: list[str] = []

    def flush() -> None:
        if current_lines:
            path = " > ".join(title for _, title in heading_stack)
            sections.append((path, "\n".join(current_lines)))
            current_lines.clear()

    for line in text.splitlines():
        match = _HEADING_RE.match(line)
        if match:
            flush()
            level = len(match.group(1))
            title = match.group(2).strip()
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, title))
        else:
            current_lines.append(line)
    flush()
    return sections
