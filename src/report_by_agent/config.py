"""Pipeline configuration."""

import os
from dataclasses import dataclass, field
from pathlib import Path

# Markers that indicate the start of a references section in parsed markdown
REFERENCE_MARKERS = [
    "# References",
    "# REFERENCES",
    "## References",
    "## REFERENCES",
    "# Bibliography",
    "# 参考文献",
    "## 参考文献",
]


@dataclass
class PipelineConfig:
    """Configuration for the survey report generation pipeline."""

    # Root directory containing the structured paper folders (e.g., topics/RAG)
    input_dir: Path = field(default_factory=lambda: Path("."))
    # Output directory base
    output_dir: Path = field(default_factory=lambda: Path("output"))
    # Reusable prompts directory (project root)
    prompts_dir: Path = field(default_factory=lambda: Path("prompts"))
    # Gemini model name
    model_name: str = "gemini-2.5-pro"
    # Max retry attempts for LLM calls
    llm_max_retries: int = 3
    # Max retry attempts for PDF parsing
    pdf_max_retries: int = 2
    # Retry base delay in seconds (exponential backoff)
    retry_base_delay: float = 10.0
    # Gemini API thinking budget (token count for extended thinking)
    thinking_budget: int = 8192
    # Final report language (intermediate is always English)
    final_language: str = "English"
    # Target academic conference format (e.g., CVPR, ACL, IEEE, standard)
    target_conference: str = "Standard Academic Style"

    @property
    def topic(self) -> str:
        return self.input_dir.name

    @property
    def topic_output_dir(self) -> Path:
        return self.output_dir / self.topic

    @property
    def state_file(self) -> Path:
        return self.topic_output_dir / "state.json"

    @property
    def readme_path(self) -> Path:
        return self.input_dir / "README.md"

    @property
    def readme_content(self) -> str:
        if self.readme_path.exists():
            return self.readme_path.read_text(encoding="utf-8")
        return f"(No README.md found. Topic: {self.topic})"

    @classmethod
    def from_env_and_args(
        cls,
        input_dir: Path,
        output_dir: Path | None = None,
        prompts_dir: Path | None = None,
        model: str | None = None,
        thinking_budget: int | None = None,
    ) -> "PipelineConfig":
        """Create config from .env variables and CLI args (CLI takes precedence)."""
        return cls(
            input_dir=input_dir,
            output_dir=output_dir or Path(os.getenv("OUTPUT_DIR", "output")),
            prompts_dir=prompts_dir or Path(os.getenv("PROMPTS_DIR", "prompts")),
            model_name=model or os.getenv("MODEL_NAME", "gemini-2.5-pro"),
            thinking_budget=thinking_budget
            or int(os.getenv("THINKING_BUDGET", "8192")),
            final_language=os.getenv("FINAL_LANGUAGE", "English"),
            target_conference=os.getenv("TARGET_CONFERENCE", "Standard Academic Style"),
        )
