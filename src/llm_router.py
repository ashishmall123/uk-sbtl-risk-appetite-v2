import os
import random
import time
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple, Type

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel

load_dotenv()


@dataclass(frozen=True)
class ModelRoute:
    provider: str  # "gemini" | "openai_compat" | "huggingface"
    model_name: str


@dataclass(frozen=True)
class RouterResponse:
    text: str
    latency_ms: int
    prompt_tokens: int
    completion_tokens: int
    model_used: str
    fallback_triggered: bool
    estimated_cost_usd: float


# Approximate per-1M token rates (USD) for FinOps telemetry attribution
MODEL_PRICE_PER_1M_USD: dict[str, tuple[float, float]] = {
    "gemini/gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini/gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini/gemini-2.5-flash": (0.30, 2.50),
    "openai/gpt-4o-mini": (0.15, 0.60),
    "hf/Qwen/Qwen2.5-7B-Instruct": (0.06, 0.24),
    "hf/Qwen/Qwen4-35B-A3B:cheapest": (0.06, 0.24),
}


def estimate_cost_usd(model_label: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Compute estimated USD spend from token counts and price-book rates."""
    in_rate, out_rate = MODEL_PRICE_PER_1M_USD.get(model_label, (0.25, 1.00))
    cost = (prompt_tokens / 1_000_000.0) * in_rate + (completion_tokens / 1_000_000.0) * out_rate
    return round(cost, 6)


DEFAULT_ROUTES: List[ModelRoute] = [
    ModelRoute(provider="gemini", model_name=os.getenv("GEMINI_PRIMARY_MODEL", "gemini-3.5-flash-lite")),
    ModelRoute(provider="gemini", model_name=os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.5-flash")),
]
if os.getenv("OPENAI_API_KEY"):
    DEFAULT_ROUTES.append(
        ModelRoute(provider="openai_compat", model_name=os.getenv("OPENAI_FALLBACK_MODEL", "gpt-4o-mini"))
    )
if os.getenv("HF_TOKEN"):
    DEFAULT_ROUTES.append(
        ModelRoute(provider="huggingface", model_name=os.getenv("HF_FALLBACK_MODEL", "Qwen/Qwen2.5-7B-Instruct"))
    )


class LLMRouter:
    """Multi-provider LLM router with transient retry backoff, circuit-breaker failover, and FinOps telemetry."""

    def __init__(self, timeout_ms: int = 30000, max_retries_per_route: int = 3):
        self.gemini_api_key = os.getenv("GEMINI_API_KEY")
        self.gemini_client = (
            genai.Client(
                api_key=self.gemini_api_key,
                http_options=types.HttpOptions(timeout=timeout_ms),
            )
            if self.gemini_api_key
            else None
        )
        self.max_retries_per_route = max(1, max_retries_per_route)
        self._tripped_routes: dict[str, float] = {}
        self._cooldown_sec = 60.0

    def _is_tripped(self, route: ModelRoute) -> bool:
        key = f"{route.provider}:{route.model_name}"
        tripped_at = self._tripped_routes.get(key)
        if tripped_at is None:
            return False
        if (time.monotonic() - tripped_at) > self._cooldown_sec:
            del self._tripped_routes[key]
            return False
        return True

    def _trip_circuit(self, route: ModelRoute) -> None:
        self._tripped_routes[f"{route.provider}:{route.model_name}"] = time.monotonic()

    @staticmethod
    def _is_transient_error(exc: Exception) -> bool:
        err_str = str(exc).upper()
        return any(
            token in err_str
            for token in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED", "TIMEOUT")
        )

    def count_tokens(self, text: str, model_name: Optional[str] = None) -> int:
        """Uses native Gemini count_tokens() with tiktoken / heuristic fallback."""
        if not text:
            return 0
        target_model = model_name or os.getenv("GEMINI_PRIMARY_MODEL", "gemini-3.5-flash-lite")

        if self.gemini_client:
            try:
                res = self.gemini_client.models.count_tokens(model=target_model, contents=text)
                total = getattr(res, "total_tokens", None)
                if isinstance(total, int) and total > 0:
                    return total
            except Exception:
                pass

        try:
            import tiktoken  # type: ignore

            enc = tiktoken.get_encoding("cl100k_base")
            return len(enc.encode(text))
        except Exception:
            return max(1, int(len(text.split()) * 1.33))

    def _invoke_single_route(
        self,
        route: ModelRoute,
        contents: str,
        system_instruction: str,
        temperature: float,
        max_output_tokens: int,
        response_schema: Optional[Type[BaseModel]],
        start_time: float,
    ) -> Tuple[str, int, int, int, str]:
        if route.provider == "gemini":
            if not self.gemini_client:
                raise RuntimeError("GEMINI_API_KEY not configured")
            cfg_kwargs: dict[str, Any] = {
                "system_instruction": system_instruction,
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
            }
            if response_schema is not None:
                cfg_kwargs["response_mime_type"] = "application/json"
                cfg_kwargs["response_schema"] = response_schema

            response = self.gemini_client.models.generate_content(
                model=route.model_name,
                contents=contents,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            usage = getattr(response, "usage_metadata", None)
            p_tok = getattr(usage, "prompt_token_count", 0) or self.count_tokens(
                f"{system_instruction}\n{contents}", route.model_name
            )
            c_tok = getattr(usage, "candidates_token_count", 0) or self.count_tokens(
                response.text or "", route.model_name
            )
            return (response.text or "").strip(), latency_ms, p_tok, c_tok, f"gemini/{route.model_name}"

        if route.provider == "openai_compat":
            from openai import OpenAI  # type: ignore

            oai = OpenAI(
                api_key=os.getenv("OPENAI_API_KEY"),
                base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            )
            kwargs: dict[str, Any] = {
                "model": route.model_name,
                "temperature": temperature,
                "max_tokens": max_output_tokens,
                "messages": [
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": contents},
                ],
            }
            if response_schema is not None:
                kwargs["response_format"] = {"type": "json_object"}
            comp = oai.chat.completions.create(**kwargs)
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            txt = (comp.choices[0].message.content or "").strip()
            usage = getattr(comp, "usage", None)
            p_tok = getattr(usage, "prompt_tokens", 0) or self.count_tokens(contents)
            c_tok = getattr(usage, "completion_tokens", 0) or self.count_tokens(txt)
            return txt, latency_ms, p_tok, c_tok, f"openai/{route.model_name}"

        if route.provider == "huggingface":
            from huggingface_hub import InferenceClient  # type: ignore

            hf = InferenceClient(token=os.getenv("HF_TOKEN"))
            comp = hf.chat_completion(
                model=route.model_name,
                messages=[
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": contents},
                ],
                temperature=max(0.01, temperature),
                max_tokens=max_output_tokens,
            )
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            txt = (comp.choices[0].message.content or "").strip()
            p_tok = self.count_tokens(f"{system_instruction}\n{contents}")
            c_tok = self.count_tokens(txt)
            return txt, latency_ms, p_tok, c_tok, f"hf/{route.model_name}"

        raise ValueError(f"Unsupported provider: {route.provider}")

    def generate_with_telemetry(
        self,
        contents: str,
        system_instruction: str,
        temperature: float = 0.0,
        max_output_tokens: int = 1500,
        response_schema: Optional[Type[BaseModel]] = None,
        routes: Optional[List[ModelRoute]] = None,
    ) -> RouterResponse:
        """Executes generation with retry backoff + circuit breaker and returns full FinOps telemetry."""
        active_routes = routes or DEFAULT_ROUTES
        start_time = time.perf_counter()
        last_error: Optional[Exception] = None

        for route_idx, route in enumerate(active_routes):
            if self._is_tripped(route):
                continue

            for attempt in range(self.max_retries_per_route):
                try:
                    txt, latency_ms, p_tok, c_tok, model_label = self._invoke_single_route(
                        route=route,
                        contents=contents,
                        system_instruction=system_instruction,
                        temperature=temperature,
                        max_output_tokens=max_output_tokens,
                        response_schema=response_schema,
                        start_time=start_time,
                    )
                    return RouterResponse(
                        text=txt,
                        latency_ms=latency_ms,
                        prompt_tokens=p_tok,
                        completion_tokens=c_tok,
                        model_used=model_label,
                        fallback_triggered=(route_idx > 0),
                        estimated_cost_usd=estimate_cost_usd(model_label, p_tok, c_tok),
                    )
                except Exception as exc:
                    last_error = exc
                    if self._is_transient_error(exc) and attempt < self.max_retries_per_route - 1:
                        time.sleep((2 ** (attempt + 1)) + random.uniform(0.2, 0.8))
                        continue
                    if self._is_transient_error(exc):
                        self._trip_circuit(route)
                    break

        raise RuntimeError(f"LLMRouter failed across all active routes: {last_error}")

    def generate(
        self,
        contents: str,
        system_instruction: str,
        temperature: float = 0.0,
        max_output_tokens: int = 1500,
        response_schema: Optional[Type[BaseModel]] = None,
        routes: Optional[List[ModelRoute]] = None,
    ) -> Tuple[str, int, int, int, str]:
        """Backward-compatible 5-tuple wrapper around generate_with_telemetry()."""
        res = self.generate_with_telemetry(
            contents=contents,
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            response_schema=response_schema,
            routes=routes,
        )
        return res.text, res.latency_ms, res.prompt_tokens, res.completion_tokens, res.model_used
