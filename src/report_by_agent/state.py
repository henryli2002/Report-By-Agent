"""State management for pipeline resume capability."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class PipelineState:
    """Tracks pipeline progress for resume support."""

    # PDF path -> parsed markdown path
    parsed_pdfs: dict[str, str] = field(default_factory=dict)
    # Outline generation status
    outline_done: bool = False
    # Section briefs generation status
    briefs_done: bool = False
    # Section name -> completion status
    sections_done: dict[str, bool] = field(default_factory=dict)
    # Assembly status
    assembly_done: bool = False
    # Review status
    review_done: bool = False

    def save(self, path: Path) -> None:
        """Atomic save to prevent state corruption."""
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "parsed_pdfs": self.parsed_pdfs,
            "outline_done": self.outline_done,
            "briefs_done": self.briefs_done,
            "sections_done": self.sections_done,
            "assembly_done": self.assembly_done,
            "review_done": self.review_done,
        }

        # Write to temporary file first
        tmp_path = path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2))

        # Atomically replace the original file
        os.replace(tmp_path, path)

    @classmethod
    def load(cls, path: Path) -> "PipelineState":
        if not path.exists():
            return cls()
        data: dict[str, Any] = json.loads(path.read_text())
        return cls(
            parsed_pdfs=data.get("parsed_pdfs", {}),
            outline_done=data.get("outline_done", False),
            briefs_done=data.get("briefs_done", False),
            sections_done=data.get("sections_done", {}),
            assembly_done=data.get("assembly_done", False),
            review_done=data.get("review_done", False),
        )

    def mark_pdf_parsed(self, pdf_path: str, md_path: str) -> None:
        self.parsed_pdfs[pdf_path] = md_path

    def is_pdf_parsed(self, pdf_path: str) -> bool:
        if pdf_path not in self.parsed_pdfs:
            return False
        md_path = self.parsed_pdfs[pdf_path]
        return Path(md_path).exists()
