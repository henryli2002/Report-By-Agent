"""Stage 1: Generate the technical outline with paper summaries."""

import logging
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

logger = logging.getLogger(__name__)


def _build_outline_prompt(
    sections: list[Section],
    config: PipelineConfig,
) -> tuple[str, str]:
    """Build the prompt for outline generation."""
    system_instruction = (config.prompts_dir / "outline.txt").read_text(encoding="utf-8")

    parts: list[str] = []

    # Include README for structural guidance
    parts.append("# Topic README\n")
    parts.append(config.readme_content)
    parts.append("\n---\n")

    # Section tree + paper abstracts
    parts.append("# Folder Structure and Paper Abstracts\n")
    all_sections = get_all_sections_flat(sections)
    for section in all_sections:
        heading = format_section_heading(section)
        parts.append(f"\n{heading}\n")
        if section.md_files:
            abstracts = load_section_abstracts(section)
            for paper_name, abstract in abstracts.items():
                parts.append(f"\n**Paper: {paper_name}**\n")
                parts.append(f"Abstract: {abstract}\n")

    return system_instruction, "\n".join(parts)


def generate_outline(
    sections: list[Section],
    config: PipelineConfig,
    state: PipelineState,
    llm: LLMClient,
) -> str:
    """Generate the technical outline. Returns the outline text."""
    if state.outline_done:
        outline_path = config.topic_output_dir / "outline.md"
        if outline_path.exists():
            logger.info("Outline already generated, loading from disk")
            return outline_path.read_text(encoding="utf-8")

    logger.info("Generating technical outline...")
    system_instruction, user_prompt = _build_outline_prompt(sections, config)
    outline = llm.generate(user_prompt, system_instruction=system_instruction)

    outline_path = config.topic_output_dir / "outline.md"
    outline_path.parent.mkdir(parents=True, exist_ok=True)
    outline_path.write_text(outline, encoding="utf-8")

    state.outline_done = True
    state.save(config.state_file)
    logger.info("Outline generated and saved")

    return outline
