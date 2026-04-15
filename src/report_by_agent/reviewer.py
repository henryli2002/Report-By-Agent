"""Stage 5: LLM review pass for error correction, then translate to final language."""

import logging

from report_by_agent.config import PipelineConfig
from report_by_agent.llm_client import LLMClient
from report_by_agent.state import PipelineState

logger = logging.getLogger(__name__)


def review_report(
    report: str,
    config: PipelineConfig,
    state: PipelineState,
    llm: LLMClient,
) -> str:
    """Review, correct, and translate the assembled report. Returns the final report."""
    if state.review_done:
        final_path = config.topic_output_dir / "report_final.md"
        if final_path.exists():
            logger.info("Report already reviewed, loading from disk")
            return final_path.read_text(encoding="utf-8")

    logger.info("Reviewing report for errors and improvements...")
    system_template = (config.prompts_dir / "review.txt").read_text(encoding="utf-8")

    # Build language instruction for the review prompt
    lang = config.final_language
    if lang.lower() == "english":
        language_instruction = "Output the final report in English."
    else:
        language_instruction = (
            f"After reviewing and correcting all errors, translate the ENTIRE report into {lang}. "
            f"The final output must be entirely in {lang}. "
            f"Preserve all technical terms, numbered citations (e.g., [1], [2]), and proper nouns in their original form. "
            f"Translate section headings, body text, and the abstract."
        )

    conference_instruction = (
        f"Ensure the final report conforms to the formatting, tone, and stylistic guidelines of: {config.target_conference}. "
        f"Modify the section structures (e.g. Abstract, Introduction, Conclusion) and Reference list format to strictly match this venue's expectations."
    )

    system_instruction = system_template.replace(
        "{language_instruction}", language_instruction
    )
    system_instruction = system_instruction.replace(
        "{conference_instruction}", conference_instruction
    )

    final_report = llm.generate(report, system_instruction=system_instruction)

    final_path = config.topic_output_dir / "report_final.md"
    final_path.parent.mkdir(parents=True, exist_ok=True)
    final_path.write_text(final_report, encoding="utf-8")

    state.review_done = True
    state.save(config.state_file)
    logger.info(
        f"Report reviewed and finalized (language: {lang}, conference: {config.target_conference})"
    )

    return final_report
