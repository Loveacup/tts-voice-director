# TTS Speakable Text Optimizer Implementation Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** Add a content-optimization layer before TTS planning/routing so machine-oriented text becomes natural, unambiguous spoken text.

**Architecture:** Insert a provider-neutral `speakable_text` step before `plan_text`: raw assistant text → `optimize_for_tts(...)` → speakable text + rewrite report → `plan_text` → route/adapter/memory. The optimizer must preserve meaning, avoid invented facts, and expose reversible metadata so logs and memory can compare raw vs spoken output.

**Tech Stack:** Python 3.11 stdlib, dataclasses, regex rules, pytest. No LLM/runtime dependency in MVP.

---

## Problem Statement

Many texts that read well in chat sound strange when spoken:

- Markdown artifacts: bullets, code fences, `inline_code`, tables, links.
- Symbols: `->`, `=>`, `%`, `#`, `&`, `/`, `_`, `v0.2.1`.
- Paths and IDs: `/Users/...`, commit hashes, file names, task IDs.
- Dense parentheticals and slash-separated alternatives.
- Mixed Chinese/English technical terms with no pauses.
- Long sentences that need breath breaks.
- Telegram/agent scaffolding: `MEDIA:`, JSON blobs, stack traces, logs.

The optimizer should not “beautify” content for reading; it should make it **speakable**.

## Design Principles

1. Preserve facts and claims; never invent missing context.
2. Transform for hearing, not for reading.
3. Keep raw text available in metadata.
4. Prefer deterministic rules first; no network/LLM needed in MVP.
5. Provider-neutral: no Edge/Qwen branching in optimizer.
6. Make transformations auditable with reason codes.

## Code Map

Current files:

- `agent/tts_voice_director/planner.py` — currently classifies and segments raw text directly.
- `agent/tts_voice_director/schema.py` — `TTSPlan` metadata can store optimizer report.
- `agent/tts_voice_director/adapters/edge.py` — compiles plan segments to SSML.
- `scripts/tts_voice_director_demo.py` — safe dry-run path.
- `tests/agent/test_tts_voice_director_*.py` — current focused tests.

New files:

- `agent/tts_voice_director/text_optimizer.py`
- `tests/agent/test_tts_voice_director_text_optimizer.py`

Modified files:

- `agent/tts_voice_director/planner.py`
- `scripts/tts_voice_director_demo.py`
- `agent/tts_voice_director/schema.py` only if adding a `SpeakableText` dataclass is chosen.
- `tts-manager` references: `voice-director-architecture.md`, `changelog.md`, optional `voice-testing-protocol.md`.

---

## Proposed API

```python
@dataclass(slots=True)
class SpeakableText:
    original_text: str
    spoken_text: str
    transformations: list[dict]
    warnings: list[str]
    metadata: dict


def optimize_for_tts(text: str, *, language: str = "zh-CN", mode: str = "telegram") -> SpeakableText:
    ...
```

`TTSPlan.metadata` should include:

```json
{
  "speakable_text": {
    "original_text_preview": "...",
    "transformations": [...],
    "warnings": [...]
  }
}
```

---

## Transformation Rules for MVP

### 1. Markdown cleanup

- Remove code fence markers; summarize fenced blocks as “下面是一段代码” only when long.
- Convert bullets into short spoken clauses.
- Strip bold/italic markers: `**完成**` → `完成`.
- Convert links: `[标题](url)` → `标题，链接已省略` by default.
- Convert tables into row summaries or mark as unsuitable for TTS if too large.

### 2. Agent/log artifact handling

- `MEDIA:/path/file.ogg` → `已生成音频文件 file dot ogg` or omit if user-facing audio is attached separately.
- JSON blocks longer than threshold → `这里有一段 JSON 结果，已省略朗读。`
- Stack traces/log blocks → `这里有一段错误日志，重点是：...` if a clear first error line exists.

### 3. Technical token pronunciation

- `TTSPlan` → `T T S Plan` or `TTS 计划` depending mode.
- `VoiceRoute` → `Voice Route` with spaces.
- `qwen3_0_6b_local` → `Qwen 三，零点六 B，本地后备`.
- `v0.2.1` → `版本零点二点一`.
- commit hash `5bde329` → `提交五 B D E 三二九` or omit unless needed.

### 4. Paths and filenames

- Full paths should not be read verbatim unless requested.
- `/Users/alexcai/.hermes/.../formal_report.ogg` → `formal report 点 ogg`.
- Keep exact path in text metadata, not spoken body.

### 5. Numeric and symbol normalization

- `%` → `百分之`.
- `RTF 4.7` → `实时因子四点七`.
- `->` / `→` → `然后`.
- `&` → `和`.
- `/` between alternatives → `或`; in paths handled separately.

### 6. Sentence shaping

- Split sentences longer than 45 Chinese chars or 28 English words.
- Insert natural transitional words sparingly: “先说结论”，“再说风险”。
- Avoid over-formal written phrases when speaking.

### 7. Safety / no-op cases

