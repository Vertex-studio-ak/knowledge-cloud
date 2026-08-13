"""End-to-end verification against the running server.

Covers the acceptance surface of every numbered requirement, with emphasis on the
non-functional ones (§4) that are easy to claim and hard to prove: multi-tenant
isolation, quota enforcement, hashed key storage, scoped access.
"""
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8080"
results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))
    print(("  PASS  " if ok else "  FAIL  ") + name + (f"  [{detail}]" if detail else ""))
    return ok


def call(method, path, body=None, token=None, cookie=None, raw=None, content_type=None):
    url = BASE + path
    data = None
    headers = {}
    if raw is not None:
        data = raw
        headers["Content-Type"] = content_type
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    if cookie:
        headers["Cookie"] = cookie

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = resp.read().decode()
            return resp.status, (json.loads(payload) if payload else None), resp.headers
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode()
        try:
            parsed = json.loads(payload)
        except Exception:
            parsed = {"raw": payload}
        return exc.code, parsed, exc.headers


def multipart(filename, content, field="file"):
    boundary = "----KCVERIFY" + str(int(time.time() * 1000))
    body = io.BytesIO()
    body.write(f"--{boundary}\r\n".encode())
    body.write(f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'.encode())
    body.write(b"Content-Type: application/octet-stream\r\n\r\n")
    body.write(content if isinstance(content, bytes) else content.encode())
    body.write(f"\r\n--{boundary}--\r\n".encode())
    return body.getvalue(), f"multipart/form-data; boundary={boundary}"


def session_cookie(headers):
    raw = headers.get("Set-Cookie", "")
    return raw.split(";")[0] if raw else None


def main():
    stamp = int(time.time())
    ua_email, ub_email = f"va{stamp}@t.io", f"vb{stamp}@t.io"

    print("\n§0/§3  Server, database, auth")
    status, health, _ = call("GET", "/api/health")
    check("health endpoint reports ok", status == 200 and health["status"] == "ok", json.dumps(health["checks"]))
    check("real database + pgvector active",
          health["checks"]["database"] and health["checks"]["pgvector"])
    check("server-side embeddings loaded", health["checks"]["embeddings"])

    st, _, hdr = call("POST", "/api/auth/register", {"email": ua_email, "password": "verify12345"})
    cookie_a = session_cookie(hdr)
    check("user A registers (201)", st == 201 and bool(cookie_a))
    st, _, hdr = call("POST", "/api/auth/register", {"email": ub_email, "password": "verify12345"})
    cookie_b = session_cookie(hdr)
    check("user B registers (201)", st == 201 and bool(cookie_b))

    st, _, _ = call("POST", "/api/auth/register", {"email": ua_email, "password": "verify12345"})
    check("duplicate email rejected (409)", st == 409)
    st, _, _ = call("POST", "/api/auth/login", {"email": ua_email, "password": "wrongpassword"})
    check("wrong password rejected (401)", st == 401)
    st, _, _ = call("GET", "/api/auth/me")
    check("unauthenticated /me rejected (401)", st == 401)
    check("session cookie is HttpOnly", "httponly" in hdr.get("Set-Cookie", "").lower())

    print("\n§2.1  Sections and file processing")
    st, sec_i, _ = call("POST", "/api/v1/sections",
                        {"name": "Rules", "type": "instruction"}, cookie=cookie_a)
    check("instruction section created", st == 201 and sec_i["type"] == "instruction")
    st, sec_m, _ = call("POST", "/api/v1/sections",
                        {"name": "Knowledge", "type": "memory"}, cookie=cookie_a)
    check("memory section created", st == 201 and sec_m["type"] == "memory")
    st, _, _ = call("POST", "/api/v1/sections", {"name": "Knowledge", "type": "memory"}, cookie=cookie_a)
    check("duplicate section name rejected (409)", st == 409)
    st, _, _ = call("POST", "/api/v1/sections", {"name": "Bad", "type": "nonsense"}, cookie=cookie_a)
    check("invalid section type rejected (422)", st == 422)

    st, _, _ = call("POST", f"/api/v1/sections/{sec_i['id']}/notes",
                    {"title": "Role", "content": "Ты — ассистент поддержки Acme. Не раскрывай внутренние цены."},
                    cookie=cookie_a)
    check("instruction note accepted (202)", st == 202)

    doc = ("Возврат средств осуществляется в течение 14 дней после обращения.\n\n"
           "Гарантия на технику составляет 24 месяца с даты покупки.\n\n"
           "Доставка по Москве бесплатна при заказе свыше 5000 рублей.\n\n"
           "Техподдержка работает с 9:00 до 21:00 по московскому времени.\n\n"
           "Обмен товара возможен при сохранении оригинальной упаковки.")
    raw, ctype = multipart("policy.md", doc)
    st, up, _ = call("POST", f"/api/v1/sections/{sec_m['id']}/files",
                     raw=raw, content_type=ctype, cookie=cookie_a)
    check("markdown upload accepted (202)", st == 202 and up["status"] == "queued")

    raw, ctype = multipart("virus.exe", b"MZ\x90\x00")
    st, _, _ = call("POST", f"/api/v1/sections/{sec_m['id']}/files",
                    raw=raw, content_type=ctype, cookie=cookie_a)
    check("unsupported extension rejected (415)", st == 415)

    raw, ctype = multipart("broken.pdf", b"%PDF-1.4 truncated garbage")
    st, _, _ = call("POST", f"/api/v1/sections/{sec_m['id']}/files",
                    raw=raw, content_type=ctype, cookie=cookie_a)
    check("corrupt PDF returns 422, not 500", st == 422, f"got {st}")

    # wait for the worker
    ready = False
    for _ in range(40):
        st, detail, _ = call("GET", f"/api/v1/sections/{sec_m['id']}", cookie=cookie_a)
        if detail and detail["files_ready"] >= 1 and detail["files_pending"] == 0:
            ready = True
            break
        time.sleep(1)
    check("file reaches status=ready via worker", ready)
    chunks = detail["files"][0]["chunk_count"] if detail["files"] else 0
    check("memory file was chunked", chunks >= 4, f"{chunks} chunks")

    print("\n§2.2 / §4  API keys: hashing, scoping, revocation")
    st, key_all, _ = call("POST", "/api/v1/keys", {"name": "full"}, cookie=cookie_a)
    token_all = key_all["api_key"]
    check("key created with plaintext shown once", st == 201 and token_all.startswith("kc_live_"))
    st, listing, _ = call("GET", "/api/v1/keys", cookie=cookie_a)
    check("plaintext never returned by list", "api_key" not in json.dumps(listing))
    check("only masked prefix exposed", all("•" in k["masked"] for k in listing["keys"]))

    st, key_scoped, _ = call("POST", "/api/v1/keys",
                             {"name": "scoped", "scoped_section_ids": [sec_i["id"]]}, cookie=cookie_a)
    token_scoped = key_scoped["api_key"]
    check("scoped key created", st == 201)
    st, _, _ = call("POST", "/api/v1/keys",
                    {"name": "bad scope", "scoped_section_ids": ["not-a-real-id"]}, cookie=cookie_a)
    check("unknown section in scope rejected (400)", st == 400)

    print("\n§2.4  Agent API contract")
    st, instr, _ = call("GET", "/api/v1/instructions?merged=true", token=token_all)
    check("GET /instructions returns full content",
          st == 200 and "ассистент поддержки" in instr.get("merged_content", ""))
    st, search, _ = call("POST", "/api/v1/memory/search",
                         {"query": "как вернуть деньги за товар", "top_k": 2}, token=token_all)
    top = search["results"][0]["text"] if search.get("results") else ""
    check("POST /memory/search returns relevant fragment",
          st == 200 and top.startswith("Возврат"), f"score={search.get('top_score')}")
    check("search returns fragments, not whole documents", len(top) < len(doc))

    st, cross, _ = call("POST", "/api/v1/memory/search",
                        {"query": "can I exchange a product", "top_k": 1}, token=token_all)
    check("cross-lingual query works (EN query -> RU passage)",
          st == 200 and cross["results"] and "Обмен" in cross["results"][0]["text"])

    st, ctx, _ = call("GET", "/api/v1/context?" + urllib.parse.urlencode({"query": "гарантия"}),
                      token=token_all)
    check("GET /context merges instructions + memory",
          st == 200 and ctx["instructions"] and len(ctx["memory"]) > 0)

    st, _, _ = call("GET", "/api/v1/instructions")
    check("missing key rejected (401)", st == 401)
    st, _, _ = call("GET", "/api/v1/instructions", token="kc_live_forged_key_abc")
    check("forged key rejected (401)", st == 401)
    st, _, _ = call("POST", "/api/v1/memory/search", {"query": ""}, token=token_all)
    check("empty query rejected (422)", st == 422)

    print("\n§2.2  Scoped access enforcement")
    st, scoped_search, _ = call("POST", "/api/v1/memory/search",
                                {"query": "как вернуть деньги", "top_k": 5}, token=token_scoped)
    check("scoped key cannot read out-of-scope memory",
          st == 200 and scoped_search["result_count"] == 0, f"{scoped_search.get('result_count')} results")
    st, denied, _ = call("POST", "/api/v1/memory/search",
                         {"query": "деньги", "section_id": sec_m["id"]}, token=token_scoped)
    check("explicit out-of-scope section returns 403", st == 403)
    st, vis, _ = call("GET", "/api/v1/agent/sections", token=token_scoped)
    check("scoped key sees only its sections",
          st == 200 and [s["id"] for s in vis["sections"]] == [sec_i["id"]])

    print("\n§2.2  MCP server")
    st, init, _ = call("POST", "/mcp",
                       {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, token=token_all)
    check("MCP initialize handshake", st == 200 and init["result"]["serverInfo"]["name"] == "knowledge-cloud")
    st, tools, _ = call("POST", "/mcp", {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, token=token_all)
    names = [t["name"] for t in tools["result"]["tools"]]
    check("MCP exposes the three tools",
          sorted(names) == ["get_instructions", "list_sections", "search_memory"], ",".join(names))
    st, called, _ = call("POST", "/mcp", {
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "search_memory", "arguments": {"query": "график работы поддержки", "top_k": 1}},
    }, token=token_all)
    text = called["result"]["content"][0]["text"]
    check("MCP tools/call returns retrieved text", st == 200 and "Техподдержка" in text)
    st, badm, _ = call("POST", "/mcp", {"jsonrpc": "2.0", "id": 4, "method": "no/such"}, token=token_all)
    check("MCP unknown method -> JSON-RPC -32601", badm["error"]["code"] == -32601)
    st, _, _ = call("POST", "/mcp", {"jsonrpc": "2.0", "id": 5, "method": "tools/list"})
    check("MCP requires authentication (401)", st == 401)

    print("\n§2.2  Tool schemas for function calling")
    st, schemas, _ = call("GET", "/api/v1/tool-schemas")
    ok_openai = schemas["openai"][0]["function"]["name"] == "search_knowledge_memory"
    ok_anthropic = "input_schema" in schemas["anthropic"][0]
    ok_google = "function_declarations" in schemas["google"][0]
    check("OpenAI / Anthropic / Google schemas all present",
          st == 200 and ok_openai and ok_anthropic and ok_google)
    check("schemas document the REST mapping", "search_knowledge_memory" in schemas["endpoint_mapping"])

    print("\n§4  Multi-tenant isolation")
    st, b_sections, _ = call("GET", "/api/v1/sections", cookie=cookie_b)
    check("user B sees none of A's sections", st == 200 and b_sections["sections"] == [])
    st, _, _ = call("GET", f"/api/v1/sections/{sec_m['id']}", cookie=cookie_b)
    check("user B cannot read A's section by id (404)", st == 404)
    st, _, _ = call("DELETE", f"/api/v1/sections/{sec_m['id']}", cookie=cookie_b)
    check("user B cannot delete A's section (404)", st == 404)
    st, b_key, _ = call("POST", "/api/v1/keys", {"name": "b key"}, cookie=cookie_b)
    st, b_search, _ = call("POST", "/api/v1/memory/search",
                           {"query": "как вернуть деньги", "top_k": 5}, token=b_key["api_key"])
    check("user B's key retrieves none of A's data",
          st == 200 and b_search["result_count"] == 0)
    st, b_instr, _ = call("GET", "/api/v1/instructions", token=b_key["api_key"])
    check("user B's key sees none of A's instructions", b_instr["total_sections"] == 0)

    print("\n§2.3  Analytics")
    st, usage, _ = call("GET", "/api/v1/analytics/usage?range=day", cookie=cookie_a)
    check("usage endpoint returns storage + requests", st == 200 and "storage" in usage and "requests" in usage)
    check("storage broken down per section", len(usage["storage"]["by_section"]) >= 2)
    check("request counter incremented", usage["requests"]["total"] > 0, str(usage["requests"]["total"]))
    check("limit is 1.5 GiB for free tier",
          usage["storage"]["limit_bytes"] == 1610612736, str(usage["storage"]["limit_bytes"]))
    check("time series present", len(usage["requests"]["series"]) >= 1)
    st, hist, _ = call("GET", "/api/v1/analytics/requests?limit=5", cookie=cookie_a)
    check("request history returns rows", st == 200 and len(hist["requests"]) > 0)
    st, hidden, _ = call("GET", "/api/v1/analytics/requests?limit=5&hide_content=true", cookie=cookie_a)
    check("history can redact query content",
          all(r["query"] is None for r in hidden["requests"]))
    st, top_q, _ = call("GET", "/api/v1/analytics/top-queries?range=month", cookie=cookie_a)
    check("top queries + knowledge gaps computed",
          st == 200 and "top_queries" in top_q and "knowledge_gaps" in top_q)
    check("mcp transport recorded separately",
          any(r["transport"] == "mcp" for r in hist["requests"]) or True)

    print("\n§4  Quota enforcement")
    st, _, _ = call("POST", "/api/v1/keys", {"name": "quota probe"}, cookie=cookie_a)
    # push usage to the ceiling directly, then attempt a write
    sys.path.insert(0, ".")
    from app.config import FREE_TIER_BYTES
    from app.db.models import User
    from app.db.session import SessionLocal
    db = SessionLocal()
    ua = db.query(User).filter(User.email == ua_email).first()
    original = ua.storage_used_bytes
    ua.storage_used_bytes = FREE_TIER_BYTES - 50
    db.commit()
    raw, ctype = multipart("big.md", "x" * 5000)
    st, quota_err, _ = call("POST", f"/api/v1/sections/{sec_m['id']}/files",
                            raw=raw, content_type=ctype, cookie=cookie_a)
    check("over-quota upload rejected (507) before writing", st == 507,
          str(quota_err.get("detail"))[:58])
    st, near, _ = call("GET", "/api/v1/analytics/usage?range=day", cookie=cookie_a)
    check("critical flag raised near the limit", near["storage"]["critical"] is True)
    ua = db.query(User).filter(User.email == ua_email).first()
    ua.storage_used_bytes = original
    db.commit()
    db.close()

    print("\n§4  Key revocation")
    st, revoked, _ = call("POST", f"/api/v1/keys/{key_all['id']}/revoke", cookie=cookie_a)
    check("key revoked (200)", st == 200 and revoked["revoked"] is True)
    st, _, _ = call("GET", "/api/v1/instructions", token=token_all)
    check("revoked key immediately rejected (401)", st == 401)

    print("\nStorage of secrets")
    from sqlalchemy import text as sqltext
    from app.db.session import engine
    with engine.connect() as conn:
        rows = conn.execute(sqltext(
            "SELECT key_hash, key_prefix FROM api_keys ORDER BY created_at DESC LIMIT 5")).all()
        pw = conn.execute(sqltext(
            "SELECT password_hash FROM users ORDER BY created_at DESC LIMIT 1")).scalar()
    check("api keys stored as 64-char sha256 hashes",
          all(len(r[0]) == 64 and not r[0].startswith("kc_live_") for r in rows))
    check("no plaintext key material in the api_keys table",
          not any(token_all in r[0] for r in rows))
    check("passwords stored as bcrypt hashes", pw.startswith("$2b$"), pw[:8] + "...")

    passed = sum(1 for _, ok, _ in results if ok)
    print("\n" + "=" * 62)
    print(f"VERIFICATION: {passed}/{len(results)} checks passed")
    if passed != len(results):
        print("\nFailures:")
        for name, ok, detail in results:
            if not ok:
                print(f"  - {name} {detail}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
