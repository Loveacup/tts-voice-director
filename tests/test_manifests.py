import pytest

from agent.tts_voice_director.manifest_loader import load_builtin_manifests, load_manifest
from agent.tts_voice_director.schema import ProviderManifest


def test_load_builtin_manifests_edge_and_qwen():
    manifests = {m.provider: m for m in load_builtin_manifests()}
    edge = manifests["edge"]
    assert edge.adapter == "edge_ssml"
    assert edge.capabilities["ssml"] is True
    assert edge.capabilities["streaming"] is False
    assert "zh-CN" in edge.languages
    assert edge.constraints["artifact_risk"] == "low"

    qwen = manifests["qwen3_0_6b_local"]
    assert qwen.adapter == "plain_text_command"
    assert qwen.capabilities["instruction_control"] is False
    assert "start_noise" in qwen.constraints["artifact_risk"]
    assert qwen.routing["priority"] < edge.routing["priority"]
    assert {v.id for v in qwen.voices} >= {"Serena", "Sofia", "Vivian", "Mia", "Azia"}


def test_load_manifest_rejects_missing_provider(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text("adapter: edge_ssml\nvoices: []\n", encoding="utf-8")
    with pytest.raises(ValueError, match="provider"):
        load_manifest(path)


def test_manifest_rejects_invalid_yaml_shape():
    with pytest.raises(ValueError, match="mapping"):
        ProviderManifest.from_dict(["not", "a", "mapping"])  # type: ignore[arg-type]
