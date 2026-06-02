"""Structured memory helpers for TTS Voice Director routing outcomes."""

from __future__ import annotations

import json
from pathlib import Path

from hermes_constants import get_hermes_dir

from .schema import RoutingMemoryEvent, TTSPlan, VoiceRoute


def build_routing_memory_event(
    plan: TTSPlan,
    route: VoiceRoute,
    *,
    outcome: str = "generated",
    artifact: str | None = None,
    user_feedback: str | None = None,
    output_path: str | None = None,
) -> RoutingMemoryEvent:
    if isinstance(artifact, str) and artifact.strip().lower() in {"", "none", "null", "no", "false"}:
        artifact = None
    score_delta = 0.0
    if artifact:
        score_delta -= 1.0
    if user_feedback in {"approved", "positive", "liked"}:
        score_delta += 1.0
    return RoutingMemoryEvent.now(
        plan=plan,
        route=route,
        outcome=outcome,
        artifact=artifact,
        user_feedback=user_feedback,
        score_delta=score_delta,
        output_path=output_path,
    )


def default_memory_path() -> Path:
    base = get_hermes_dir("memory/tts-routing", "tts-routing-memory")
    return base / "routing-events.jsonl"


def append_routing_event(event: RoutingMemoryEvent, path: str | Path | None = None) -> Path:
    target = Path(path) if path is not None else default_memory_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event.to_dict(), ensure_ascii=False, sort_keys=True) + "\n")
    return target


def supermemory_payload(event: RoutingMemoryEvent) -> dict:
    data = event.to_dict()
    plan = data["plan"]
    route = data["route"]
    return {
        "type": "tts_routing_outcome",
        "scenario": plan.get("scenario"),
        "tone": plan.get("tone"),
        "language": plan.get("language"),
        "provider": route.get("provider"),
        "voice": route.get("voice"),
        "confidence": route.get("confidence"),
        "artifact": data.get("artifact"),
        "feedback": data.get("user_feedback"),
        "outcome": data.get("outcome"),
        "timestamp": data.get("timestamp"),
        "score_delta": data.get("score_delta"),
        "text_preview": plan.get("original_text", "")[:240],
    }
