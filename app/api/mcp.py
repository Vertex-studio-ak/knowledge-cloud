"""MCP server endpoint (§2.2) — JSON-RPC 2.0 over HTTP.

Lets MCP-capable agents (Claude Desktop, Cursor, custom clients) attach the
knowledge base with no integration code: the user pastes a URL and an API key.

Implements the subset that matters for a tool provider:
  initialize / notifications/initialized / tools/list / tools/call / ping
Calls the same retrieval services as REST, so behaviour cannot diverge.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..core.deps import Principal, current_principal
from ..db.session import get_session
from ..services.retrieval import (
    AccessDenied, SectionNotFound, get_instructions, search_memory,
)
from .agent import log_request

router = APIRouter(prefix="/mcp", tags=["mcp"])

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "knowledge-cloud", "version": "1.0.0"}

TOOLS = [
    {
        "name": "search_memory",
        "description": (
            "Search the user's long-term knowledge base for information relevant to a "
            "question. Returns the most semantically similar fragments. Use this "
            "whenever you need facts that are not already in the conversation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The question to look up."},
                "section_id": {"type": "string", "description": "Optional: restrict to one section."},
                "top_k": {"type": "integer", "description": "How many fragments (default 5)."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_instructions",
        "description": (
            "Fetch the user's standing instructions: role, rules and constraints that "
            "always apply. Call once at the start of a conversation."
        ),
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "list_sections",
        "description": "List the knowledge sections this key can reach, with their types.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
]


def _result(request_id: Any, payload: dict) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "result": payload}


def _error(request_id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _text_content(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}]}


def _render_memory(data: dict) -> str:
    """MCP returns text to the model, so format for reading, not for parsing."""
    if not data["results"]:
        return (
            f'No relevant information found for "{data["query"]}".\n'
            "The knowledge base may not cover this topic."
        )
    lines = [f'Found {data["result_count"]} relevant fragment(s) for "{data["query"]}":\n']
    for i, item in enumerate(data["results"], 1):
        lines.append(
            f'--- [{i}] {item["filename"]} (section: {item["section_name"]}, '
            f'relevance: {item["score"]:.3f}) ---\n{item["text"]}\n'
        )
    return "\n".join(lines)


def _render_instructions(data: dict) -> str:
    if not data["sections"]:
        return "No instructions have been configured."
    parts = []
    for section in data["sections"]:
        if section["content"]:
            parts.append(f'## {section["name"]}\n{section["content"]}')
    return "\n\n".join(parts) or "Instruction sections exist but contain no content yet."


def _handle_tool_call(db: Session, principal: Principal, params: dict) -> dict:
    name = params.get("name")
    args = params.get("arguments") or {}
    started = time.perf_counter()

    if name == "search_memory":
        query = (args.get("query") or "").strip()
        if not query:
            return {**_text_content("Error: 'query' is required."), "isError": True}
        try:
            data = search_memory(
                db, principal.user_id, query,
                section_id=args.get("section_id"),
                top_k=int(args.get("top_k") or 5),
                scoped_ids=principal.scoped_section_ids,
            )
        except (SectionNotFound, AccessDenied, ValueError) as exc:
            log_request(db, principal, "/memory/search", query_text=query,
                        status_code=400, transport="mcp")
            return {**_text_content(f"Error: {exc}"), "isError": True}

        log_request(
            db, principal, "/memory/search", section_id=args.get("section_id"),
            query_text=query, top_k=data.get("result_count"),
            result_count=data["result_count"], top_score=data["top_score"],
            latency_ms=int((time.perf_counter() - started) * 1000), transport="mcp",
        )
        return _text_content(_render_memory(data))

    if name == "get_instructions":
        data = get_instructions(db, principal.user_id,
                                scoped_ids=principal.scoped_section_ids, merged=True)
        log_request(db, principal, "/instructions", method="GET",
                    result_count=data["total_sections"],
                    latency_ms=int((time.perf_counter() - started) * 1000), transport="mcp")
        return _text_content(_render_instructions(data))

    if name == "list_sections":
        from sqlalchemy import select
        from ..db.models import Section

        rows = db.execute(
            select(Section).where(Section.user_id == principal.user_id)
        ).scalars().all()
        scoped = principal.scoped_section_ids
        visible = [s for s in rows if not scoped or s.id in scoped]
        log_request(db, principal, "/agent/sections", method="GET",
                    result_count=len(visible), transport="mcp")
        if not visible:
            return _text_content("No sections available for this key.")
        listing = "\n".join(
            f'- {s.name} [{s.type}] id={s.id}' + (f' — {s.description}' if s.description else '')
            for s in visible
        )
        return _text_content(f"Available sections:\n{listing}")

    return {**_text_content(f"Unknown tool: {name}"), "isError": True}


@router.post("")
async def mcp_endpoint(
    request: Request,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_session),
):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(_error(None, -32700, "Parse error"), status_code=200)

    # Batch requests are legal JSON-RPC.
    if isinstance(body, list):
        return JSONResponse([_dispatch(item, db, principal) for item in body])
    return JSONResponse(_dispatch(body, db, principal))


def _dispatch(body: dict, db: Session, principal: Principal) -> Optional[dict]:
    if not isinstance(body, dict):
        return _error(None, -32600, "Invalid Request")

    method = body.get("method")
    request_id = body.get("id")
    params = body.get("params") or {}

    if method == "initialize":
        return _result(request_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        })

    # Notifications have no id and expect no response body.
    if method in ("notifications/initialized", "initialized"):
        return {"jsonrpc": "2.0", "id": request_id, "result": {}} if request_id is not None else \
               {"jsonrpc": "2.0", "result": {}}

    if method == "ping":
        return _result(request_id, {})

    if method == "tools/list":
        return _result(request_id, {"tools": TOOLS})

    if method == "tools/call":
        return _result(request_id, _handle_tool_call(db, principal, params))

    if method in ("resources/list", "prompts/list"):
        key = "resources" if method.startswith("resources") else "prompts"
        return _result(request_id, {key: []})

    return _error(request_id, -32601, f"Method not found: {method}")


@router.get("")
def mcp_info(request: Request):
    """Human-readable discovery aid — GET is not part of the JSON-RPC contract."""
    return {
        "server": SERVER_INFO,
        "protocolVersion": PROTOCOL_VERSION,
        "transport": "http-jsonrpc",
        "endpoint": str(request.url),
        "authentication": "Authorization: Bearer <your-api-key>",
        "tools": [t["name"] for t in TOOLS],
        "usage": "POST JSON-RPC 2.0 requests to this URL.",
    }
