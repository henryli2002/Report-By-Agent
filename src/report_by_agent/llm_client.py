"""LLM client wrapper with retry logic using Google GenAI."""

import time
import logging

from google import genai
from google.genai import types
from pydantic import BaseModel

from report_by_agent.config import PipelineConfig

logger = logging.getLogger(__name__)


class LLMClient:
    """Wrapper around Gemini API with exponential backoff retry."""

    def __init__(self, config: PipelineConfig):
        self.config = config
        self.client = genai.Client()

    def generate(
        self,
        prompt: str,
        system_instruction: str | None = None,
        response_schema: type[BaseModel] | None = None,
    ) -> str | BaseModel:
        """Call Gemini with retry logic. Returns the generated text or a parsed Pydantic object."""
        last_error: Exception | None = None

        for attempt in range(1, self.config.llm_max_retries + 1):
            try:
                logger.info(f"LLM call attempt {attempt}/{self.config.llm_max_retries}")

                config_kwargs = {
                    "system_instruction": system_instruction,
                    "temperature": 1.0,
                }

                if response_schema:
                    config_kwargs["response_mime_type"] = "application/json"
                    config_kwargs["response_schema"] = response_schema
                else:
                    config_kwargs["thinking_config"] = types.ThinkingConfig(
                        thinking_budget=self.config.thinking_budget,
                    )

                response = self.client.models.generate_content(
                    model=self.config.model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(**config_kwargs),
                )

                if response_schema:
                    if not response.parsed:
                        raise ValueError("LLM returned empty structured response")
                    return response.parsed

                # Extract text from response, skipping thinking parts
                parts = []
                for candidate in response.candidates:
                    for part in candidate.content.parts:
                        if part.text and not part.thought:
                            parts.append(part.text)
                result = "\n".join(parts)
                if not result.strip():
                    raise ValueError("LLM returned empty response")
                return result

            except Exception as e:
                last_error = e
                if attempt < self.config.llm_max_retries:
                    delay = self.config.retry_base_delay * (2 ** (attempt - 1))
                    logger.warning(f"LLM call failed: {e}. Retrying in {delay}s...")
                    time.sleep(delay)
                else:
                    logger.error(
                        f"LLM call failed after {self.config.llm_max_retries} attempts: {e}"
                    )

        raise RuntimeError(
            f"LLM call failed after {self.config.llm_max_retries} attempts"
        ) from last_error
