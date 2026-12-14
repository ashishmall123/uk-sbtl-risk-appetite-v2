from typing import Optional, Tuple

from src.llm_router import LLMRouter
from src.prompts import get_prompt
from src.schemas import ApplicationFacts, NodeTelemetry


class FactExtractor:
    """Schema-constrained extractor backed by versioned prompts and LLMRouter."""

    def __init__(self, router: Optional[LLMRouter] = None):
        self.router = router or LLMRouter(timeout_ms=30000)
        self.prompt_spec = get_prompt("extractor")

    def extract(self, wrapped_broker_note: str) -> Tuple[ApplicationFacts, NodeTelemetry]:
        raw_text, latency_ms, prompt_tokens, completion_tokens, model_used = self.router.generate(
            contents=wrapped_broker_note,
            system_instruction=self.prompt_spec.system_prompt,
            temperature=0.0,
            max_output_tokens=1500,
            response_schema=ApplicationFacts,
        )

        facts = ApplicationFacts.model_validate_json(raw_text)
        telemetry = NodeTelemetry(
            node_name=f"Node 2 (Extractor | {self.prompt_spec.version})",
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            model_used=model_used,
        )
        return facts, telemetry
