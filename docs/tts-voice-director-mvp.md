# TTS Voice Director MVP Implementation Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** Build a provider-extensible Voice Director MVP for Hermes TTS: content-aware tone planning, voice/provider routing, Edge SSML adapter, and structured routing memory write-back hooks, without changing the default TTS provider.

**Architecture:** Add a small provider-neutral package under `agent/tts_voice_director/`. The existing `tools/tts_tool.py` remains the synthesis dispatcher; the MVP adds optional planning/routing helpers that can be called by tests, future CLI/gateway integration, or explicit wrappers. Provider-specific behavior lives in manifests and adapters; core routing must not special-case concrete future providers beyond reading declared capabilities.

**Tech Stack:** Python 3.11, dataclasses/Enum/JSON, PyYAML already in project, pytest. No new runtime dependency.

---

## Code Map

- Existing TTS entry point: `tools/tts_tool.py::text_to_speech_tool(text, output_path=None)`.
- Existing provider resolution: `tools/tts_tool.py::_load_tts_config()`, `_get_provider()`, command providers under `tts.providers.<name>`, plugin providers via `agent/tts_provider.py`.
- Existing TTS tests: `tests/tools/test_tts_*`, especially command provider/plugin/provider behavior.
- Existing provider abstraction: `agent/tts_provider.py::TTSProvider` for plugin providers.
- New MVP should not mutate default config and should not route actual production calls automatically unless future integration enables it.

## Acceptance Criteria

1. `TTSPlan`, `VoiceRoute`, `RoutingMemoryEvent`, and `ProviderManifest` exist as typed provider-neutral schemas.
2. Edge and Qwen local provider manifests can be loaded from YAML.
3. Router selects a provider/voice based on scenario, language, latency, artifact risk, instruction/SSML capabilities, and optional prior memory signals.
4. Edge adapter compiles `TTSPlan` into SSML-like text suitable for Edge TTS input, including pauses, rate, pitch, and emphasis where possible.
5. Memory writer creates structured JSONL events locally and exposes a serializable payload suitable for Supermemory write-back.
6. Tests cover schema serialization, manifest loading, routing/fallback, Edge adapter compilation, and memory event writing.
7. Existing TTS tests still pass for the touched area.
8. `tts-manager` skill references are updated with the MVP design/result.

## Non-Goals

- Do not switch `tts.provider` away from Edge.
- Do not download new TTS models.
- Do not make Qwen 0.6B pretend to support instruction/emotion control.
- Do not add provider-specific branches to the core router; use manifests/adapters.
- Do not require network calls in unit tests.

---

### Task 1: Add provider-neutral schema models

**Objective:** Create core schema dataclasses for content planning, voice routing, provider manifests, and routing memory.

**Files:**
- Create: `agent/tts_voice_director/__init__.py`
- Create: `agent/tts_voice_director/schema.py`
- Test: `tests/agent/test_tts_voice_director_schema.py`

**Step 1: Write failing tests**

Create tests that assert:
- `TTSPlan(...).to_dict()` contains version, language, scenario, segments.
- `ProviderManifest.from_dict()` normalizes capability flags and voices.
- `VoiceRoute(...).to_dict()` includes `fallback_chain` and `reason_codes`.
- `RoutingMemoryEvent(...).to_dict()` is JSON-serializable.

Run:
```bash
cd /Users/alexcai/.hermes/hermes-agent
python -m pytest tests/agent/test_tts_voice_director_schema.py -q -o 'addopts='
```
Expected: FAIL because modules do not exist.

**Step 2: Implement schema.py**

Implement with stdlib only:
- `TTSScenario` enum or string constants: `formal_report`, `good_news`, `warning`, `comfort`, `technical_explanation`, `longform_reading`, `generic`.
- `Tone` enum/string constants: `calm`, `serious`, `warm`, `excited`, `concerned`, `apologetic`, `neutral`.
- `TTSSegment`: text, emotion, speed, pitch, pause_after_ms, emphasis list.
- `TTSPlan`: original_text, language, scenario, tone, energy, global_style, segments, metadata, version.
- `VoiceCandidate`: id, display, language, gender, tone_fit, tags, artifact_risk.
- `ProviderManifest`: provider, adapter, type, languages, voices, capabilities, constraints, routing.
- `VoiceRoute`: provider, voice, adapter, confidence, fallback_chain, reason_codes, metadata.
- `RoutingMemoryEvent`: event_type, timestamp, plan, route, outcome, artifact, user_feedback, score_delta.

Each class should have `to_dict()`; manifest should have `from_dict()`.

**Step 3: Run tests**

Run same pytest command. Expected: PASS.

---

### Task 2: Add manifest loading and baseline manifests

