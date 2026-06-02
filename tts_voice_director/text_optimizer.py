"""Deterministic speakable-text optimizer for TTS Voice Director.

The optimizer is intentionally provider-neutral and stdlib-only.  It rewrites
machine-oriented chat text into a safer spoken form while preserving the raw
input and an auditable list of transformation reason codes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath
import re
from typing import Any, Callable


@dataclass(slots=True)
class SpeakableText:
    original_text: str
    spoken_text: str
    transformations: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_text": self.original_text,
            "spoken_text": self.spoken_text,
            "transformations": list(self.transformations),
            "warnings": list(self.warnings),
            "metadata": dict(self.metadata),
        }


_URL_RE = re.compile(r"https?://[^\s)]+")
_LINK_RE = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)")
_MEDIA_RE = re.compile(r"\bMEDIA:([^\s]+)")
_PATH_RE = re.compile(r"(?<![\w:])(?:~|/Users|/tmp|/var|/opt|/Volumes|/home|/workspace|/private)/(?:[^\s，。！？；：、)\]}>'\"]+/?)+")
_FENCE_RE = re.compile(r"```([\w.+-]*)\n?(.*?)```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`\n]{1,120})`")
_VERSION_RE = re.compile(r"(?:版本\s*)?\bv(\d+(?:\.\d+){1,3})(?:\b|(?=[，。！？\s]))", re.IGNORECASE)
_COMMIT_RE = re.compile(r"\b(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,12}\b", re.IGNORECASE)
_CAMEL_RE = re.compile(r"\b([A-Z]{2,}[A-Za-z]*|[A-Z][a-z]+(?:[A-Z][a-z0-9]+)+)\b")
_JSONISH_RE = re.compile(r"^\s*(?:\{.*\}|\[.*\])\s*$", re.DOTALL)
_LOG_ERROR_RE = re.compile(r"(?:^|\n)(?:\s*(?:ERROR|Error|Exception|Traceback|失败|错误)[:：]?[^\n]*)", re.IGNORECASE)

_PINYIN_DIGITS = {
    "0": "零",
    "1": "一",
    "2": "二",
    "3": "三",
    "4": "四",
    "5": "五",
    "6": "六",
    "7": "七",
    "8": "八",
    "9": "九",
}


class _Recorder:
    def __init__(self) -> None:
        self.transformations: list[dict[str, Any]] = []
        self.warnings: list[str] = []

    def add(self, reason: str, before: str, after: str, **extra: Any) -> None:
        if before == after:
            return
        item: dict[str, Any] = {
            "reason": reason,
            "before_preview": _preview(before),
            "after_preview": _preview(after),
        }
        item.update(extra)
        self.transformations.append(item)

    def warn(self, warning: str) -> None:
        if warning not in self.warnings:
            self.warnings.append(warning)



def optimize_for_tts(text: str, *, language: str = "zh-CN", mode: str = "telegram") -> SpeakableText:
    """Return deterministic speakable text plus an auditable rewrite report."""

    original = "" if text is None else str(text)
    rec = _Recorder()
    spoken = original.replace("\r\n", "\n").replace("\r", "\n")

    spoken = _replace_tables(spoken, rec)
    spoken = _replace_fenced_blocks(spoken, rec)
    spoken = _replace_dense_json_or_log(spoken, rec)
    spoken = _replace_links(spoken, rec)
    spoken = _replace_media(spoken, rec)
    spoken = _replace_paths(spoken, rec)
    spoken = _cleanup_markdown(spoken, rec)
    spoken = _normalize_technical_tokens(spoken, rec)
    spoken = _normalize_symbols(spoken, rec)
    spoken = _shape_sentences(spoken, rec)
    spoken = _normalize_whitespace(spoken, rec)

    metadata = {
        "language": language,
        "mode": mode,
        "original_length": len(original),
        "spoken_length": len(spoken),
        "reason_codes": [t["reason"] for t in rec.transformations],
    }
    return SpeakableText(
        original_text=original,
        spoken_text=spoken,
        transformations=rec.transformations,
        warnings=rec.warnings,
        metadata=metadata,
    )


def _preview(value: str, limit: int = 120) -> str:
    value = value.replace("\n", "\\n")
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _digits_zh(value: str, *, dot: str = "点") -> str:
    return "".join(dot if ch == "." else _PINYIN_DIGITS.get(ch, ch.upper()) for ch in value)


def _filename_spoken(path: str) -> str:
    name = PurePosixPath(path.rstrip("/ ")).name or path.strip("/")
    name = name.replace("_", " ").replace("-", " ")
    return re.sub(r"\.", " 点 ", name).strip()


def _replace_with_record(text: str, pattern: re.Pattern[str], reason: str, repl: Callable[[re.Match[str]], str], rec: _Recorder) -> str:
    changed = False

    def wrapper(match: re.Match[str]) -> str:
        nonlocal changed
        before = match.group(0)
        after = repl(match)
        if before != after:
            changed = True
            rec.add(reason, before, after)
        return after

    out = pattern.sub(wrapper, text)
    return out if changed else text


def _replace_tables(text: str, rec: _Recorder) -> str:
    lines = text.splitlines()
    table_lines = [line for line in lines if line.count("|") >= 2]
    if len(table_lines) < 2:
        return text
    after_lines: list[str] = []
    in_table = False
    rows = 0
    for line in lines:
        if line.count("|") >= 2:
            rows += 1
            if not in_table:
                after_lines.append("这里有一张表格，已转换为摘要朗读。")
                in_table = True
            continue
        in_table = False
        after_lines.append(line)
    after = "\n".join(after_lines)
    rec.add("markdown_table_summarized", text, after, rows=rows)
    if rows > 6:
        rec.warn("table_too_dense_for_full_tts")
    return after


def _replace_fenced_blocks(text: str, rec: _Recorder) -> str:
    def repl(match: re.Match[str]) -> str:
        lang = match.group(1).strip()
        body = match.group(2).strip()
        line_count = len([line for line in body.splitlines() if line.strip()])
        if line_count >= 3 or len(body) > 160 or _looks_like_code(body):
            rec.warn("code_block_summarized")
            suffix = f"，语言是 {lang}" if lang else ""
            return f"下面是一段代码{suffix}，已省略逐字朗读。"
        return body

    return _replace_with_record(text, _FENCE_RE, "code_fence_summarized", repl, rec)


def _replace_dense_json_or_log(text: str, rec: _Recorder) -> str:
    stripped = text.strip()
    if len(stripped) > 80 and (_JSONISH_RE.match(stripped) or _json_density(stripped) > 0.12):
        after = "这里有一段 JSON 结果，已省略朗读。"
        rec.add("dense_json_summarized", text, after)
        rec.warn("json_summarized_for_tts")
        return after
    if "Traceback (most recent call last)" in text or _log_density(text) > 0.25:
        first = _first_error_line(text)
        after = f"这里有一段错误日志，重点是：{first}" if first else "这里有一段错误日志，已省略逐字朗读。"
        rec.add("error_log_summarized", text, after)
        rec.warn("log_summarized_for_tts")
        return after
    return text


def _replace_links(text: str, rec: _Recorder) -> str:
    out = _replace_with_record(text, _LINK_RE, "markdown_link_url_omitted", lambda m: f"{m.group(1)}，链接已省略", rec)
    out = _replace_with_record(out, _URL_RE, "raw_url_omitted", lambda m: "链接已省略", rec)
    return out


def _replace_media(text: str, rec: _Recorder) -> str:
    return _replace_with_record(text, _MEDIA_RE, "media_path_spoken_as_file", lambda m: f"已生成媒体文件 {_filename_spoken(m.group(1))}", rec)


def _replace_paths(text: str, rec: _Recorder) -> str:
    return _replace_with_record(text, _PATH_RE, "path_shortened_to_filename", lambda m: _filename_spoken(m.group(0)), rec)


def _cleanup_markdown(text: str, rec: _Recorder) -> str:
    before = text
    text = _INLINE_CODE_RE.sub(lambda m: m.group(1).replace("_", " "), text)
    text = re.sub(r"(?<!\w)([*_~]{1,3})([^\n]+?)\1", r"\2", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*\d+[.)]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"~~([^\n]+?)~~", r"\1", text)
    if before != text:
        rec.add("markdown_markup_removed", before, text)
    return text


def _normalize_technical_tokens(text: str, rec: _Recorder) -> str:
    replacements = {
        "qwen3_0_6b_local": "Qwen 三，零点六 B，本地后备",
        "TTSPlan": "T T S 计划",
        "VoiceRoute": "Voice Route",
        "Edge adapter": "Edge 适配器",
        "edge adapter": "Edge 适配器",
    }
    for old, new in replacements.items():
        if old in text:
            before = text
            text = text.replace(old, new)
            rec.add("technical_token_normalized", before, text, token=old)

    text = re.sub(r"\bRTF\s+(\d+(?:\.\d+)?)\b", lambda m: "实时因子" + _digits_zh(m.group(1)), text, flags=re.IGNORECASE)
    text = _replace_with_record(text, _VERSION_RE, "version_normalized", lambda m: "版本" + _digits_zh(m.group(1)), rec)
    text = _replace_with_record(text, _COMMIT_RE, "commit_hash_spelled", lambda m: "提交" + _digits_zh(m.group(0), dot=""), rec)

    def camel_repl(match: re.Match[str]) -> str:
        token = match.group(1)
        if token in {"JSON", "URL", "HTTP", "TTS", "SSML", "RTF"}:
            return token
        return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", token)

    return _replace_with_record(text, _CAMEL_RE, "camel_case_spaced", camel_repl, rec)


def _normalize_symbols(text: str, rec: _Recorder) -> str:
    before = text
    text = text.replace("=>", " 然后 ").replace("->", " 然后 ").replace("→", " 然后 ")
    text = text.replace("&", "和")
    text = re.sub(r"(\d+(?:\.\d+)?)%", lambda m: "百分之" + _digits_zh(m.group(1)), text)
    text = re.sub(r"\bRTF\s+(\d+(?:\.\d+)?)\b", lambda m: "实时因子" + _digits_zh(m.group(1)), text, flags=re.IGNORECASE)
    text = re.sub(r"(?<=\S)\s*/\s*(?=\S)", " 或 ", text)
    text = text.replace("#", "编号")
    if before != text:
        rec.add("symbols_normalized", before, text)
    return text


def _shape_sentences(text: str, rec: _Recorder) -> str:
    before = text
    pieces: list[str] = []
    for paragraph in text.split("\n"):
        para = paragraph.strip()
        if not para:
            continue
        if _is_long_sentence(para):
            para = re.sub(r"[;；]", "。", para)
            para = re.sub(r"([，,、])", r"\1 ", para)
            para = re.sub(r"\s+", " ", para).strip()
        pieces.append(para)
    out = "\n".join(pieces)
    if before != out:
        rec.add("long_sentence_shaped", before, out)
    return out


def _normalize_whitespace(text: str, rec: _Recorder) -> str:
    before = text
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    text = re.sub(r"\s+([，。！？；：])", r"\1", text)
    if before != text:
        rec.add("whitespace_normalized", before, text)
    return text


def _looks_like_code(value: str) -> bool:
    markers = ("def ", "class ", "import ", "const ", "let ", "function ", "=>", "{", "}", ";")
    return sum(value.count(marker) for marker in markers) >= 2


def _json_density(value: str) -> float:
    if not value:
        return 0.0
    return sum(value.count(ch) for ch in '{}[]":,') / max(len(value), 1)


def _log_density(value: str) -> float:
    lines = [line for line in value.splitlines() if line.strip()]
    if len(lines) < 3:
        return 0.0
    noisy = [line for line in lines if re.search(r"\b(ERROR|WARN|INFO|DEBUG|Traceback|Exception)\b|\d{4}-\d{2}-\d{2}", line, re.I)]
    return len(noisy) / len(lines)


def _first_error_line(text: str) -> str:
    match = _LOG_ERROR_RE.search(text)
    if match:
        return match.group(0).strip()[:180]
    for line in text.splitlines():
        if line.strip():
            return line.strip()[:180]
    return ""


def _is_long_sentence(value: str) -> bool:
    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", value))
    english_words = len(re.findall(r"\b[A-Za-z]+\b", value))
    return chinese_chars > 45 or english_words > 28
