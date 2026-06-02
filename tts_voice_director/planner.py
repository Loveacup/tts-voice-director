"""Deterministic content planner for the TTS Voice Director MVP."""

from __future__ import annotations

import re

from .schema import TTSPlan, TTSScenario, TTSSegment, Tone
from .text_optimizer import optimize_for_tts

_WARNING = ("失败", "错误", "警告", "blocked", "failed", "error", "warning")
_GOOD = ("完成", "通过", "成功", "done", "passed", "success")
_TECH = ("配置", "provider", "测试", "日志", "schema", "adapter", "manifest", "route", "router")

_SENTENCE_RE = re.compile(r"[^。！？!?\.\n]+[。！？!?\.]?|[^。！？!?\.\n]+$", re.MULTILINE)


def _contains(text: str, words: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(word.lower() in lowered for word in words)


def _classify(text: str) -> tuple[str, str, float, str]:
    if len(text) > 900:
        return (TTSScenario.LONGFORM_READING.value, Tone.CALM.value, 0.45, "longform_stable")
    warning = _contains(text, _WARNING)
    good = _contains(text, _GOOD)
    tech = _contains(text, _TECH)
    if warning:
        return (TTSScenario.WARNING.value, Tone.CONCERNED.value, 0.42, "serious_warning")
    if good:
        return (TTSScenario.GOOD_NEWS.value, Tone.WARM.value, 0.68, "warm_completion")
    if tech:
        return (TTSScenario.TECHNICAL_EXPLANATION.value, Tone.CALM.value, 0.48, "technical_calm")
    return (TTSScenario.FORMAL_REPORT.value, Tone.CALM.value, 0.5, "formal_calm")


def _segments(text: str, tone: str, scenario: str) -> list[TTSSegment]:
    pieces = [m.group(0).strip() for m in _SENTENCE_RE.finditer(text) if m.group(0).strip()]
    if not pieces:
        pieces = [text.strip()] if text.strip() else []
    out: list[TTSSegment] = []
    for piece in pieces:
        end = piece[-1:] if piece else ""
        pause = 600 if end in {"。", "."} else 500 if end in {"！", "!", "？", "?"} else 300
        speed = 0.96 if scenario in {TTSScenario.WARNING.value, TTSScenario.TECHNICAL_EXPLANATION.value} else 1.03 if scenario == TTSScenario.GOOD_NEWS.value else 1.0
        pitch = -1.0 if scenario == TTSScenario.WARNING.value else 1.0 if scenario == TTSScenario.GOOD_NEWS.value else 0.0
        emphasis: list[str] = []
        for marker in ("完成", "通过", "成功", "失败", "错误", "警告"):
            if marker in piece:
                emphasis.append(marker)
        out.append(TTSSegment(text=piece, emotion=tone, speed=speed, pitch=pitch, pause_after_ms=pause, emphasis=emphasis))
    return out


def plan_text(text: str, *, language: str = "zh-CN", metadata: dict | None = None, optimize: bool = True) -> TTSPlan:
    raw_text = text
    plan_metadata = dict(metadata or {})
    planning_text = text
    if optimize:
        speakable = optimize_for_tts(text, language=language)
        planning_text = speakable.spoken_text
        plan_metadata["speakable_text"] = {
            "original_text_preview": speakable.original_text[:240],
            "spoken_text": speakable.spoken_text,
            "transformations": speakable.transformations,
            "warnings": speakable.warnings,
            "metadata": speakable.metadata,
        }
    scenario, tone, energy, style = _classify(planning_text)
    return TTSPlan(
        original_text=raw_text,
        language=language,
        scenario=scenario,
        tone=tone,
        energy=energy,
        global_style=style,
        segments=_segments(planning_text, tone, scenario),
        metadata=plan_metadata,
    )