**Objective:** Register Edge and Qwen local capabilities in YAML so routing is data-driven.

**Files:**
- Create: `agent/tts_voice_director/manifests/edge.yaml`
- Create: `agent/tts_voice_director/manifests/qwen3_0_6b_local.yaml`
- Create: `agent/tts_voice_director/manifest_loader.py`
- Test: `tests/agent/test_tts_voice_director_manifests.py`

**Step 1: Write failing tests**

Tests should load bundled manifests and assert:
- Edge: `provider=edge`, `adapter=edge_ssml`, `ssml=true`, `streaming=false/unknown`, language includes `zh-CN`, low artifact risk.
- Qwen 0.6B: `provider=qwen3_0_6b_local`, `adapter=plain_text_command`, `instruction_control=false`, `artifact_risk` includes `start_noise`, fallback priority.
- Loader rejects missing `provider` or invalid YAML shape.

**Step 2: Implement manifests**

Edge manifest should include likely Chinese voices:
- `zh-CN-XiaoxiaoNeural`: calm/warm/general
- `zh-CN-YunxiNeural`: narrative/technical
- `zh-CN-XiaoyiNeural`: warm/good_news

Qwen manifest should include known tested voices:
- `Serena`, `Sofia`, `Vivian`, `Mia`, `Azia`, plus notes that 0.6B has no instruction control and start artifact risk.

**Step 3: Implement loader**

Functions:
- `load_manifest(path: str | Path) -> ProviderManifest`
- `load_builtin_manifests() -> list[ProviderManifest]`

Use `yaml.safe_load`.

**Step 4: Run tests**

```bash
python -m pytest tests/agent/test_tts_voice_director_manifests.py -q -o 'addopts='
```
Expected: PASS.

---

### Task 3: Implement content planner and extensible voice router

**Objective:** Convert text to a lightweight `TTSPlan` and select a `VoiceRoute` using manifests and optional memory hints.

**Files:**
- Create: `agent/tts_voice_director/planner.py`
- Create: `agent/tts_voice_director/router.py`
- Test: `tests/agent/test_tts_voice_director_router.py`

**Step 1: Write failing tests**

Cover:
- Warning/error text routes to serious/concerned tone.
- Good-news text routes to warm/excited tone.
- Long text prefers low-latency stable provider over Qwen fallback.
- If plan requires emotion/instruction control, providers without that capability get penalized but not hard-coded by name.
- Memory hints can penalize a voice with `artifact=start_noise` or boost a user-approved voice.
- Router returns fallback chain.

**Step 2: Implement planner**

Function:
```python
def plan_text(text: str, *, language: str = "zh-CN", metadata: dict | None = None) -> TTSPlan:
    ...
```

Use deterministic rules for MVP:
- Error/warning keywords: `失败`, `错误`, `警告`, `blocked`, `failed` -> warning/concerned.
- Completion keywords: `完成`, `通过`, `成功`, `done`, `passed` -> good_news/warm.
- Technical keywords: `配置`, `provider`, `测试`, `日志`, `schema`, `adapter` -> technical_explanation/calm.
- Default -> formal_report/calm.

Segment by Chinese/English sentence punctuation. Add pause_after_ms 300-600 depending on punctuation/scenario.

**Step 3: Implement router**

Function:
```python
def route_voice(plan: TTSPlan, manifests: list[ProviderManifest], *, memory_hints: list[dict] | None = None, require_realtime: bool = True) -> VoiceRoute:
    ...
```

Scoring dimensions:
- language support
- tone fit in voice tags
- low latency when `require_realtime`
- artifact risk penalty
- instruction/SSML capability fit
- routing priority
- memory boosts/penalties

No provider-name special cases except data read from manifest.

**Step 4: Run tests**

```bash
python -m pytest tests/agent/test_tts_voice_director_router.py -q -o 'addopts='
```
Expected: PASS.

---

### Task 4: Implement Edge adapter and structured memory writer

**Objective:** Compile plans to Edge-compatible SSML-ish text and write structured routing outcome events.

**Files:**
- Create: `agent/tts_voice_director/adapters/__init__.py`
- Create: `agent/tts_voice_director/adapters/edge.py`
- Create: `agent/tts_voice_director/memory.py`
- Test: `tests/agent/test_tts_voice_director_edge_memory.py`

**Step 1: Write failing tests**

Cover:
- Edge adapter inserts `<break time="...ms"/>` between segments.
- Edge adapter applies rate/pitch with `<prosody>` when segment speed/pitch differs from neutral.
- Edge adapter escapes XML special chars.
- Memory writer writes one JSONL line to a provided temp path.
- Memory payload has stable keys suitable for Supermemory: scenario, tone, provider, voice, confidence, artifact, feedback.

