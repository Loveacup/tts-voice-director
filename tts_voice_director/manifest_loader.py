"""Manifest loading for TTS Voice Director provider capabilities."""

from __future__ import annotations

from pathlib import Path

import yaml

from .schema import ProviderManifest

_BUILTIN_DIR = Path(__file__).with_name("manifests")


def load_manifest(path: str | Path) -> ProviderManifest:
    manifest_path = Path(path)
    with manifest_path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return ProviderManifest.from_dict(data)


def load_builtin_manifests() -> list[ProviderManifest]:
    manifests: list[ProviderManifest] = []
    for path in sorted(_BUILTIN_DIR.glob("*.yaml")):
        manifests.append(load_manifest(path))
    return manifests
