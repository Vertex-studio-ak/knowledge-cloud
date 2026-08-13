"""Copy-paste function-calling schemas for OpenAI, Anthropic and Google (§2.2).

Generated from one shared definition so the three formats can never drift apart.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Request

from ..config import API_PREFIX

router = APIRouter(prefix=f"{API_PREFIX}/tool-schemas", tags=["developer"])

SEARCH_DESC = (
    "Search the user's long-term knowledge base (Memory) for information relevant "
    "to a question. Returns the most semantically similar fragments with scores. "
    "Call this whenever you need facts you do not already have in context."
)
INSTRUCTIONS_DESC = (
    "Fetch the user's standing instructions: role, rules and constraints that "
    "always apply. Call this once at the start of a conversation."
)

# Single source of truth -> rendered into each vendor dialect below.
_SEARCH_PARAMS = {
    "query": {
        "type": "string",
        "description": "The natural-language question to look up.",
    },
    "section_id": {
        "type": "string",
        "description": "Optional. Restrict the search to a single Memory section.",
    },
    "top_k": {
        "type": "integer",
        "description": "Optional. How many fragments to return (default 5, max 50).",
    },
}
_INSTRUCTION_PARAMS = {
    "merged": {
        "type": "boolean",
        "description": "Optional. Return all instructions as one concatenated string.",
    }
}


def _openai() -> List[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": "search_knowledge_memory",
                "description": SEARCH_DESC,
                "parameters": {
                    "type": "object",
                    "properties": _SEARCH_PARAMS,
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_knowledge_instructions",
                "description": INSTRUCTIONS_DESC,
                "parameters": {
                    "type": "object", "properties": _INSTRUCTION_PARAMS, "required": [],
                },
            },
        },
    ]


def _anthropic() -> List[dict]:
    return [
        {
            "name": "search_knowledge_memory",
            "description": SEARCH_DESC,
            "input_schema": {
                "type": "object", "properties": _SEARCH_PARAMS, "required": ["query"],
            },
        },
        {
            "name": "get_knowledge_instructions",
            "description": INSTRUCTIONS_DESC,
            "input_schema": {
                "type": "object", "properties": _INSTRUCTION_PARAMS, "required": [],
            },
        },
    ]


def _google() -> List[dict]:
    """Gemini uses OpenAPI-ish types in SCREAMING_CASE."""
    def convert(props: dict) -> dict:
        mapping = {"string": "STRING", "integer": "INTEGER", "boolean": "BOOLEAN"}
        return {
            key: {"type": mapping[val["type"]], "description": val["description"]}
            for key, val in props.items()
        }

    return [{
        "function_declarations": [
            {
                "name": "search_knowledge_memory",
                "description": SEARCH_DESC,
                "parameters": {
                    "type": "OBJECT", "properties": convert(_SEARCH_PARAMS), "required": ["query"],
                },
            },
            {
                "name": "get_knowledge_instructions",
                "description": INSTRUCTIONS_DESC,
                "parameters": {
                    "type": "OBJECT", "properties": convert(_INSTRUCTION_PARAMS), "required": [],
                },
            },
        ]
    }]


def _mapping(base: str) -> dict:
    """How each tool name maps onto the REST contract — so a developer wiring the
    schema into their agent knows exactly what to call."""
    return {
        "search_knowledge_memory": {
            "method": "POST", "url": f"{base}{API_PREFIX}/memory/search",
            "body": {"query": "<query>", "section_id": "<optional>", "top_k": 5},
        },
        "get_knowledge_instructions": {
            "method": "GET", "url": f"{base}{API_PREFIX}/instructions?merged=true",
        },
    }


@router.get("")
def all_schemas(request: Request):
    base = str(request.base_url).rstrip("/")
    return {
        "openai": _openai(),
        "anthropic": _anthropic(),
        "google": _google(),
        "endpoint_mapping": _mapping(base),
        "auth": {"header": "Authorization", "value": "Bearer <your-api-key>"},
    }


@router.get("/{vendor}")
def vendor_schema(vendor: str, request: Request):
    builders = {"openai": _openai, "anthropic": _anthropic, "google": _google}
    builder = builders.get(vendor.lower())
    if builder is None:
        return {"error": f"Unknown vendor '{vendor}'. Use one of: openai, anthropic, google."}
    return {"vendor": vendor.lower(), "tools": builder(),
            "endpoint_mapping": _mapping(str(request.base_url).rstrip("/"))}
