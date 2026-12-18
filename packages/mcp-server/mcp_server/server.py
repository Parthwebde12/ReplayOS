"""Stdlib stdio JSON-RPC 2.0 MCP server."""

from __future__ import annotations

import json
import sys
from typing import Any, TextIO

from mcp_server.tools import ToolDefinition, build_read_only_tools
from storage import StorageRepository

MCP_PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "replayos-mcp"
SERVER_VERSION = "0.1.0"


class MCPServer:
    """Read-only MCP server speaking JSON-RPC 2.0 over stdio."""

    def __init__(self, repo: StorageRepository) -> None:
        self._tools: dict[str, ToolDefinition] = build_read_only_tools(repo)

    @property
    def tools(self) -> dict[str, ToolDefinition]:
        """Return registered read-only tools."""
        return dict(self._tools)

    def handle_request(self, request: dict[str, Any]) -> dict[str, Any] | None:
        """Handle a single JSON-RPC 2.0 request (returns None for notifications)."""
        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") or {}

        if not isinstance(method, str):
            return _error_response(req_id, -32600, "Invalid Request: missing method")

        if method == "notifications/initialized":
            return None

        if method == "initialize":
            return _result_response(
                req_id,
                {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                },
            )

        if method == "tools/list":
            tool_list = [
                {
                    "name": t.name,
                    "description": t.description,
                    "inputSchema": t.input_schema,
                }
                for t in self._tools.values()
            ]
            return _result_response(req_id, {"tools": tool_list})

        if method == "tools/call":
            if not isinstance(params, dict):
                return _error_response(req_id, -32602, "Invalid params")
            name = params.get("name")
            arguments = params.get("arguments") or {}
            if not isinstance(name, str) or name not in self._tools:
                return _error_response(req_id, -32602, f"Unknown tool: {name!r}")
            if not isinstance(arguments, dict):
                return _error_response(req_id, -32602, "Tool arguments must be an object")
            try:
                result = self._tools[name].handler(arguments)
            except (ValueError, LookupError) as exc:
                return _error_response(req_id, -32602, str(exc))
            return _result_response(
                req_id,
                {
                    "content": [{"type": "text", "text": json.dumps(result)}],
                    "isError": False,
                },
            )

        return _error_response(req_id, -32601, f"Method not found: {method}")

    def serve_stdio(
        self,
        stdin: TextIO = sys.stdin,
        stdout: TextIO = sys.stdout,
    ) -> None:
        """Read newline-delimited JSON-RPC 2.0 requests from stdin and write responses to stdout."""
        for line in stdin:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                request = json.loads(stripped)
            except json.JSONDecodeError as exc:
                response: dict[str, Any] | None = _error_response(
                    None, -32700, f"Parse error: {exc}"
                )
            else:
                if not isinstance(request, dict):
                    response = _error_response(None, -32600, "Invalid Request: expected object")
                else:
                    response = self.handle_request(request)

            if response is not None:
                stdout.write(json.dumps(response) + "\n")
                stdout.flush()


def create_server(repo: StorageRepository) -> MCPServer:
    """Create a read-only MCPServer instance."""
    return MCPServer(repo)


def _result_response(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error_response(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}
