"""Entry point for the ReplayOS CLI."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

import uvicorn

from collector import CollectorConfig, create_app
from collector.config import DEFAULT_HOST, DEFAULT_PORT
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

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ReplayOS CLI."""
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    handler = args.func
    return int(handler(args))