**Step 2: Implement Edge adapter**

Function:
```python
def compile_edge_ssml(plan: TTSPlan, route: VoiceRoute) -> str:
    ...
```

Keep output conservative. If Hermes Edge path does not formally parse full SSML, this adapter is still an MVP compiler artifact; tests validate deterministic output. Do not wire into production synthesis yet without a follow-up compatibility test.

**Step 3: Implement memory writer**

Functions:
```python
def build_routing_memory_event(plan, route, *, outcome="generated", artifact=None, user_feedback=None, output_path=None) -> RoutingMemoryEvent: ...
def append_routing_event(event: RoutingMemoryEvent, path: str | Path | None = None) -> Path: ...
def supermemory_payload(event: RoutingMemoryEvent) -> dict: ...
```

Default local path must be profile-safe using `get_hermes_dir("memory/tts-routing")` or equivalent profile-aware helper if available; tests should pass explicit temp path to avoid touching real profile memory.

**Step 4: Run tests**

```bash
python -m pytest tests/agent/test_tts_voice_director_edge_memory.py -q -o 'addopts='
```
Expected: PASS.

---

### Task 5: Add an MVP demo CLI script and sample generation dry run

**Objective:** Provide a safe demo path that plans/routes/compiles/writes memory without changing default provider.

**Files:**
- Create: `scripts/tts_voice_director_demo.py`
- Test: `tests/scripts/test_tts_voice_director_demo.py` if script testing pattern exists; otherwise cover via module tests.

**Step 1: Implement script**

Script behavior:
```bash
python scripts/tts_voice_director_demo.py "父皇，此案已完成，测试全部通过。" --json
```
Outputs JSON containing:
- plan
- route
- compiled_text or ssml
- memory_event

Optional args:
- `--no-memory-write`
- `--memory-path PATH`
- `--language zh-CN`

It must not call `text_to_speech_tool` by default.

**Step 2: Verify demo**

Run:
```bash
python scripts/tts_voice_director_demo.py "父皇，此案已完成，测试全部通过。" --json --no-memory-write
```
Expected: JSON with provider `edge` for realtime default and confidence > 0.

---

### Task 6: Integration verification and skill documentation sync

**Objective:** Run focused tests and update the TTS skill references.

**Files:**
- Modify: `/Users/alexcai/code/jz-skills/hermes/tts-manager/references/voice-director-architecture.md`
- Modify: `/Users/alexcai/code/jz-skills/hermes/tts-manager/references/changelog.md`
- Sync copy if needed: `/Users/alexcai/.hermes/skills/hermes/tts-manager/...`

**Step 1: Run focused tests**

```bash
cd /Users/alexcai/.hermes/hermes-agent
python -m pytest \
  tests/agent/test_tts_voice_director_schema.py \
  tests/agent/test_tts_voice_director_manifests.py \
  tests/agent/test_tts_voice_director_router.py \
  tests/agent/test_tts_voice_director_edge_memory.py \
  -q -o 'addopts='
```
Expected: PASS.

**Step 2: Run existing TTS smoke tests touched by integration assumptions**

```bash
python -m pytest \
  tests/tools/test_tts_command_providers.py \
  tests/tools/test_tts_plugin_dispatch.py \
  tests/tools/test_tts_max_text_length.py \
  -q -o 'addopts='
```
Expected: PASS or documented pre-existing failure unrelated to this work.

**Step 3: Update skill docs**

Add:
- Voice Director MVP module paths.
- Manifest/adapter contract.
- Memory event JSON shape.
- Edge-first/no-default-change note.

**Step 4: Git hygiene**

There are pre-existing unrelated dirty files in `/Users/alexcai/.hermes/hermes-agent` as of planning:
- `plugins/memory/supermemory/__init__.py`
- `.codegraph/`
- `news-briefing-2026-05-19.md`
- `scripts/render_editorial_pdf.js`

Do not stage or modify them. Stage only Voice Director files and relevant docs if committing.

---

## Final Verification Command Set

```bash
cd /Users/alexcai/.hermes/hermes-agent
python -m pytest tests/agent/test_tts_voice_director_*.py -q -o 'addopts='
python -m pytest tests/tools/test_tts_command_providers.py tests/tools/test_tts_plugin_dispatch.py tests/tools/test_tts_max_text_length.py -q -o 'addopts='
python scripts/tts_voice_director_demo.py "父皇，此案已完成，测试全部通过。" --json --no-memory-write
```

## Reporting

Final report must include:
- changed file list
- test commands and real output summary
- demo JSON path/output summary
- whether default `tts.provider` changed (should remain unchanged)
- documentation paths updated in `tts-manager`
