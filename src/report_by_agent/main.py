"""Main pipeline orchestrator."""

import argparse
import logging
import sys
from pathlib import Path

from report_by_agent.config import PipelineConfig
from report_by_agent.state import PipelineState
from report_by_agent.llm_client import LLMClient
from report_by_agent.pdf_parser import parse_all_pdfs
from report_by_agent.structure import build_section_tree
from report_by_agent.outline_generator import generate_outline
from report_by_agent.prompt_generator import generate_section_briefs
from report_by_agent.section_generator import generate_all_sections
from report_by_agent.assembler import assemble_report
from report_by_agent.reviewer import review_report

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def run_pipeline(config: PipelineConfig) -> None:
    """Execute the full survey generation pipeline."""
    logger.info(f"Topic: {config.topic}")
    logger.info(f"Input: {config.input_dir}")
    logger.info(f"Output: {config.topic_output_dir}")
    logger.info(f"Final language: {config.final_language}")

    state = PipelineState.load(config.state_file)
    llm = LLMClient(config)

    # Stage 1: Parse PDFs
    logger.info("=" * 60)
    logger.info("Stage 1: Parsing PDFs with MinerU")
    logger.info("=" * 60)
    parse_all_pdfs(config, state)

    # Build section tree
    sections = build_section_tree(config.input_dir)
    if not sections:
        logger.error("No sections found in input directory")
        sys.exit(1)

    # Stage 2: Generate outline
    logger.info("=" * 60)
    logger.info("Stage 2: Generating technical outline")
    logger.info("=" * 60)
    outline = generate_outline(sections, config, state, llm)

    # Stage 3: Generate section briefs
    logger.info("=" * 60)
    logger.info("Stage 3: Generating section writing briefs")
    logger.info("=" * 60)
    generate_section_briefs(sections, outline, config, state, llm)

    # Stage 4: Generate each section
    logger.info("=" * 60)
    logger.info("Stage 4: Generating sections")
    logger.info("=" * 60)
    section_texts = generate_all_sections(sections, outline, config, state, llm)

    # Stage 5: Assemble report
    logger.info("=" * 60)
    logger.info("Stage 5: Assembling report")
    logger.info("=" * 60)
    draft = assemble_report(sections, section_texts, outline, config, state, llm)

    # Stage 6: Review, correct, and translate
    logger.info("=" * 60)
    logger.info("Stage 6: Reviewing and finalizing")
    logger.info("=" * 60)
    review_report(draft, config, state, llm)

    logger.info("=" * 60)
    logger.info(f"Done! Final report: {config.topic_output_dir / 'report_final.md'}")
    logger.info("=" * 60)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate academic survey reports from structured PDF collections"
    )
    parser.add_argument(
        "input_dir",
        type=Path,
        help="Topic directory under topics/ (e.g., topics/RAG)",
    )
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--prompts-dir", type=Path, default=None)
    parser.add_argument("--model", type=str, default=None)
    parser.add_argument("--thinking-budget", type=int, default=None)
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset pipeline state and start from scratch",
    )

    args = parser.parse_args()

    config = PipelineConfig.from_env_and_args(
        input_dir=args.input_dir.resolve(),
        output_dir=args.output_dir.resolve() if args.output_dir else None,
        prompts_dir=args.prompts_dir.resolve() if args.prompts_dir else None,
        model=args.model,
        thinking_budget=args.thinking_budget,
    )

    if args.reset and config.state_file.exists():
        config.state_file.unlink()
        logger.info("Pipeline state reset")

    config.topic_output_dir.mkdir(parents=True, exist_ok=True)
    run_pipeline(config)


if __name__ == "__main__":
    main()
