"""LLM provider adapters (Gemini primary, Groq fallback) with retry & cost tracking."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger("twiggy.llm")

# Published indicative per-1M token pricing (USD) for cost accounting (AGENT_DESIGN.md).
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.5-flash": (0.30, 2.50),
    "gemini-2.5-flash": (0.30, 2.50),
    "qwen/qwen3.8-27b": (0.20, 0.60),
    "openai/gpt-oss-120b": (0.15, 0.60),
    "openai/gpt-oss-20b": (0.075, 0.30),
    "llama-3.3-70b-versatile": (0.59, 0.79),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    in_p, out_p = MODEL_PRICING_PER_1M.get(model, (0.30, 1.00))
    return round((input_tokens * in_p + output_tokens * out_p) / 1_000_000.0, 6)


@dataclass
class ToolCallRequest:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResponse:
    provider: str
    model: str
    text: str = ""
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    raw_parts: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


# Tool schemas exposed to the LLM — notice `place_order` is DELIBERATELY ABSENT (OWASP LLM06).
GENIE_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "search_restaurants",
        "description": "Search restaurants in the user's city respecting their diet and allergens.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Dish or restaurant name keyword ONLY (e.g. 'biryani', 'dosa', 'prawn curry', 'Spice House 7'). Do NOT put 'spicy', 'veg', 'jain', 'dinner' here."},
                "cuisine": {"type": "string", "description": "Cuisine like South Indian, North Indian, Chinese, Biryani, Desserts, Street Food, Healthy, Seafood"},
                "veg_only": {"type": "boolean"},
                "max_price": {"type": "integer", "description": "Max dish price in rupees"},
                "min_rating": {"type": "number"},
                "max_eta_minutes": {"type": "integer"},
                "limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "get_menu",
        "description": "Fetch dishes for a specific restaurant ID with safety/orderability flags.",
        "parameters": {
            "type": "object",
            "properties": {"restaurant_id": {"type": "string"}},
            "required": ["restaurant_id"],
        },
    },
    {
        "name": "add_to_cart",
        "description": "Set exact quantity of a dish in the cart (0 removes, max 20). Set replace_cart=true to switch restaurants.",
        "parameters": {
            "type": "object",
            "properties": {
                "dish_id": {"type": "string"},
                "quantity": {"type": "integer"},
                "replace_cart": {"type": "boolean"},
            },
            "required": ["dish_id", "quantity"],
        },
    },
    {
        "name": "view_cart",
        "description": "View the current cart contents, total, and restaurant.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "preview_order",
        "description": "Generate an order preview with Safety Receipt checks and confirmation_id. Optional max_total hard cap.",
        "parameters": {
            "type": "object",
            "properties": {"max_total": {"type": "integer"}},
        },
    },
    {
        "name": "track_order",
        "description": "Track an existing order by order_id.",
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
    {
        "name": "cancel_order",
        "description": "Cancel an order while it is PLACED or ACCEPTED.",
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
]


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout: float = 20.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    async def generate(
        self, system_prompt: str, messages: list[dict[str, Any]]
    ) -> LLMResponse:
        # Use Gemini REST v1beta generateContent via httpx for clean async timeout + zero blocking.
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        contents: list[dict[str, Any]] = []
        for m in messages:
            role = "user" if m["role"] in {"user", "tool"} else "model"
            parts: list[dict[str, Any]] = []
            if m["role"] == "tool":
                parts.append(
                    {
                        "functionResponse": {
                            "name": m["name"],
                            "response": {"result": m["content"]},
                        }
                    }
                )
            elif m["role"] == "assistant" and m.get("raw_parts"):
                # Preserve Gemini 3.x thoughtSignature verbatim across multi-turn tool calls!
                parts.extend(m["raw_parts"])
            elif m["role"] == "assistant" and m.get("tool_calls"):
                if m.get("content"):
                    parts.append({"text": m["content"]})
                for tc in m["tool_calls"]:
                    parts.append(
                        {"functionCall": {"name": tc["name"], "args": tc["arguments"]}}
                    )
            else:
                parts.append({"text": str(m.get("content", ""))})
            contents.append({"role": role, "parts": parts})

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "tools": [{"functionDeclarations": GENIE_TOOL_SCHEMAS}],
            "generationConfig": {"temperature": 0.2},
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, params={"key": self.api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()

        usage = data.get("usageMetadata", {})
        cands = data.get("candidates") or []
        parts = (cands[0].get("content", {}).get("parts") or []) if cands else []
        text_parts: list[str] = []
        calls: list[ToolCallRequest] = []
        for idx, p in enumerate(parts):
            if "text" in p:
                text_parts.append(p["text"])
            if "functionCall" in p:
                fc = p["functionCall"]
                calls.append(
                    ToolCallRequest(
                        id=f"gem_{idx}_{fc.get('name', 'tool')}",
                        name=fc.get("name", ""),
                        arguments=fc.get("args") or {},
                    )
                )
        return LLMResponse(
            provider=self.name,
            model=self.model,
            text="\n".join(text_parts).strip(),
            tool_calls=calls,
            raw_parts=parts,
            input_tokens=int(usage.get("promptTokenCount", 0)),
            output_tokens=int(usage.get("candidatesTokenCount", 0)),
        )


class GroqProvider:
    name = "groq"

    def __init__(self, api_key: str, model: str, timeout: float = 20.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    async def generate(
        self, system_prompt: str, messages: list[dict[str, Any]]
    ) -> LLMResponse:
        import json as _json

        openai_msgs: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for m in messages:
            if m["role"] == "tool":
                openai_msgs.append(
                    {
                        "role": "tool",
                        "tool_call_id": m.get("tool_call_id", "call_0"),
                        "name": m["name"],
                        "content": _json.dumps(m["content"]),
                    }
                )
            elif m["role"] == "assistant" and m.get("tool_calls"):
                openai_msgs.append(
                    {
                        "role": "assistant",
                        "content": m.get("content") or None,
                        "tool_calls": [
                            {
                                "id": tc["id"],
                                "type": "function",
                                "function": {
                                    "name": tc["name"],
                                    "arguments": _json.dumps(tc["arguments"]),
                                },
                            }
                            for tc in m["tool_calls"]
                        ],
                    }
                )
            else:
                openai_msgs.append({"role": m["role"], "content": str(m.get("content", ""))})

        tools = [{"type": "function", "function": s} for s in GENIE_TOOL_SCHEMAS]
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": openai_msgs,
                    "tools": tools,
                    "temperature": 0.2,
                },
            )
            resp.raise_for_status()
            data = resp.json()

        msg = (data.get("choices") or [{}])[0].get("message", {})
        calls: list[ToolCallRequest] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function", {})
            raw_args = fn.get("arguments") or "{}"
            try:
                args = _json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except Exception:
                args = {}
            calls.append(
                ToolCallRequest(
                    id=tc.get("id", "groq_call"),
                    name=fn.get("name", ""),
                    arguments=args if isinstance(args, dict) else {},
                )
            )
        usage = data.get("usage", {})
        return LLMResponse(
            provider=self.name,
            model=self.model,
            text=(msg.get("content") or "").strip(),
            tool_calls=calls,
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
        )


def get_configured_providers() -> list[GeminiProvider | GroqProvider]:
    settings = get_settings()
    providers: list[GeminiProvider | GroqProvider] = []
    if settings.gemini_api_key.strip():
        providers.append(
            GeminiProvider(
                api_key=settings.gemini_api_key.strip(),
                model=settings.gemini_model,
                timeout=settings.llm_timeout_seconds,
            )
        )
    if settings.groq_api_key.strip():
        providers.append(
            GroqProvider(
                api_key=settings.groq_api_key.strip(),
                model=settings.groq_model,
                timeout=settings.llm_timeout_seconds,
            )
        )
    return providers


async def call_llm_with_fallback(
    system_prompt: str, messages: list[dict[str, Any]]
) -> LLMResponse | None:
    """Try primary provider (1 retry), then fallback provider; return None if unavailable."""
    providers = get_configured_providers()
    for provider in providers:
        for attempt in range(2):
            try:
                return await provider.generate(system_prompt, messages)
            except Exception as exc:
                logger.warning(
                    "llm_error provider=%s attempt=%d err=%s",
                    provider.name,
                    attempt + 1,
                    type(exc).__name__,
                )
    return None
