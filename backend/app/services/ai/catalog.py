from __future__ import annotations

from typing import Any

# Default model registry templates per provider with estimated pricing ($ per 1M tokens)
PROVIDER_DEFAULT_MODELS: dict[str, list[dict[str, Any]]] = {
    "gemini": [
        {
            "model_identifier": "gemini-2.5-flash",
            "display_name": "Gemini 2.5 Flash",
            "capabilities": ["text", "vision", "video", "fast", "cost_efficient"],
            "context_window": 1048576,
            "input_cost_per_1m": 0.15,
            "output_cost_per_1m": 0.60,
            "is_expensive": False,
        },
        {
            "model_identifier": "gemini-2.5-pro",
            "display_name": "Gemini 2.5 Pro",
            "capabilities": ["text", "vision", "video", "reasoning"],
            "context_window": 1048576,
            "input_cost_per_1m": 1.25,
            "output_cost_per_1m": 10.00,
            "is_expensive": True,
        },
        {
            "model_identifier": "gemini-2.0-flash-lite",
            "display_name": "Gemini 2.0 Flash-Lite",
            "capabilities": ["text", "fast", "cost_efficient"],
            "context_window": 1048576,
            "input_cost_per_1m": 0.075,
            "output_cost_per_1m": 0.30,
            "is_expensive": False,
        },
    ],
    "openai": [
        {
            "model_identifier": "gpt-4o-mini",
            "display_name": "GPT-4o mini",
            "capabilities": ["text", "vision", "fast", "cost_efficient"],
            "context_window": 128000,
            "input_cost_per_1m": 0.15,
            "output_cost_per_1m": 0.60,
            "is_expensive": False,
        },
        {
            "model_identifier": "gpt-4o",
            "display_name": "GPT-4o",
            "capabilities": ["text", "vision", "reasoning"],
            "context_window": 128000,
            "input_cost_per_1m": 2.50,
            "output_cost_per_1m": 10.00,
            "is_expensive": True,
        },
        {
            "model_identifier": "o3-mini",
            "display_name": "o3-mini",
            "capabilities": ["text", "reasoning"],
            "context_window": 200000,
            "input_cost_per_1m": 1.10,
            "output_cost_per_1m": 4.40,
            "is_expensive": True,
        },
    ],
    "anthropic": [
        {
            "model_identifier": "claude-3-5-haiku-latest",
            "display_name": "Claude 3.5 Haiku",
            "capabilities": ["text", "fast", "cost_efficient"],
            "context_window": 200000,
            "input_cost_per_1m": 0.80,
            "output_cost_per_1m": 4.00,
            "is_expensive": False,
        },
        {
            "model_identifier": "claude-3-7-sonnet-latest",
            "display_name": "Claude 3.7 Sonnet",
            "capabilities": ["text", "vision", "reasoning"],
            "context_window": 200000,
            "input_cost_per_1m": 3.00,
            "output_cost_per_1m": 15.00,
            "is_expensive": True,
        },
    ],
    "ollama": [
        {
            "model_identifier": "llama3.2",
            "display_name": "Llama 3.2 (Local)",
            "capabilities": ["text", "fast", "cost_efficient"],
            "context_window": 128000,
            "input_cost_per_1m": 0.0,
            "output_cost_per_1m": 0.0,
            "is_expensive": False,
        },
        {
            "model_identifier": "llava",
            "display_name": "LLaVA Vision (Local)",
            "capabilities": ["text", "vision", "cost_efficient"],
            "context_window": 32768,
            "input_cost_per_1m": 0.0,
            "output_cost_per_1m": 0.0,
            "is_expensive": False,
        },
    ],
    "openai_compatible": [
        {
            "model_identifier": "default-model",
            "display_name": "Custom Compatible Model",
            "capabilities": ["text", "fast", "cost_efficient"],
            "context_window": 32768,
            "input_cost_per_1m": 0.0,
            "output_cost_per_1m": 0.0,
            "is_expensive": False,
        },
    ],
    "freellmapi": [
        {
            "model_identifier": "auto",
            "display_name": "FreeLLMAPI Auto Router",
            "capabilities": ["text", "vision", "reasoning", "fast", "cost_efficient"],
            "context_window": 128000,
            "input_cost_per_1m": 0.0,
            "output_cost_per_1m": 0.0,
            "is_expensive": False,
        },
    ],
}

TASK_PREFERENCES: dict[str, list[str]] = {
    "simple_title": ["fast", "cost_efficient", "text"],
    "description": ["cost_efficient", "text"],
    "video_analysis": ["video", "vision", "text"],
    "research": ["reasoning", "text"],
    "bulk_metadata": ["cost_efficient", "fast", "text"],
    "error_diagnosis": ["reasoning", "text"],
}
