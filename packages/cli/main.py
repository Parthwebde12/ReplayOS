"""Entry point for the ReplayOS CLI."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any

import uvicorn

from collector import CollectorConfig, create_app
from collector.config import DEFAULT_HOST, DEFAULT_PORT
from compare import compare_traces
from replay import inspect_trace
from storage import StorageRepository, create_db_engine, create_session_factory, init_db

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _build_repo(database_url: str | None) -> tuple[StorageRepository, object]:
    engine = create_db_engine(database_url)
    init_db(engine)
    return StorageRepository(create_session_factory(engine)), engine


def _cmd_serve(args: argparse.Namespace) -> int:
    if args.host not in _LOOPBACK_HOSTS:
        print(
            f"WARNING: Binding ReplayOS collector to non-loopback host '{args.host}'.",
            file=sys.stderr,
        )
    app = create_app(
        CollectorConfig(host=args.host, port=args.port, database_url=args.database_url)
    )
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


def _cmd_traces_list(args: argparse.Namespace) -> int:
    repo, engine = _build_repo(args.database_url)
    try:
        traces = repo.list_traces(limit=args.limit)
        if not traces:
            print("No traces recorded.")
            return 0
        for trace in traces:
            name = trace.name or "-"
            print(f"{trace.trace_id}\t{trace.status}\t{trace.started_at.isoformat()}\t{name}")
        return 0
    finally:
        engine.dispose()  # type: ignore[attr-defined]


def _cmd_traces_show(args: argparse.Namespace) -> int:
    repo, engine = _build_repo(args.database_url)
    try:
        trace = repo.get_trace(args.trace_id)
        if trace is None:
            print(f"Trace not found: {args.trace_id}", file=sys.stderr)
            return 1
        print(f"Trace: {trace.trace_id} ({trace.status}) started={trace.started_at.isoformat()}")
        for ev in trace.events:
            payload_json = json.dumps(ev.payload.model_dump(mode="json"))
            print(f"  #{ev.sequence} [{ev.payload.event_type}] {payload_json}")
        return 0
    finally:
        engine.dispose()  # type: ignore[attr-defined]


def _cmd_traces_delete(args: argparse.Namespace) -> int:
    if not args.yes:
        reply = input(f"Delete trace '{args.trace_id}'? [y/N]: ").strip().lower()
        if reply not in {"y", "yes"}:
            print("Cancelled.")
            return 0
    repo, engine = _build_repo(args.database_url)
    try:
        if not repo.delete_trace(args.trace_id):
            print(f"Trace not found: {args.trace_id}", file=sys.stderr)
            return 1
        print(f"Deleted trace {args.trace_id}")
        return 0
    finally:
        engine.dispose()  # type: ignore[attr-defined]


def _cmd_traces_prune(args: argparse.Namespace) -> int:
    if not args.yes:
        reply = input(f"Prune traces older than {args.older_than} day(s)? [y/N]: ").strip().lower()
        if reply not in {"y", "yes"}:
            print("Cancelled.")
            return 0
    repo, engine = _build_repo(args.database_url)
    try:
        removed = repo.prune_traces(older_than_days=args.older_than)
        print(f"Pruned {removed} trace(s).")
        return 0
    finally:
        engine.dispose()  # type: ignore[attr-defined]


def _cmd_replay(args: argparse.Namespace) -> int:
    if args.mode != "inspect":
        print(
            "Only --mode inspect is supported in the CLI "
            "(mock/live require explicit, safe execution control).",
            file=sys.stderr,
        )
        return 2
    repo, engine = _build_repo(args.database_url)
    try:
        trace = repo.get_trace(args.trace_id)
        if trace is None:
            print(f"Trace not found: {args.trace_id}", file=sys.stderr)
            return 1
        print(f"Replay (inspect): {trace.trace_id} ({len(trace.events)} events)")
        for step in inspect_trace(trace):
            payload_json = json.dumps(step.event.payload.model_dump(mode="json"))
            ev_type = step.event.payload.event_type
            print(f"  [{step.index}] #{step.event.sequence} {ev_type} {payload_json}")
        return 0
    finally:
        engine.dispose()  # type: ignore[attr-defined]


def _format_call(call: Any) -> str:
    args = json.dumps(call.arguments, sort_keys=True)
    return f"{call.tool_name}({args})"


def _cmd_compare(args: argparse.Namespace) -> int:
    repo, engine = _build_repo(args.database_url)
    try:
        left = repo.get_trace(args.left_trace_id)
        right = repo.get_trace(args.right_trace_id)
        if left is None:
            print(f"Trace not found: {args.left_trace_id}", file=sys.stderr)
            return 1
        if right is None:
            print(f"Trace not found: {args.right_trace_id}", file=sys.stderr)
            return 1
        result = compare_traces(left, right)
        print(f"Compare: {left.trace_id} vs {right.trace_id}")
        for block in result.blocks:
            if block.op == "equal" and all(
                l_call.output == r_call.output and l_call.is_error == r_call.is_error
                for l_call, r_call in zip(block.left, block.right, strict=True)
            ):
                for call in block.left:
                    print(f"  = {_format_call(call)}")
                continue
            if block.op == "equal":
                for lcall, rcall in zip(block.left, block.right, strict=False):
                    print(f"  ~ {_format_call(lcall)}")
                    if lcall.output != rcall.output:
                        print(f"      output left:  {json.dumps(lcall.output)}")
                        print(f"      output right: {json.dumps(rcall.output)}")
                    if lcall.is_error != rcall.is_error:
                        print(f"      is_error left:  {lcall.is_error}")
                        print(f"      is_error right: {rcall.is_error}")
                continue
            for call in block.left:
                print(f"  - {_format_call(call)}")
            for call in block.right:
                print(f"  + {_format_call(call)}")
        if not result.has_differences:
            print("No differences.")
        return 0
    finally:
        engine.dispose()  # type: ignore[attr-defined]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="replayos", description="ReplayOS CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    serve_p = sub.add_parser("serve", help="Start the local collector API")
    serve_p.add_argument("--host", default=DEFAULT_HOST)
    serve_p.add_argument("--port", type=int, default=DEFAULT_PORT)
    serve_p.add_argument("--database-url", default=None)
    serve_p.set_defaults(func=_cmd_serve)

    traces_p = sub.add_parser("traces", help="Inspect or manage recorded traces")
    traces_sub = traces_p.add_subparsers(dest="traces_command", required=True)

    list_p = traces_sub.add_parser("list", help="List recorded traces")
    list_p.add_argument("--limit", type=int, default=50)
    list_p.add_argument("--database-url", default=None)
    list_p.set_defaults(func=_cmd_traces_list)

    show_p = traces_sub.add_parser("show", help="Show a trace and its ordered events")
    show_p.add_argument("trace_id")
    show_p.add_argument("--database-url", default=None)
    show_p.set_defaults(func=_cmd_traces_show)

    del_p = traces_sub.add_parser("delete", help="Delete a recorded trace")
    del_p.add_argument("trace_id")
    del_p.add_argument("--yes", action="store_true", help="Skip confirmation prompt")
    del_p.add_argument("--database-url", default=None)
    del_p.set_defaults(func=_cmd_traces_delete)

    prune_p = traces_sub.add_parser("prune", help="Delete traces older than N days")
    prune_p.add_argument("--older-than", type=int, required=True, help="Age threshold in days")
    prune_p.add_argument("--yes", action="store_true", help="Skip confirmation prompt")
    prune_p.add_argument("--database-url", default=None)
    prune_p.set_defaults(func=_cmd_traces_prune)

    replay_p = sub.add_parser("replay", help="Replay a recorded trace (inspect mode)")
    replay_p.add_argument("trace_id")
    replay_p.add_argument("--mode", choices=["inspect", "mock", "live"], default="inspect")
    replay_p.add_argument("--database-url", default=None)
    replay_p.set_defaults(func=_cmd_replay)

    compare_p = sub.add_parser("compare", help="Compare two recorded traces")
    compare_p.add_argument("left_trace_id")
    compare_p.add_argument("right_trace_id")
    compare_p.add_argument("--database-url", default=None)
    compare_p.set_defaults(func=_cmd_compare)

    mcp_p = sub.add_parser("mcp", help="Start the read-only MCP server over stdio")
    mcp_p.add_argument("--database-url", default=None)
    mcp_p.set_defaults(func=_cmd_mcp)

    return parser


def _cmd_mcp(args: argparse.Namespace) -> int:
    from mcp_server import create_server

    repo, engine = _build_repo(args.database_url)
    try:
        server = create_server(repo)
        server.serve_stdio()
        return 0
    finally:
        engine.dispose()  # type: ignore[attr-defined]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ReplayOS CLI."""
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    handler = args.func
    return int(handler(args))
