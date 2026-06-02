#!/usr/bin/env python3
"""Safe dry-run demo for Hermes TTS Voice Director MVP.

Plans text, routes a voice, compiles provider adapter text, and optionally records
structured memory. It does not call the live TTS synthesis dispatcher.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.tts_voice_director.adapters.edge import compile_edge_ssml
from agent.tts_voice_director.manifest_loader import load_builtin_manifests
from agent.tts_voice_director.memory import append_routing_event, build_routing_memory_event, supermemory_payload
from agent.tts_voice_director.planner import plan_text
from agent.tts_voice_director.router import route_voice


def build_demo(
    text: str,
    *,
    language: str,
    no_memory_write: bool,
    memory_path: str | None,
    optimize: bool = True,
) -> dict:
    plan = plan_text(text, language=language, metadata={"source": "tts_voice_director_demo"}, optimize=optimize)
    route = route_voice(plan, load_builtin_manifests(), require_realtime=True)
    if route.adapter == "edge_ssml":
        compiled_text = compile_edge_ssml(plan, route)
    else:
        compiled_text = " ".join(segment.text for segment in plan.segments)
    event = build_routing_memory_event(plan, route, outcome="demo_dry_run")
    written_path = None
    if not no_memory_write:
        written_path = str(append_routing_event(event, memory_path))
    spoken_text = " ".join(segment.text for segment in plan.segments)
    return {
        "input_text": text,
        "spoken_text": spoken_text,
        "optimizer": plan.metadata.get("speakable_text", {"enabled": False}),
        "plan": plan.to_dict(),
        "route": route.to_dict(),
        "compiled_text": compiled_text,
        "memory_event": event.to_dict(),
        "supermemory_payload": supermemory_payload(event),
        "memory_written_path": written_path,
        "synthesis_called": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TTS Voice Director dry-run demo")
    parser.add_argument("text")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument("--no-memory-write", action="store_true", help="skip local JSONL memory write")
    parser.add_argument("--no-optimize", action="store_true", help="disable deterministic speakable-text optimization")
    parser.add_argument("--memory-path", help="JSONL path for routing memory events")
    parser.add_argument("--language", default="zh-CN")
    args = parser.parse_args(argv)

    result = build_demo(
        args.text,
        language=args.language,
        no_memory_write=args.no_memory_write,
        memory_path=args.memory_path,
        optimize=not args.no_optimize,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(f"provider={result['route']['provider']} voice={result['route']['voice']} confidence={result['route']['confidence']}")
        print(result["compiled_text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
