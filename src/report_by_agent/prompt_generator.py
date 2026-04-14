"""Stage 1.5: Auto-generate section-specific writing briefs via LLM."""

import logging
from pathlib import Path
from pydantic import BaseModel, Field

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


class SectionBrief(BaseModel):
    section_name: str = Field(
        description="The exact name of the section as provided in the prompt"
    )
    brief: str = Field(description="The detailed writing brief for this section")


class BriefsOutput(BaseModel):
    briefs: list[SectionBrief]


def _build_gen_prompt(
    sections: list[Section],
    outline: str,
    readme: str,
    config: PipelineConfig,
) -> tuple[str, str]:
    """Build prompt for generating section briefs."""
    system_path = config.prompts_dir / "gen_section_briefs.txt"
    system_instruction = system_path.read_text(encoding="utf-8")

    # We add a clear directive to output JSON according to schema
    system_instruction += "\n\nIMPORTANT: You must output a JSON object containing a list of briefs for each section. Use the EXACT section names provided below."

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

    logger.info("Generating section-specific writing briefs using Structured Output...")
    system_instruction, user_prompt = _build_gen_prompt(
        sections, outline, readme, config
    )

    # Use Structured Output to get a validated Pydantic object
    parsed_output: BriefsOutput = llm.generate(
        user_prompt, system_instruction=system_instruction, response_schema=BriefsOutput
    )

    # Convert the structured output into a dictionary for easy lookup
    briefs = {item.section_name: item.brief for item in parsed_output.briefs}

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

    # Also save the raw JSON output for debugging
    (config.topic_output_dir / "prompts" / "briefs_raw.json").write_text(
        parsed_output.model_dump_json(indent=2), encoding="utf-8"
    )

    state.briefs_done = True
    state.save(config.state_file)
    logger.info(f"Generated {len(saved_briefs)} section briefs")

    return saved_briefs
