import json

from agent.tts_voice_director.schema import (
    ProviderManifest,
    RoutingMemoryEvent,
    TTSPlan,
    TTSSegment,
    VoiceRoute,
)


def test_tts_plan_to_dict_contains_core_fields():
    plan = TTSPlan(
        original_text="测试完成。",
        language="zh-CN",
        scenario="good_news",
        tone="warm",
        segments=[TTSSegment(text="测试完成。", emotion="warm")],
    )
    data = plan.to_dict()
    assert data["version"]
    assert data["language"] == "zh-CN"
    assert data["scenario"] == "good_news"
    assert data["segments"][0]["text"] == "测试完成。"


def test_provider_manifest_from_dict_normalizes_capabilities_and_voices():
    manifest = ProviderManifest.from_dict(
        {
            "provider": "edge",
            "adapter": "edge_ssml",
            "languages": ["zh-CN"],
            "capabilities": {"ssml": "true", "instruction_control": "false"},
            "voices": [{"id": "zh-CN-XiaoxiaoNeural", "tone_fit": ["warm"]}],
        }
    )
    assert manifest.capabilities["ssml"] is True
    assert manifest.capabilities["instruction_control"] is False
    assert manifest.voices[0].id == "zh-CN-XiaoxiaoNeural"


def test_voice_route_to_dict_includes_fallback_and_reasons():
    route = VoiceRoute(
        provider="edge",
        voice="zh-CN-XiaoxiaoNeural",
        adapter="edge_ssml",
        confidence=0.8,
        fallback_chain=[{"provider": "qwen3_0_6b_local", "voice": "Serena"}],
        reason_codes=["language_match"],
    )
    data = route.to_dict()
    assert data["fallback_chain"]
    assert data["reason_codes"] == ["language_match"]


def test_routing_memory_event_to_dict_is_json_serializable():
    plan = TTSPlan(original_text="ok", segments=[TTSSegment(text="ok")])
    route = VoiceRoute(provider="edge", voice="v", adapter="edge_ssml", confidence=0.5)
    event = RoutingMemoryEvent.now(plan=plan, route=route, artifact=None)
    encoded = json.dumps(event.to_dict(), ensure_ascii=False)
    assert "tts_routing_outcome" in encoded
