"""Provider-neutral schemas for the Hermes TTS Voice Director MVP."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class TTSScenario(str, Enum):
    FORMAL_REPORT = "formal_report"
    GOOD_NEWS = "good_news"
    WARNING = "warning"
    COMFORT = "comfort"
    TECHNICAL_EXPLANATION = "technical_explanation"
    LONGFORM_READING = "longform_reading"
    GENERIC = "generic"


class Tone(str, Enum):
    CALM = "calm"
    SERIOUS = "serious"
    WARM = "warm"
    EXCITED = "excited"
    CONCERNED = "concerned"
    APOLOGETIC = "apologetic"
    NEUTRAL = "neutral"


def _value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    return value


def _enum_value(value: Any, enum_cls: type[Enum]) -> str:
    if isinstance(value, enum_cls):
        return value.value
    if value is None:
        return ""
    return str(value)


@dataclass(slots=True)
class TTSSegment:
    text: str
    emotion: str = Tone.NEUTRAL.value
    speed: float = 1.0
    pitch: float = 0.0
    pause_after_ms: int = 300
    emphasis: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "emotion": _value(self.emotion),
            "speed": self.speed,
            "pitch": self.pitch,
            "pause_after_ms": self.pause_after_ms,
            "emphasis": list(self.emphasis),
        }


@dataclass(slots=True)
class TTSPlan:
    original_text: str
    language: str = "zh-CN"
    scenario: str = TTSScenario.GENERIC.value
    tone: str = Tone.NEUTRAL.value
    energy: float = 0.5
    global_style: str = "neutral"
    segments: list[TTSSegment] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    version: str = "tts_voice_director.v1"

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "original_text": self.original_text,
            "language": self.language,
            "scenario": _enum_value(self.scenario, TTSScenario),
            "tone": _enum_value(self.tone, Tone),
            "energy": self.energy,
            "global_style": self.global_style,
            "segments": [s.to_dict() for s in self.segments],
            "metadata": dict(self.metadata),
        }


@dataclass(slots=True)
class VoiceCandidate:
    id: str
    display: str | None = None
    language: str | None = None
    gender: str | None = None
    tone_fit: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    artifact_risk: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VoiceCandidate":
        return cls(
            id=str(data["id"]),
            display=data.get("display"),
            language=data.get("language"),
            gender=data.get("gender"),
            tone_fit=[str(x) for x in data.get("tone_fit", [])],
            tags=[str(x) for x in data.get("tags", [])],
            artifact_risk=[str(x) for x in data.get("artifact_risk", [])],
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "display": self.display,
            "language": self.language,
            "gender": self.gender,
            "tone_fit": list(self.tone_fit),
            "tags": list(self.tags),
            "artifact_risk": list(self.artifact_risk),
        }


@dataclass(slots=True)
class ProviderManifest:
    provider: str
    adapter: str
    type: str = "command"
    languages: list[str] = field(default_factory=list)
    voices: list[VoiceCandidate] = field(default_factory=list)
    capabilities: dict[str, Any] = field(default_factory=dict)
    constraints: dict[str, Any] = field(default_factory=dict)
    routing: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProviderManifest":
        if not isinstance(data, dict):
            raise ValueError("provider manifest must be a mapping")
        if not data.get("provider"):
            raise ValueError("provider manifest missing provider")
        voices = data.get("voices", [])
        if not isinstance(voices, list):
            raise ValueError("provider manifest voices must be a list")
        capabilities = data.get("capabilities") or {}
        if not isinstance(capabilities, dict):
            raise ValueError("provider manifest capabilities must be a mapping")
        normalized_caps: dict[str, Any] = {}
        for key, val in capabilities.items():
            if isinstance(val, str):
                lowered = val.lower()
                if lowered in {"true", "yes"}:
                    val = True
                elif lowered in {"false", "no"}:
                    val = False
            normalized_caps[str(key)] = val
        return cls(
            provider=str(data["provider"]),
            adapter=str(data.get("adapter", "plain_text_command")),
            type=str(data.get("type", "command")),
            languages=[str(x) for x in data.get("languages", [])],
            voices=[VoiceCandidate.from_dict(v) for v in voices],
            capabilities=normalized_caps,
            constraints=dict(data.get("constraints") or {}),
            routing=dict(data.get("routing") or {}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "adapter": self.adapter,
            "type": self.type,
            "languages": list(self.languages),
            "voices": [v.to_dict() for v in self.voices],
            "capabilities": dict(self.capabilities),
            "constraints": dict(self.constraints),
            "routing": dict(self.routing),
        }


@dataclass(slots=True)
class VoiceRoute:
    provider: str
    voice: str
    adapter: str
    confidence: float
    fallback_chain: list[dict[str, Any]] = field(default_factory=list)
    reason_codes: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "voice": self.voice,
            "adapter": self.adapter,
            "confidence": self.confidence,
            "fallback_chain": list(self.fallback_chain),
            "reason_codes": list(self.reason_codes),
            "metadata": dict(self.metadata),
        }


@dataclass(slots=True)
class RoutingMemoryEvent:
    event_type: str
    timestamp: str
    plan: TTSPlan | dict[str, Any]
    route: VoiceRoute | dict[str, Any]
    outcome: str = "generated"
    artifact: str | None = None
    user_feedback: str | None = None
    score_delta: float = 0.0
    output_path: str | None = None

    @classmethod
    def now(
        cls,
        *,
        plan: TTSPlan,
        route: VoiceRoute,
        outcome: str = "generated",
        artifact: str | None = None,
        user_feedback: str | None = None,
        score_delta: float = 0.0,
        output_path: str | None = None,
    ) -> "RoutingMemoryEvent":
        return cls(
            event_type="tts_routing_outcome",
            timestamp=datetime.now(timezone.utc).isoformat(),
            plan=plan,
            route=route,
            outcome=outcome,
            artifact=artifact,
            user_feedback=user_feedback,
            score_delta=score_delta,
            output_path=output_path,
        )

    def to_dict(self) -> dict[str, Any]:
        plan = self.plan.to_dict() if isinstance(self.plan, TTSPlan) else dict(self.plan)
        route = self.route.to_dict() if isinstance(self.route, VoiceRoute) else dict(self.route)
        return {
            "event_type": self.event_type,
            "timestamp": self.timestamp,
            "plan": plan,
            "route": route,
            "outcome": self.outcome,
            "artifact": self.artifact,
            "user_feedback": self.user_feedback,
            "score_delta": self.score_delta,
            "output_path": self.output_path,
        }
