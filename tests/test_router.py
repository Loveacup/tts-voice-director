from agent.tts_voice_director.manifest_loader import load_builtin_manifests
from agent.tts_voice_director.planner import plan_text
from agent.tts_voice_director.router import route_voice
from agent.tts_voice_director.schema import ProviderManifest, TTSPlan, TTSSegment, VoiceCandidate


def test_warning_text_plans_serious_concerned():
    plan = plan_text("警告：任务失败，请检查日志。")
    assert plan.scenario == "warning"
    assert plan.tone == "concerned"


def test_good_news_text_plans_warm():
    plan = plan_text("父皇，此案已完成，测试全部通过。")
    assert plan.scenario == "good_news"
    assert plan.tone == "warm"


def test_long_text_prefers_low_latency_stable_provider_over_qwen_fallback():
    plan = plan_text("配置说明。" * 130)
    route = route_voice(plan, load_builtin_manifests(), require_realtime=True)
    assert route.provider == "edge"
    assert route.confidence > 0
    assert route.fallback_chain[0]["provider"] == route.provider


def test_instruction_control_penalty_is_manifest_driven_not_provider_branch():
    plan = TTSPlan(
        original_text="需要情绪指令。",
        language="zh-CN",
        scenario="generic",
        tone="neutral",
        segments=[TTSSegment(text="需要情绪指令。")],
        metadata={"requires_instruction_control": True},
    )
    no_instruction = ProviderManifest(
        provider="no_instruction",
        adapter="plain",
        languages=["zh-CN"],
        voices=[VoiceCandidate(id="plain", language="zh-CN", tone_fit=["neutral"])],
        capabilities={"instruction_control": False, "low_latency": True},
        routing={"priority": 100, "realtime_fit": "high"},
    )
    instruction = ProviderManifest(
        provider="instructional",
        adapter="instruction",
        languages=["zh-CN"],
        voices=[VoiceCandidate(id="rich", language="zh-CN", tone_fit=["neutral"])],
        capabilities={"instruction_control": True, "low_latency": True},
        routing={"priority": 100, "realtime_fit": "high"},
    )
    route = route_voice(plan, [no_instruction, instruction])
    assert route.provider == "instructional"
    assert "instruction_control_fit" in route.reason_codes


def test_memory_hints_penalize_artifact_and_boost_approved_voice():
    manifests = load_builtin_manifests()
    plan = plan_text("父皇，此案已完成，测试全部通过。")
    route = route_voice(
        plan,
        manifests,
        memory_hints=[
            {"provider": "edge", "voice": "zh-CN-XiaoyiNeural", "artifact": "clipped", "penalty": 100},
            {"provider": "edge", "voice": "zh-CN-XiaoxiaoNeural", "approved": True, "boost": 30},
        ],
    )
    assert route.voice == "zh-CN-XiaoxiaoNeural"
    assert any(code.startswith("memory_boost") for code in route.reason_codes)
