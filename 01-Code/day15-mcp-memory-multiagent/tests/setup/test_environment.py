"""Setup checks: copied Day 12-14 code is byte-identical, the environment matches the lock, and no secret is tracked.

Deterministic and offline (no API calls).
"""

from __future__ import annotations

import hashlib
import importlib.metadata as md
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VENDOR = ROOT / "vendor"
MANIFESTS = {  # manifest -> folder its paths are relative to
    "day12-b366fc8.sha256": VENDOR / "rag",
    "day13-7862f39.sha256": VENDOR / "rag",
    "day14-ef4f1fa.sha256": VENDOR / "helpdesk",
}
EXPECTED_COUNTS = {"day12-b366fc8.sha256": 25, "day13-7862f39.sha256": 20, "day14-ef4f1fa.sha256": 26}


def _entries(manifest: str) -> list[tuple[str, str]]:
    lines = (VENDOR / manifest).read_text().splitlines()
    return [tuple(line.split("  ", 1)) for line in lines if line.strip()]  # type: ignore[misc]


@pytest.mark.parametrize("manifest", sorted(MANIFESTS))
def test_vendor_copies_match_manifest(manifest):
    entries = _entries(manifest)
    assert len(entries) == EXPECTED_COUNTS[manifest]
    base = MANIFESTS[manifest]
    mismatched = [p for h, p in entries if hashlib.sha256((base / p).read_bytes()).hexdigest() != h]
    assert mismatched == []


def test_vendor_has_no_unlisted_files():
    listed = {str(MANIFESTS[m].relative_to(VENDOR) / p) for m in MANIFESTS for _, p in _entries(m)}
    actual = {
        str(f.relative_to(VENDOR))
        for f in VENDOR.rglob("*")
        if f.is_file()
        and f.parent != VENDOR
        and "__pycache__" not in f.parts
        and not any(part.startswith(".chroma") for part in f.parts)
        and f.name != ".DS_Store"
    }
    assert actual == listed


def test_copied_packages_import_unchanged():
    import lab_it_helpdesk.executor  # Day 14
    import rag_v2.pipeline_v2  # Day 13
    import src.retrieval  # Day 12

    for mod in (src.retrieval, rag_v2.pipeline_v2, lab_it_helpdesk.executor):
        assert str(VENDOR) in mod.__file__


def test_mcp_sdk_is_1x_with_fastmcp_auth_and_elicitation():
    assert md.version("mcp").startswith("1.")
    from mcp.server.auth.provider import TokenVerifier
    from mcp.server.fastmcp import Context, FastMCP

    assert callable(FastMCP) and hasattr(Context, "elicit") and TokenVerifier is not None


def test_tiktoken_has_gpt_oss_encoding():
    import tiktoken

    assert len(tiktoken.get_encoding("o200k_harmony").encode("hello world")) == 2


def _locked() -> dict[str, str]:
    pins = re.findall(r"^([A-Za-z0-9_.-]+)==(\S+)", (ROOT / "requirements.txt").read_text(), re.M)
    return {n.lower().replace("_", "-"): v for n, v in pins}


@pytest.mark.parametrize(
    "package", ["mcp", "chromadb", "groq", "langgraph", "langchain-core", "langchain-groq", "pydantic", "rank-bm25", "tiktoken"]
)
def test_installed_version_matches_lock(package):
    assert md.version(package) == _locked()[package]


@pytest.mark.parametrize(
    "package,version", [("chromadb", "1.5.9"), ("groq", "1.7.0"), ("langgraph", "1.2.24"), ("pydantic", "2.14.4")]
)
def test_shared_packages_keep_day12_to_14_versions(package, version):
    assert md.version(package) == version


def test_no_reranker_dependencies_installed():
    assert importlib.util.find_spec("torch") is None
    assert importlib.util.find_spec("sentence_transformers") is None


KEY_LIKE = re.compile(r"(gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,})")


def test_env_example_has_placeholders_only():
    text = (ROOT / ".env.example").read_text()
    assert not KEY_LIKE.search(text)
    values = re.findall(r"^[A-Z_]+=(.*)$", text, re.M)
    assert values and all(v.startswith(("your-", "replace-with-")) for v in values)
