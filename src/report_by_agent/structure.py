"""Parse the folder structure into a section tree."""

import logging
from dataclasses import dataclass, field
from pathlib import Path

from report_by_agent.pdf_parser import extract_body, extract_abstract

logger = logging.getLogger(__name__)


@dataclass
class Section:
    """A section in the survey, mapped from a folder."""

    name: str
    # Relative path from input_dir (e.g., "Foundational RAG Architecture/Pre-Retrieval")
    rel_path: str
    # Depth in the tree (0 = top-level)
    depth: int
    # PDF files belonging to this section
    pdf_files: list[Path] = field(default_factory=list)
    # Parsed markdown files (parallel to pdf_files)
    md_files: list[Path] = field(default_factory=list)
    # Child sections
    children: list["Section"] = field(default_factory=list)


def build_section_tree(input_dir: Path) -> list[Section]:
    """Build a section tree from the folder structure.

    Scans the input directory recursively. Each subdirectory that contains
    PDFs (directly or in sub-folders) becomes a Section.
    """
    return _scan_dir(input_dir, input_dir, depth=0)


def _scan_dir(current_dir: Path, root_dir: Path, depth: int) -> list[Section]:
    """Recursively scan directories to build sections."""
    sections: list[Section] = []

    # Sort subdirectories for deterministic order
    subdirs = sorted(
        [d for d in current_dir.iterdir() if d.is_dir() and not d.name.startswith(".")],
        key=lambda d: d.name,
    )

    for subdir in subdirs:
        rel_path = str(subdir.relative_to(root_dir))
        # Find PDFs directly in this directory
        pdfs = sorted(subdir.glob("*.pdf"))
        md_files = [p.with_suffix(".md") for p in pdfs]
        md_files = [m for m in md_files if m.exists()]

        # Recursively find children
        children = _scan_dir(subdir, root_dir, depth + 1)

        # Only create a section if this dir or its descendants have PDFs
        if pdfs or children:
            section = Section(
                name=subdir.name,
                rel_path=rel_path,
                depth=depth,
                pdf_files=pdfs,
                md_files=md_files,
                children=children,
            )
            sections.append(section)

    return sections


def get_all_leaf_sections(sections: list[Section]) -> list[Section]:
    """Get all leaf sections (sections with PDFs, no children with PDFs)."""
    result: list[Section] = []
    for section in sections:
        if section.children:
            result.extend(get_all_leaf_sections(section.children))
        if section.pdf_files:
            result.append(section)
    return result


def get_all_sections_flat(sections: list[Section]) -> list[Section]:
    """Flatten the section tree into a list (depth-first order)."""
    result: list[Section] = []
    for section in sections:
        result.append(section)
        if section.children:
            result.extend(get_all_sections_flat(section.children))
    return result


def load_section_papers(section: Section) -> dict[str, str]:
    """Load full body text for all papers in a section. Returns {filename: body_text}."""
    papers: dict[str, str] = {}
    for md_file in section.md_files:
        if md_file.exists():
            content = md_file.read_text(encoding="utf-8", errors="replace")
            papers[md_file.stem] = extract_body(content)
    return papers


def load_section_abstracts(section: Section) -> dict[str, str]:
    """Load abstracts for all papers in a section. Returns {filename: abstract}."""
    abstracts: dict[str, str] = {}
    for md_file in section.md_files:
        if md_file.exists():
            content = md_file.read_text(encoding="utf-8", errors="replace")
            abstracts[md_file.stem] = extract_abstract(content)
    return abstracts


def format_section_heading(section: Section) -> str:
    """Generate markdown heading for a section based on its depth."""
    level = section.depth + 1  # depth 0 -> # , depth 1 -> ##
    return "#" * min(level, 4) + " " + section.name
