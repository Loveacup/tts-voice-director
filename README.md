# TTS Voice Director

Content-aware tone planning, voice/provider routing for Hermes TTS, with an Edge SSML adapter.

## Architecture

```
User Text → Planner (tone/emotion analysis) → Router (provider/voice selection)
                                                    ↓
                                              Edge Adapter (SSML)
                                                    ↓
                                              TTS Engine
```

## Structure

```
tts_voice_director/
├── schema.py           # Core dataclasses: TTSPlan, VoiceRoute, ProviderManifest
├── router.py           # Manifest-driven voice routing with memory adjustment
├── planner.py          # Content-aware tone/emotion planning
├── text_optimizer.py   # Preprocess text for speakability
├── memory.py           # Routing memory events (JSONL + Supermemory write-back)
├── manifest_loader.py  # YAML manifest loading
├── manifests/
│   ├── edge.yaml       # Microsoft Edge TTS manifest
│   └── qwen3_0_6b_local.yaml  # Qwen local TTS manifest
└── adapters/
    └── edge.py         # Edge SSML adapter (pauses, rate, pitch, emphasis)
```

## Usage

```python
from tts_voice_director.schema import TTSPlan, TTSScenario, Tone
from tts_voice_director.planner import plan_tones
from tts_voice_director.router import route_voice
from tts_voice_director.adapters.edge import edge_adapter

# Plan tones for content
plan = plan_tones("今天是个好日子，我们发布了重要更新。")

# Route to best voice
route = route_voice(plan, manifests)

# Generate SSML for Edge TTS
ssml = edge_adapter(plan, route)

# Send to TTS engine...
```

## Demo

```bash
python scripts/demo.py
```

## License

MIT
