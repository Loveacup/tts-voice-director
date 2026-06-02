"""TTS Voice Director MVP: provider-neutral planning, routing, adapters, and memory."""

from .manifest_loader import load_builtin_manifests, load_manifest
from .planner import plan_text
from .router import route_voice
from .schema import (
    ProviderManifest,
    RoutingMemoryEvent,
    Tone,
    TTSPlan,
    TTSScenario,
    TTSSegment,
    VoiceCandidate,
    VoiceRoute,
)

__all__ = [
    "ProviderManifest",
    "RoutingMemoryEvent",
    "Tone",
    "TTSPlan",
    "TTSScenario",
    "TTSSegment",
    "VoiceCandidate",
    "VoiceRoute",
    "load_builtin_manifests",
    "load_manifest",
    "plan_text",
    "route_voice",
]
