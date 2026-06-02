import json

from agent.tts_voice_director.adapters.edge import compile_edge_ssml
from agent.tts_voice_director.memory import append_routing_event, build_routing_memory_event, supermemory_payload
from agent.tts_voice_director.schema import TTSPlan, TTSSegment, VoiceRoute


def _plan():
    return TTSPlan(
        original_text="A & B 完成。",
        language="zh-CN",
        scenario="good_news",
        tone="warm",
        segments=[
            TTSSegment(text="A & B 完成。", emotion="warm", speed=1.08, pitch=2, pause_after_ms=450, emphasis=["完成"])
        ],
    )


def _route():
    return VoiceRoute(provider="edge", voice="zh-CN-XiaoyiNeural", adapter="edge_ssml", confidence=0.77)


def test_edge_adapter_break_prosody_emphasis_and_xml_escape():
    ssml = compile_edge_ssml(_plan(), _route())
    assert '<break time="450ms"/>' in ssml
    assert '<prosody rate="+8%" pitch="+2Hz">' in ssml
    assert "A &amp; B" in ssml
    assert '<emphasis level="moderate">完成</emphasis>' in ssml


def test_memory_writer_jsonl_and_payload(tmp_path):
    event = build_routing_memory_event(_plan(), _route(), artifact="none", user_feedback="approved")
    path = append_routing_event(event, tmp_path / "events.jsonl")
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    data = json.loads(lines[0])
    assert data["route"]["provider"] == "edge"

    payload = supermemory_payload(event)
    assert payload["scenario"] == "good_news"
    assert payload["tone"] == "warm"
    assert payload["provider"] == "edge"
    assert payload["voice"] == "zh-CN-XiaoyiNeural"
    assert payload["confidence"] == 0.77
    assert payload["artifact"] is None
    assert payload["feedback"] == "approved"
