"""Extensible manifest-driven voice router for TTS Voice Director."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .schema import ProviderManifest, TTSPlan, VoiceCandidate, VoiceRoute


@dataclass(slots=True)
class _ScoredVoice:
    score: float
    manifest: ProviderManifest
    voice: VoiceCandidate
    reasons: list[str]


def _list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(x) for x in value]
    return [str(value)]


def _memory_adjustment(provider: str, voice: str, memory_hints: list[dict] | None, reasons: list[str]) -> float:
    adjustment = 0.0
    for hint in memory_hints or []:
        if hint.get("provider") not in (None, provider):
            continue
        if hint.get("voice") not in (None, voice):
            continue
        artifact = hint.get("artifact")
        if artifact:
            adjustment -= float(hint.get("penalty", 15.0))
            reasons.append(f"memory_penalty:{artifact}")
        if hint.get("approved") or hint.get("user_feedback") in {"approved", "positive", "liked"}:
            adjustment += float(hint.get("boost", 10.0))
            reasons.append("memory_boost:approved")
        if hint.get("score_delta"):
            adjustment += float(hint["score_delta"])
            reasons.append("memory_score_delta")
    return adjustment


def _score_voice(plan: TTSPlan, manifest: ProviderManifest, voice: VoiceCandidate, memory_hints: list[dict] | None, require_realtime: bool) -> _ScoredVoice:
    score = 0.0
    reasons: list[str] = []

    if plan.language in manifest.languages or plan.language == voice.language:
        score += 30
        reasons.append("language_match")
    else:
        score -= 35
        reasons.append("language_mismatch")

    if plan.tone in voice.tone_fit or plan.tone in voice.tags:
        score += 16
        reasons.append("tone_fit")
    if plan.scenario in voice.tags:
        score += 12
        reasons.append("scenario_fit")

    priority = float(manifest.routing.get("priority", 0))
    score += priority / 5.0
    reasons.append("routing_priority")

    if require_realtime:
        realtime_fit = str(manifest.routing.get("realtime_fit", "")).lower()
        low_latency = bool(manifest.capabilities.get("low_latency"))
        if low_latency or realtime_fit == "high":
            score += 18
            reasons.append("realtime_fit")
        else:
            score -= 18
            reasons.append("realtime_penalty")

    risks = set(_list(manifest.constraints.get("artifact_risk"))) | set(voice.artifact_risk)
    if "low" in risks:
        risks.remove("low")
    if risks:
        score -= 8 * len(risks)
        reasons.append("artifact_risk_penalty")
    else:
        score += 6
        reasons.append("low_artifact_risk")

    needs_prosody = any(abs(s.speed - 1.0) > 0.001 or abs(s.pitch) > 0.001 or s.emphasis for s in plan.segments)
    if needs_prosody:
        if manifest.capabilities.get("ssml") or manifest.capabilities.get("prosody_control"):
            score += 8
            reasons.append("prosody_capability_fit")
        else:
            score -= 8
            reasons.append("prosody_capability_penalty")
    if plan.metadata.get("requires_instruction_control") or plan.metadata.get("requires_emotion_control"):
        cap_name = "instruction_control" if plan.metadata.get("requires_instruction_control") else "emotion_control"
        if manifest.capabilities.get(cap_name):
            score += 12
            reasons.append(f"{cap_name}_fit")
        else:
            score -= 18
            reasons.append(f"{cap_name}_penalty")

    score += _memory_adjustment(manifest.provider, voice.id, memory_hints, reasons)
    return _ScoredVoice(score=score, manifest=manifest, voice=voice, reasons=reasons)


def route_voice(
    plan: TTSPlan,
    manifests: list[ProviderManifest],
    *,
    memory_hints: list[dict] | None = None,
    require_realtime: bool = True,
) -> VoiceRoute:
    scored: list[_ScoredVoice] = []
    for manifest in manifests:
        for voice in manifest.voices:
            scored.append(_score_voice(plan, manifest, voice, memory_hints, require_realtime))
    if not scored:
        raise ValueError("no voices available in provider manifests")
    scored.sort(key=lambda item: item.score, reverse=True)
    best = scored[0]
    fallback_chain = [
        {
            "provider": item.manifest.provider,
            "voice": item.voice.id,
            "adapter": item.manifest.adapter,
            "score": round(item.score, 3),
            "reason_codes": item.reasons,
        }
        for item in scored[:5]
    ]
    confidence = max(0.01, min(0.99, best.score / 100.0))
    return VoiceRoute(
        provider=best.manifest.provider,
        voice=best.voice.id,
        adapter=best.manifest.adapter,
        confidence=round(confidence, 3),
        fallback_chain=fallback_chain,
        reason_codes=best.reasons,
        metadata={"score": round(best.score, 3), "manifest_type": best.manifest.type},
    )
