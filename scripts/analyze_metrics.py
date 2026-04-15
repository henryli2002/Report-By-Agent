#!/usr/bin/env python3
import os
import json
from pathlib import Path
from pydantic import BaseModel, Field
import sys
import argparse

# Inject the project root to python path so we can import report_by_agent
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from report_by_agent.config import PipelineConfig
from report_by_agent.llm_client import LLMClient


class PaperMetric(BaseModel):
    paper_title: str = Field(description="Title of the paper")
    datasets: list[str] = Field(
        description="List of datasets evaluated in the paper (e.g., HotpotQA, TriviaQA)"
    )
    metrics: list[str] = Field(
        description="List of evaluation metrics used (e.g., Accuracy, F1, ROUGE)"
    )
    key_claims: str = Field(
        description="The most notable numeric claim or baseline comparison made in the paper (e.g., 'Outperforms LLaMA-2 by 15% on HotpotQA')"
    )


class SectionMetrics(BaseModel):
    papers: list[PaperMetric]


SYSTEM_PROMPT = """
You are an expert data analyst specialized in academic AI papers.
Your task is to extract quantitative evaluation metrics from the provided paper texts.
Focus on identifying what datasets they used, what metrics they measured, and their most impressive numerical claim or baseline comparison.
If the paper is a survey or doesn't have quantitative evaluation, leave the lists empty and explain in key_claims.
Be concise and factual.
"""


def analyze_directory(topic_dir: str):
    root_path = Path(topic_dir).resolve()
    if not root_path.exists():
        print(f"Directory {topic_dir} not found.")
        return

    print(f"Starting metrics analysis for topic: {root_path.name}")

    # Initialize configuration and LLM client
    config = PipelineConfig.from_env_and_args(input_dir=root_path)
    llm = LLMClient(config)

    # Find all subdirectories that contain .md files (excluding images/output/prompts)
    md_files = list(root_path.rglob("*.md"))
    sub_dirs = set(
        f.parent for f in md_files if f.parent != root_path and f.name != "README.md"
    )

    for section_dir in sorted(sub_dirs):
        # Skip special directories
        if (
            section_dir.name in ["images", "sections", "prompts"]
            or "output" in section_dir.parts
        ):
            continue

        papers_md = [
            md for md in section_dir.glob("*.md") if md.name != "metrics_summary.md"
        ]
        if not papers_md:
            continue

        print(f"\nAnalyzing section: {section_dir.relative_to(root_path)}")

        # Build prompt
        prompt_parts = [f"Extract metrics for the following {len(papers_md)} papers:\n"]
        for md in papers_md:
            # Send full text to ensure we catch the evaluation section
            content = md.read_text(encoding="utf-8", errors="replace")
            # Truncate slightly if it's monstrously huge, but usually fine for Gemini 2.5
            if len(content) > 150000:
                content = content[:150000] + "\n...[TRUNCATED]..."
            prompt_parts.append(f"--- PAPER: {md.stem} ---\n{content}\n")

        prompt_parts.append("\nGenerate the JSON output matching the requested schema.")

        output_file = section_dir / "metrics_summary.md"
        if output_file.exists():
            print(f"  [SKIPPED] {output_file.relative_to(root_path)} already exists.")
            continue

        try:
            print(f"  Requesting LLM extraction for {len(papers_md)} papers...")
            # Use structured output to guarantee JSON schema adherence
            result: SectionMetrics = llm.generate(
                prompt="\n".join(prompt_parts),
                system_instruction=SYSTEM_PROMPT,
                response_schema=SectionMetrics,
            )

            # Generate Markdown report
            report_lines = [f"# Metrics Analysis: {section_dir.name}\n"]
            report_lines.append("## Overview of Datasets and Metrics\n")
            report_lines.append(
                "| Paper | Datasets | Metrics | Key Claims/Comparisons |"
            )
            report_lines.append("|---|---|---|---|")

            for paper in result.papers:
                datasets_str = ", ".join(paper.datasets) if paper.datasets else "N/A"
                metrics_str = ", ".join(paper.metrics) if paper.metrics else "N/A"
                # Prevent newlines from breaking the markdown table
                claim = paper.key_claims.replace("\n", " ").replace("|", "/")
                report_lines.append(
                    f"| {paper.paper_title} | {datasets_str} | {metrics_str} | {claim} |"
                )

            report_lines.append("\n## Cross-Comparison Analysis")
            report_lines.append(
                "*(This data highlights the primary benchmarks and notable performance gains for papers in this section.)*\n"
            )

            # Save to metrics_summary.md in the section directory
            output_file = section_dir / "metrics_summary.md"
            output_file.write_text("\n".join(report_lines), encoding="utf-8")
            print(f"  [OK] Saved analysis to {output_file.relative_to(root_path)}")

        except Exception as e:
            print(f"  [ERROR] Failed to analyze {section_dir.name}: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Analyze academic papers for evaluation metrics and generate a summary table."
    )
    parser.add_argument(
        "topic_dir", type=str, help="The topic directory to analyze (e.g., topics/RAG)"
    )
    args = parser.parse_args()

    analyze_directory(args.topic_dir)
    print("\nMetrics analysis complete.")
