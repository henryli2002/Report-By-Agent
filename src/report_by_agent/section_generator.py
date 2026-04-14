"""Stage 3: Generate each section of the survey report."""

import logging
import re
from pathlib import Path

from report_by_agent.config import PipelineConfig
from report_by_agent.llm_client import LLMClient
from report_by_agent.state import PipelineState
from report_by_agent.structure import (
    Section,
    get_all_sections_flat,
    load_section_papers,
    load_section_abstracts,
    format_section_heading,
)

logger = logging.getLogger(__name__)


def sanitize_filename(name: str) -> str:
    """Convert section name to a safe filename."""
    return re.sub(r'[^\w\s-]', '', name).strip().replace(' ', '_')


def _load_section_brief(section: Section, config: PipelineConfig) -> str:
    """Load the auto-generated section brief from output dir."""
    sanitized = sanitize_filename(section.name)
    brief_path = config.topic_output_dir / "prompts" / "sections" / f"{sanitized}.txt"
    if brief_path.exists():
        return brief_path.read_text(encoding="utf-8")
    return ""


def _build_section_prompt(
    target_section: Section,
    all_sections: list[Section],
    outline: str,
    config: PipelineConfig,
) -> tuple[str, str]:
    """Build the prompt for generating a specific section."""
    system_instruction = (config.prompts_dir / "section_default.txt").read_text(encoding="utf-8")

    parts: list[str] = []

    # Section brief (auto-generated)
    brief = _load_section_brief(target_section, config)
    if brief:
        parts.append("# Section Brief\n")
        parts.append(brief)
        parts.append("\n---\n")

    # Outline for context
    parts.append("# Technical Outline\n")
    parts.append(outline)
    parts.append("\n---\n")

    # Full text of papers in this section
    parts.append(f"\n# Papers for This Section: {target_section.name}\n")
    papers = load_section_papers(target_section)
    if papers:
        for paper_name, body in papers.items():
            parts.append(f"\n## Paper: {paper_name}\n")
            parts.append(body)
            parts.append("\n---\n")
    else:
        parts.append("(No parsed papers available for this section)\n")

    # Abstracts of papers in other sections
    parts.append("\n# Other Sections' Papers (Abstracts Only)\n")
    flat_sections = get_all_sections_flat(all_sections)
    for section in flat_sections:
        if section.rel_path == target_section.rel_path:
            continue
        if not section.md_files:
            continue
        abstracts = load_section_abstracts(section)
        if abstracts:
            heading = format_section_heading(section)
            parts.append(f"\n{heading}\n")
            for paper_name, abstract in abstracts.items():
                parts.append(f"**{paper_name}**: {abstract}\n")

    # Task instruction
    parts.append(f"\n---\n\n# Task\n")
    parts.append(f"Write the section: **{target_section.name}**\n")
    parts.append(f"Section path: {target_section.rel_path}\n")

    return system_instruction, "\n".join(parts)


def generate_section(
    target_section: Section,
    all_sections: list[Section],
    outline: str,
    config: PipelineConfig,
    state: PipelineState,
    llm: LLMClient,
) -> str:
    """Generate a single section. Returns the section text."""
    section_key = target_section.rel_path

    if state.sections_done.get(section_key, False):
        section_path = config.topic_output_dir / "sections" / f"{sanitize_filename(target_section.name)}.md"
        if section_path.exists():
            logger.info(f"Section already generated: {target_section.name}")
            return section_path.read_text(encoding="utf-8")

    logger.info(f"Generating section: {target_section.name}")
    system_instruction, user_prompt = _build_section_prompt(
        target_section, all_sections, outline, config
    )
    section_text = llm.generate(user_prompt, system_instruction=system_instruction)

    section_path = config.topic_output_dir / "sections" / f"{sanitize_filename(target_section.name)}.md"
    section_path.parent.mkdir(parents=True, exist_ok=True)
    section_path.write_text(section_text, encoding="utf-8")

    state.sections_done[section_key] = True
    state.save(config.state_file)
    logger.info(f"Section generated: {target_section.name}")

    return section_text


def generate_all_sections(
    sections: list[Section],
    outline: str,
    config: PipelineConfig,
    state: PipelineState,
    llm: LLMClient,
) -> dict[str, str]:
    """Generate all sections that have papers. Returns {section_rel_path: text}."""
    flat = get_all_sections_flat(sections)
    targets = [s for s in flat if s.md_files]

    results: dict[str, str] = {}
    for target in targets:
        text = generate_section(target, sections, outline, config, state, llm)
        results[target.rel_path] = text

    return results
