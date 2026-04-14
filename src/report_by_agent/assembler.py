"""Stage 4: Assemble sections into a complete survey report."""

import logging

from report_by_agent.config import PipelineConfig
from report_by_agent.llm_client import LLMClient
from report_by_agent.state import PipelineState
from report_by_agent.structure import Section, get_all_sections_flat, format_section_heading

logger = logging.getLogger(__name__)


def _build_assembly_prompt(
    sections: list[Section],
    section_texts: dict[str, str],
    outline: str,
    config: PipelineConfig,
) -> tuple[str, str]:
    """Build the prompt for assembling the final report."""
    system_instruction = (config.prompts_dir / "assemble.txt").read_text(encoding="utf-8")

    parts: list[str] = []

    # README for structural vision
    parts.append("# Topic README\n")
    parts.append(config.readme_content)
    parts.append("\n---\n")

    parts.append("# Technical Outline\n")
    parts.append(outline)
    parts.append("\n---\n")

    parts.append("# Generated Sections\n")
    parts.append("Assemble these into a coherent survey.\n")

    flat = get_all_sections_flat(sections)
    for section in flat:
        heading = format_section_heading(section)
        if section.rel_path in section_texts:
            parts.append(f"\n{heading}\n")
            parts.append(section_texts[section.rel_path])
            parts.append("\n---\n")
        elif section.children:
            parts.append(f"\n{heading}\n")

    return system_instruction, "\n".join(parts)


def assemble_report(
    sections: list[Section],
    section_texts: dict[str, str],
    outline: str,
    config: PipelineConfig,
    state: PipelineState,
    llm: LLMClient,
) -> str:
    """Assemble all sections into a complete report. Returns the full report text."""
    if state.assembly_done:
        report_path = config.topic_output_dir / "report_draft.md"
        if report_path.exists():
            logger.info("Report already assembled, loading from disk")
            return report_path.read_text(encoding="utf-8")

    logger.info("Assembling complete report...")
    system_instruction, user_prompt = _build_assembly_prompt(
        sections, section_texts, outline, config
    )
    report = llm.generate(user_prompt, system_instruction=system_instruction)

    report_path = config.topic_output_dir / "report_draft.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8")

    state.assembly_done = True
    state.save(config.state_file)
    logger.info("Report assembled and saved")

    return report
