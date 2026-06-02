from agent.tts_voice_director.planner import plan_text
from agent.tts_voice_director.text_optimizer import optimize_for_tts


def reasons(result):
    return {item["reason"] for item in result.transformations}


def test_markdown_emphasis_stripped_keeps_original_and_reason():
    result = optimize_for_tts("**完成**：测试通过。")
    assert result.original_text == "**完成**：测试通过。"
    assert result.spoken_text == "完成：测试通过。"
    assert "markdown_markup_removed" in reasons(result)


def test_markdown_link_omits_raw_url():
    result = optimize_for_tts("请看[报告](https://example.com/report?id=1)。")
    assert "报告，链接已省略" in result.spoken_text
    assert "https://" not in result.spoken_text
    assert "markdown_link_url_omitted" in reasons(result)


def test_raw_url_omitted():
    result = optimize_for_tts("地址是 https://example.com/a/b 。")
    assert "https://" not in result.spoken_text
    assert "链接已省略" in result.spoken_text


def test_long_path_shortened_to_filename():
    raw = "输出 /Users/alexcai/.hermes/foo/formal_report.ogg 完成。"
    result = optimize_for_tts(raw)
    assert "/Users" not in result.spoken_text
    assert "formal report 点 ogg" in result.spoken_text
    assert "path_shortened_to_filename" in reasons(result)


def test_media_artifact_spoken_as_generated_file():
    result = optimize_for_tts("MEDIA:/Users/alexcai/.hermes/audio/foo.ogg")
    assert result.spoken_text == "已生成媒体文件 foo 点 ogg"
    assert "media_path_spoken_as_file" in reasons(result)


def test_qwen_provider_token_normalized():
    result = optimize_for_tts("provider=qwen3_0_6b_local")
    assert "Qwen 三，零点六 B，本地后备" in result.spoken_text
    assert "qwen3_0_6b_local" not in result.spoken_text


def test_version_token_normalized():
    result = optimize_for_tts("版本 v0.2.1 已发布。")
    assert "版本零点二点一" in result.spoken_text
    assert "version_normalized" in reasons(result)


def test_route_arrow_and_ttsplan_are_speakable():
    result = optimize_for_tts("TTSPlan -> VoiceRoute -> Edge adapter")
    assert result.spoken_text == "T T S 计划 然后 Voice Route 然后 Edge 适配器"
    assert "technical_token_normalized" in reasons(result)
    assert "symbols_normalized" in reasons(result)


def test_commit_hash_spelled():
    result = optimize_for_tts("提交 5bde329 修复。")
    assert "提交五BDE三二九" in result.spoken_text
    assert "5bde329" not in result.spoken_text
    assert "commit_hash_spelled" in reasons(result)


def test_percent_and_rtf_normalized():
    result = optimize_for_tts("成功率 97.5%，RTF 4.7。")
    assert "百分之九七点五" in result.spoken_text
    assert "实时因子四点七" in result.spoken_text


def test_ampersand_and_slash_alternatives_normalized():
    result = optimize_for_tts("A & B，继续/停止。")
    assert "A 和 B" in result.spoken_text
    assert "继续 或 停止" in result.spoken_text


def test_bullets_and_heading_cleanup():
    result = optimize_for_tts("## 结果\n- 完成构建\n- 通过测试")
    assert result.spoken_text == "结果\n完成构建\n通过测试"
    assert "markdown_markup_removed" in reasons(result)


def test_table_summarized():
    raw = "|A|B|\n|-|-|\n|一|二|"
    result = optimize_for_tts(raw)
    assert "这里有一张表格" in result.spoken_text
    assert "markdown_table_summarized" in reasons(result)


def test_long_json_summarized_with_warning():
    raw = '{"items": [{"name": "alpha", "value": 1}, {"name": "beta", "value": 2}], "ok": true, "message": "done"}'
    result = optimize_for_tts(raw)
    assert result.spoken_text == "这里有一段 JSON 结果，已省略朗读。"
    assert "dense_json_summarized" in reasons(result)
    assert "json_summarized_for_tts" in result.warnings


def test_code_fence_summarized():
    raw = "```python\ndef f():\n    return {\"x\": 1}\nprint(f())\n```"
    result = optimize_for_tts(raw)
    assert "下面是一段代码" in result.spoken_text
    assert "已省略逐字朗读" in result.spoken_text
    assert "code_fence_summarized" in reasons(result)


def test_stack_trace_summarized_with_first_error():
    raw = "Traceback (most recent call last):\n  File \"x.py\", line 1\nValueError: boom"
    result = optimize_for_tts(raw)
    assert result.spoken_text.startswith("这里有一段错误日志")
    assert "Traceback" in result.spoken_text
    assert "error_log_summarized" in reasons(result)


def test_long_sentence_shaped():
    raw = "这是一个很长很长的技术说明，它包含很多连续的信息，需要在朗读时自然停顿，否则听起来会非常拥挤而且不容易理解。"
    result = optimize_for_tts(raw)
    assert "， " in result.spoken_text
    assert "long_sentence_shaped" in reasons(result)


def test_plan_text_uses_optimized_segments_and_preserves_raw():
    raw = "**完成**：TTSPlan -> VoiceRoute，输出 /Users/alexcai/.hermes/foo.ogg，版本 v0.2.1。"
    plan = plan_text(raw)
    spoken = " ".join(segment.text for segment in plan.segments)
    assert plan.original_text == raw
    assert "**" not in spoken
    assert "T T S 计划 然后 Voice Route" in spoken
    assert "foo 点 ogg" in spoken
    assert "speakable_text" in plan.metadata
    assert plan.metadata["speakable_text"]["transformations"]


def test_plan_text_optimize_false_preserves_previous_behavior():
    raw = "**完成**：TTSPlan -> VoiceRoute。"
    plan = plan_text(raw, optimize=False)
    assert plan.original_text == raw
    assert plan.segments[0].text == raw
    assert "speakable_text" not in plan.metadata
