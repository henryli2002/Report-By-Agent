"""Stage 1.5: Auto-generate section-specific writing briefs via LLM."""

import logging
import re
from pathlib import Path

from report_by_agent.config import PipelineConfig
from report_by_agent.llm_client import LLMClient
from report_by_agent.state import PipelineState
from report_by_agent.structure import (
    Section,
    get_all_sections_flat,
    load_section_abstracts,
    format_section_heading,
)
from report_by_agent.section_generator import sanitize_filename

logger = logging.getLogger(__name__)


def _build_gen_prompt(
    sections: list[Section],
    outline: str,
    readme: str,
    config: PipelineConfig,
) -> tuple[str, str]:
    """Build prompt for generating section briefs."""
    system_path = config.prompts_dir / "gen_section_briefs.txt"
    system_instruction = system_path.read_text(encoding="utf-8")

    parts: list[str] = []

    parts.append("# Topic README\n")
    parts.append(readme)
    parts.append("\n---\n")

    parts.append("# Technical Outline\n")
    parts.append(outline)
    parts.append("\n---\n")

    parts.append("# Sections Requiring Briefs\n")
    flat = get_all_sections_flat(sections)
    targets = [s for s in flat if s.md_files]
    for section in targets:
        heading = format_section_heading(section)
        abstracts = load_section_abstracts(section)
        parts.append(f"\n{heading} (path: {section.rel_path})\n")
        parts.append(f"Papers ({len(section.md_files)}):\n")
        for name, abstract in abstracts.items():
            parts.append(f"- **{name}**: {abstract[:200]}...\n")

    return system_instruction, "\n".join(parts)


def _parse_briefs(raw: str) -> dict[str, str]:
    """Parse the LLM output into {section_name: brief} dict."""
    briefs: dict[str, str] = {}
    pattern = r"=== SECTION:\s*(.+?)\s*===\s*\n(.*?)\n=== END SECTION ==="
    for match in re.finditer(pattern, raw, re.DOTALL):
        section_name = match.group(1).strip()
        brief = match.group(2).strip()
        briefs[section_name] = brief
    return briefs


def generate_section_briefs(
    sections: list[Section],
    outline: str,
    config: PipelineConfig,
    state: PipelineState,
    llm: LLMClient,
) -> dict[str, str]:
    """Generate writing briefs for each section. Returns {section_name: brief}.

    Briefs are saved to output/<topic>/prompts/sections/<name>.txt for inspection.
    """
    if state.briefs_done:
        # Load from disk
        briefs_dir = config.topic_output_dir / "prompts" / "sections"
        if briefs_dir.exists():
            briefs: dict[str, str] = {}
            for f in briefs_dir.glob("*.txt"):
                briefs[f.stem] = f.read_text(encoding="utf-8")
            if briefs:
                logger.info(f"Loaded {len(briefs)} section briefs from disk")
                return briefs

    readme = config.readme_content

    logger.info("Generating section-specific writing briefs...")
    system_instruction, user_prompt = _build_gen_prompt(sections, outline, readme, config)
    raw = llm.generate(user_prompt, system_instruction=system_instruction)

    briefs = _parse_briefs(raw)

    # Also try to match by sanitized name for sections not matched directly
    flat = get_all_sections_flat(sections)
    targets = [s for s in flat if s.md_files]
    for section in targets:
        sanitized = sanitize_filename(section.name)
        if sanitized not in briefs and section.name not in briefs:
            # Try fuzzy match
            for key, val in briefs.items():
                if sanitize_filename(key) == sanitized:
                    briefs[sanitized] = val
                    break

    # Save briefs to disk
    briefs_dir = config.topic_output_dir / "prompts" / "sections"
    briefs_dir.mkdir(parents=True, exist_ok=True)

    saved_briefs: dict[str, str] = {}
    for section in targets:
        sanitized = sanitize_filename(section.name)
        brief = briefs.get(section.name) or briefs.get(sanitized, "")
        if brief:
            (briefs_dir / f"{sanitized}.txt").write_text(brief, encoding="utf-8")
            saved_briefs[sanitized] = brief
            logger.info(f"  Brief saved: {sanitized}")
        else:
            logger.warning(f"  No brief generated for: {section.name}")

    # Also save the raw output for debugging
    (config.topic_output_dir / "prompts" / "briefs_raw.md").write_text(raw, encoding="utf-8")

    state.briefs_done = True
    state.save(config.state_file)
    logger.info(f"Generated {len(saved_briefs)} section briefs")

    return saved_briefs
