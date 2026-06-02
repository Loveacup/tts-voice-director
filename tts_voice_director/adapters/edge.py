"""Edge SSML compiler for TTS Voice Director plans."""

from __future__ import annotations

from html import escape

from ..schema import TTSPlan, VoiceRoute


def _rate(speed: float) -> str:
    pct = round((speed - 1.0) * 100)
    return f"{pct:+d}%"


def _pitch(pitch: float) -> str:
    return f"{round(pitch):+d}Hz"


def _apply_emphasis(text: str, emphasis: list[str]) -> str:
    escaped = escape(text, quote=False)
    for marker in emphasis:
        if not marker:
            continue
        escaped_marker = escape(marker, quote=False)
        escaped = escaped.replace(escaped_marker, f"<emphasis level=\"moderate\">{escaped_marker}</emphasis>")
    return escaped


def compile_edge_ssml(plan: TTSPlan, route: VoiceRoute) -> str:
    lang = escape(plan.language, quote=True)
    voice = escape(route.voice, quote=True)
    parts = [f'<speak version="1.0" xml:lang="{lang}">', f'<voice name="{voice}">']
    for segment in plan.segments:
        text = _apply_emphasis(segment.text, segment.emphasis)
        attrs: list[str] = []
        if abs(segment.speed - 1.0) > 0.001:
            attrs.append(f'rate="{_rate(segment.speed)}"')
        if abs(segment.pitch) > 0.001:
            attrs.append(f'pitch="{_pitch(segment.pitch)}"')
        if attrs:
            text = f"<prosody {' '.join(attrs)}>{text}</prosody>"
        parts.append(text)
        if segment.pause_after_ms > 0:
            parts.append(f'<break time="{int(segment.pause_after_ms)}ms"/>')
    parts.append("</voice>")
    parts.append("</speak>")
    return "".join(parts)
