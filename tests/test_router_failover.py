from unittest.mock import patch

from src.llm_router import LLMRouter, ModelRoute, estimate_cost_usd


def test_router_failover_and_circuit_breaker():
    router = LLMRouter(max_retries_per_route=2)
    routes = [
        ModelRoute(provider="gemini", model_name="gemini-3.5-flash-lite"),
        ModelRoute(provider="huggingface", model_name="Qwen/Qwen2.5-7B-Instruct"),
    ]

    call_log = []

    def fake_invoke(route, contents, system_instruction, temperature, max_output_tokens, response_schema, start_time):
        call_log.append(f"{route.provider}/{route.model_name}")
        if route.provider == "gemini":
            raise RuntimeError("503 UNAVAILABLE: upstream model overloaded")
        return "APPROVED_WITH_CONDITIONS", 42, 1000, 200, f"hf/{route.model_name}"

    with patch("src.llm_router.time.sleep", return_value=None), patch.object(
        router, "_invoke_single_route", side_effect=fake_invoke
    ):
        res1 = router.generate_with_telemetry(
            contents="Evaluate case",
            system_instruction="Be concise",
            routes=routes,
        )
        assert res1.text == "APPROVED_WITH_CONDITIONS"
        assert res1.model_used == "hf/Qwen/Qwen2.5-7B-Instruct"
        assert res1.fallback_triggered is True
        assert res1.estimated_cost_usd > 0.0
        assert router._is_tripped(routes[0]) is True

        # Second call should bypass tripped primary route immediately (0 retries on gemini)
        call_log.clear()
        res2 = router.generate_with_telemetry(
            contents="Evaluate second case",
            system_instruction="Be concise",
            routes=routes,
        )
        assert res2.fallback_triggered is True
        assert call_log == ["huggingface/Qwen/Qwen2.5-7B-Instruct"]


def test_finops_cost_estimation():
    cost = estimate_cost_usd("gemini/gemini-3.5-flash-lite", prompt_tokens=1_000_000, completion_tokens=1_000_000)
    assert cost == 2.80