"""Minimal MCP server over stdio (newline-delimited JSON-RPC 2.0). Standard library only."""
import json
import sys

PROTOCOL = "2025-06-18"
SUPPORTED = {"2024-11-05", "2025-03-26", PROTOCOL}


def example(schema):
    if schema.get("type") == "object":
        return {k: example(v) for k, v in schema.get("properties", {}).items()}
    if schema.get("type") == "array":
        return [example(schema.get("items", {}))]
    return "..."


def check_arguments(tool_name, schema, arguments):
    """Say what is wrong and show the right shape, including inside lists."""
    def wrong(value, spec):
        if spec.get("type") == "object":
            if not isinstance(value, dict):
                return "expected an object"
            missing = [k for k in spec.get("required", []) if k not in value]
            if missing:
                return f"missing {missing}"
            if spec is schema and set(value) - set(spec.get("properties", {})):
                return f"unknown {sorted(set(value) - set(spec.get('properties', {})))}"
            return next(filter(None, (wrong(value[k], s) for k, s in spec.get("properties", {}).items() if k in value)), None)
        if spec.get("type") == "array":
            if not isinstance(value, list):
                return "expected a list"
            return next(filter(None, (wrong(v, spec.get("items", {})) for v in value)), None)
        return None if isinstance(value, str) else "expected text"
    problem = wrong(arguments, schema)
    if problem:
        raise ValueError(f"{tool_name}: {problem}. Send exactly this shape: {json.dumps(example(schema))}")


def handle(msg, name, tools):
    """Return the response dict for one message, or None for notifications."""
    if not isinstance(msg, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None or method is None:  # notifications, and responses to us
        return None
    if not isinstance(params, dict):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "params must be an object"}}

    def ok(result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    if method == "initialize":
        asked = params.get("protocolVersion")
        return ok({"protocolVersion": asked if asked in list(SUPPORTED) else PROTOCOL,
                   "capabilities": {"tools": {}}, "serverInfo": {"name": name, "version": "0.1.0"}})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": [{"name": n, "description": t["description"], "inputSchema": t["schema"]}
                             for n, t in tools.items()]})
    if method == "tools/call":
        wanted = params.get("name")
        tool = tools.get(wanted) if isinstance(wanted, str) else None
        if not tool:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "unknown tool"}}
        try:
            arguments = params.get("arguments") or {}
            check_arguments(wanted, tool["schema"], arguments)
            out = tool["fn"](**arguments)
            return ok({"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=1)}],
                       "isError": False})
        except Exception as exc:  # the model needs to see the reason and retry
            return ok({"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found"}}


def serve(name, tools):
    # MCP messages are UTF-8. Windows would otherwise read them in its own code page and garble the text.
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = handle(msg, name, tools)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