- If text is already short and natural, return unchanged with empty transformations.
- Never remove warnings, numbers, file names, or provider names unless replacing them with a spoken equivalent.
- If content is too dense for safe deterministic rewrite, return a warning and minimally clean Markdown only.

---

## Task 1: Add schema and optimizer primitives

**Objective:** Create `SpeakableText` and base cleanup functions.

**Files:**
- Create: `agent/tts_voice_director/text_optimizer.py`
- Test: `tests/agent/test_tts_voice_director_text_optimizer.py`

**Tests:**
- Markdown emphasis stripped.
- Links do not read raw URLs.
- Long path is shortened to filename in spoken text.
- Raw text remains in `original_text`.
- Transformations include reason codes.

Command:

```bash
python -m pytest tests/agent/test_tts_voice_director_text_optimizer.py -q -o 'addopts='
```

## Task 2: Add technical token normalization

**Objective:** Make model/provider/file/version tokens pronounceable.

**Tests:**
- `qwen3_0_6b_local` becomes a speakable Chinese phrase.
- `v0.2.1` becomes version wording.
- `TTSPlan -> VoiceRoute` becomes a natural sequence.
- `5bde329` is treated as short commit hash, not a word.

## Task 3: Add dense block handling

**Objective:** Avoid reading JSON/log/code blocks literally.

**Tests:**
- Long JSON block produces a short spoken summary and warning.
- Code fence is summarized or cleaned.
- Stack trace extracts first meaningful error line if present.

## Task 4: Integrate optimizer into planner

**Objective:** `plan_text(..., optimize=True)` uses `optimize_for_tts` before classification/segmentation.

**Files:**
- Modify: `agent/tts_voice_director/planner.py`

**API:**

```python
def plan_text(text: str, *, language: str = "zh-CN", metadata: dict | None = None, optimize: bool = True) -> TTSPlan:
    ...
```

**Tests:**
- `plan.original_text` remains raw input.
- Segments use optimized spoken text.
- Metadata contains optimizer report.
- `optimize=False` preserves previous behavior for tests/backward compatibility.

## Task 5: Update demo and sample set

**Objective:** Let demo show raw vs spoken text and generate before/after samples.

**Files:**
- Modify: `scripts/tts_voice_director_demo.py`

**CLI additions:**

```bash
python scripts/tts_voice_director_demo.py '...' --json --no-memory-write
python scripts/tts_voice_director_demo.py '...' --json --no-optimize --no-memory-write
```

**Verification:**
- Demo JSON includes `spoken_text` and transformation reason codes.
- Demo still does not synthesize by default.

## Task 6: Add regression sample cases

**Objective:** Create a tiny suite of “bad for TTS” texts and expected spoken forms.

**Cases:**
1. Markdown with bullets and link.
2. Technical route sentence: `TTSPlan -> VoiceRoute -> Edge adapter`.
3. Path-heavy status report.
4. JSON/log output.
5. Version/commit/provider summary.

## Task 7: Documentation sync

**Objective:** Update `tts-manager` references.

**Files:**
- `/Users/alexcai/code/jz-skills/hermes/tts-manager/references/voice-director-architecture.md`
- `/Users/alexcai/code/jz-skills/hermes/tts-manager/references/changelog.md`
- Optional: `/Users/alexcai/code/jz-skills/hermes/tts-manager/references/voice-testing-protocol.md`

Record:
- optimizer position in pipeline
- transformation categories
- no-fact-invention rule
- test command outputs

---

## Acceptance Criteria

1. Optimizer handles Markdown, paths, technical tokens, JSON/log blocks, and long sentences.
2. Planner can use optimized text while preserving raw input in metadata.
3. Demo exposes raw vs spoken output.
4. Tests cover at least 15 transformation cases.
5. Existing Voice Director tests and TTS smoke tests still pass.
6. Default `tts.provider` remains unchanged.
7. Skill docs updated and synced.

## Verification Commands

```bash
cd /Users/alexcai/.hermes/hermes-agent
python -m pytest tests/agent/test_tts_voice_director_*.py -q -o 'addopts='
python -m pytest tests/tools/test_tts_command_providers.py tests/tools/test_tts_plugin_dispatch.py tests/tools/test_tts_max_text_length.py -q -o 'addopts='
python scripts/tts_voice_director_demo.py '**完成**：TTSPlan -> VoiceRoute，输出 /Users/alexcai/.hermes/foo.ogg，版本 v0.2.1。' --json --no-memory-write
python scripts/tts_voice_director_demo.py '**完成**：TTSPlan -> VoiceRoute，输出 /Users/alexcai/.hermes/foo.ogg，版本 v0.2.1。' --json --no-optimize --no-memory-write
```

## Implementation Level Options

- **P0 design only:** keep this plan; no code yet.
- **P1 deterministic MVP:** implement stdlib rule-based optimizer and tests. Recommended.
- **P2 LLM rewrite layer:** add optional LLM-assisted rewrite for long prose with strict preservation checks. Defer until deterministic MVP proves gaps.

Recommended next step: **P1 deterministic MVP**. It addresses the obvious “reads weird aloud” failures without adding a new provider, model, or latency source.
