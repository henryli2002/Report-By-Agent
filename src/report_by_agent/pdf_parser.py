"""PDF parsing using MinerU (magic-pdf)."""

import logging
import shutil
import subprocess
import time
from pathlib import Path

from report_by_agent.config import PipelineConfig, REFERENCE_MARKERS
from report_by_agent.state import PipelineState

logger = logging.getLogger(__name__)


def find_all_pdfs(input_dir: Path) -> list[Path]:
    """Recursively find all PDF files in the input directory."""
    return sorted(input_dir.rglob("*.pdf"))


def parse_single_pdf(pdf_path: Path, config: PipelineConfig) -> Path:
    """Parse a single PDF using MinerU. Returns path to the generated markdown."""
    # MinerU outputs to a temp directory, then we move the .md to sit alongside the PDF
    output_dir = pdf_path.parent / ".mineru_tmp"
    output_dir.mkdir(exist_ok=True)

    last_error: Exception | None = None
    for attempt in range(1, config.pdf_max_retries + 1):
        try:
            logger.info(f"Parsing PDF (attempt {attempt}): {pdf_path.name}")
            # Use mineru for version 3.0+
            result = subprocess.run(
                ["mineru", "-p", str(pdf_path), "-o", str(output_dir)],
                capture_output=True,
                text=True,
                timeout=600,
            )
            if result.returncode != 0:
                raise RuntimeError(
                    f"mineru exited with code {result.returncode}:\n{result.stderr}"
                )

            # Check stderr for fatal errors even when returncode is 0
            if result.stderr and (
                "Error" in result.stderr or "not found" in result.stderr
            ):
                raise RuntimeError(f"mineru reported error:\n{result.stderr}")

            # Find the generated markdown file via broad search
            # MinerU 3.0+ outputs to <output_dir>/<pdf_name>/hybrid_auto/
            all_md = sorted(output_dir.rglob("*.md"))
            md_source: Path | None = all_md[0] if all_md else None

            if md_source is None:
                detail = result.stderr or result.stdout or "(no output)"
                raise FileNotFoundError(
                    f"No markdown output found after parsing {pdf_path.name}\n"
                    f"mineru output: {detail[:500]}"
                )
            if result.returncode != 0:
                raise RuntimeError(
                    f"magic-pdf exited with code {result.returncode}:\n{result.stderr}"
                )

            # Check stderr for fatal errors even when returncode is 0
            if result.stderr and (
                "Error" in result.stderr or "not found" in result.stderr
            ):
                raise RuntimeError(f"magic-pdf reported error:\n{result.stderr}")

            # Find the generated markdown file via broad search
            # MinerU output structure varies by version; search recursively
            all_md = sorted(output_dir.rglob("*.md"))
            md_source: Path | None = all_md[0] if all_md else None

            if md_source is None:
                detail = result.stderr or result.stdout or "(no output)"
                raise FileNotFoundError(
                    f"No markdown output found after parsing {pdf_path.name}\n"
                    f"magic-pdf output: {detail[:500]}"
                )

            # Move markdown to sit alongside the PDF
            target_md = pdf_path.with_suffix(".md")
            shutil.copy2(md_source, target_md)

            # Also copy images directory if present and update mapping
            images_dir = md_source.parent / "images"
            if images_dir.exists():
                shared_images_dir = pdf_path.parent / "images"
                shared_images_dir.mkdir(exist_ok=True)

                # Copy images into the shared directory
                for item in images_dir.iterdir():
                    if item.is_file():
                        shutil.copy2(item, shared_images_dir / item.name)

                # Update image_mapping.json in the same directory
                mapping_file = pdf_path.parent / "image_mapping.json"
                mapping = {}
                if mapping_file.exists():
                    try:
                        import json

                        mapping = json.loads(mapping_file.read_text(encoding="utf-8"))
                    except json.JSONDecodeError:
                        pass

                # Add mappings for the newly copied images
                for item in images_dir.iterdir():
                    if item.is_file():
                        mapping[item.name] = pdf_path.stem

                # Save the mapping
                import json

                mapping_file.write_text(
                    json.dumps(mapping, indent=2, ensure_ascii=False), encoding="utf-8"
                )

            # Cleanup temp directory
            shutil.rmtree(output_dir, ignore_errors=True)

            logger.info(f"Successfully parsed: {pdf_path.name} -> {target_md.name}")
            return target_md

        except Exception as e:
            last_error = e
            if attempt < config.pdf_max_retries:
                delay = config.retry_base_delay * (2 ** (attempt - 1))
                logger.warning(f"PDF parsing failed: {e}. Retrying in {delay}s...")
                time.sleep(delay)
            else:
                logger.error(
                    f"PDF parsing failed after {config.pdf_max_retries} attempts: {e}"
                )

    # Cleanup temp on final failure
    shutil.rmtree(output_dir, ignore_errors=True)
    raise RuntimeError(f"PDF parsing failed for {pdf_path.name}") from last_error


def parse_all_pdfs(config: PipelineConfig, state: PipelineState) -> None:
    """Parse all PDFs that haven't been parsed yet."""
    pdfs = find_all_pdfs(config.input_dir)
    logger.info(f"Found {len(pdfs)} PDFs total")

    for pdf_path in pdfs:
        pdf_key = str(pdf_path)
        if state.is_pdf_parsed(pdf_key):
            logger.info(f"Skipping already parsed (from state): {pdf_path.name}")
            continue

        # Fallback check: if state is lost but markdown exists on disk
        expected_md_path = pdf_path.with_suffix(".md")
        if expected_md_path.exists():
            logger.info(f"Skipping already parsed (found on disk): {pdf_path.name}")
            # Recover the state
            state.mark_pdf_parsed(pdf_key, str(expected_md_path))
            state.save(config.state_file)
            continue

        try:
            md_path = parse_single_pdf(pdf_path, config)
            state.mark_pdf_parsed(pdf_key, str(md_path))
            state.save(config.state_file)
        except Exception as e:
            logger.error(f"Failed to parse {pdf_path.name}: {e}")
            raise


import re


def extract_body(md_content: str) -> str:
    """Extract paper body text, truncating at references section using robust regex."""
    # Match: optional heading/bold markers, optional numbering (like "8.", "7"),
    # then references/bibliography keywords, ignoring case and trailing spaces/markers.
    pattern = re.compile(
        r"^(#+\s*(?:\d+\.?\s*)?|[*]*\s*)(references|bibliography|参考文献)\s*[*]*$",
        re.IGNORECASE,
    )

    lines = md_content.split("\n")
    for i, line in enumerate(lines):
        if pattern.match(line.strip()):
            return "\n".join(lines[:i]).strip()

    return md_content.strip()


def extract_abstract(md_content: str) -> str:
    """Extract abstract from parsed markdown."""
    lines = md_content.split("\n")
    in_abstract = False
    abstract_lines: list[str] = []

    for line in lines:
        stripped = line.strip().lower()
        if stripped in ("# abstract", "## abstract", "**abstract**", "abstract"):
            in_abstract = True
            continue
        if in_abstract:
            # Stop at next heading
            if line.strip().startswith("#") and abstract_lines:
                break
            # Stop at Introduction heading
            if stripped in (
                "# introduction",
                "## introduction",
                "# 1 introduction",
                "## 1 introduction",
                "# 1. introduction",
                "## 1. introduction",
            ):
                break
            abstract_lines.append(line)

    result = "\n".join(abstract_lines).strip()
    if result:
        return result

    # Fallback: take the first ~500 words after the title
    content = md_content.strip()
    words = content.split()
    return " ".join(words[:500])
