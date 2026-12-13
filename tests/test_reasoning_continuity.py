"""Tests for SRT1 Thought-Process Continuity (REASONING traces)."""
from __future__ import annotations

import json

from srt1 import SRT1, SourceEvent
from srt1.llm_proposer import LLMProposer, SYSTEM_PROMPT, SYSTEM_PROMPT_WITH_REASONING
from srt1.retrieval import render


def test_reasoning_trace_from_assistant_output_is_provisional_and_rendered():
    s = SRT1()
    sid = s.create_stream("bionetiks")
    r0 = s.observe(SourceEvent("INTENT: Build 36 Bionetiks biological agents", source_type="USER_INPUT"), sid)
    assert r0.status == "COMMITTED"

    r1 = s.observe(
        SourceEvent(
            "REASONING: Author MI and MKH separately then mount compiled MIKH "
            "| Monolithic single-file MIKH; Raw unintegrated MI+MKH "
            "| Each organ needs independent methodology upgrades "
            "| Reconcile remaining 13 biological agents next",
            source_type="ASSISTANT_OUTPUT",
        ),
        sid,
    )
    assert r1.status == "COMMITTED"

    st = s.get_state(sid)
    assert len(st["reasoning_traces"]) == 1
    assert st["provisional_items"] == []  # kept in dedicated reasoning_traces, not provisional clutter
    rt = st["reasoning_traces"][0]
    assert rt["item_type"] == "REASONING"
    assert rt["authority_status"] == "PROVISIONAL"  # AI thought process never poses as user CURRENT authority
    assert rt["text"] == "Author MI and MKH separately then mount compiled MIKH"
    assert rt["detail"]["alternatives_rejected"] == ["Monolithic single-file MIKH", "Raw unintegrated MI+MKH"]
    assert rt["detail"]["assumptions"] == ["Each organ needs independent methodology upgrades"]
    assert rt["detail"]["next_line_of_thought"] == "Reconcile remaining 13 biological agents next"
    assert st["active_intent"]["text"] == "Build 36 Bionetiks biological agents"

    pkg = s.get_context(sid, "How should we supply MI and MKH to each agent?")
    assert len(pkg["reasoning_traces"]) == 1
    rendered = render(pkg)
    assert "PRIOR REASONING:" in rendered
    assert "ruled out: Monolithic single-file MIKH; Raw unintegrated MI+MKH" in rendered
    assert "assumed: Each organ needs independent methodology upgrades" in rendered
    assert "next thought: Reconcile remaining 13 biological agents next" in rendered

    v = s.verify(sid)
    assert v["ok"], v["problems"]


def test_llm_proposer_capture_reasoning_flag_preserves_default_prompt_and_compiles_reasoning():
    seen_systems = []

    def fake_complete(system: str, user: str) -> str:
        seen_systems.append(system)
        return json.dumps({
            "classification": "CONTINUATION",
            "confidence": "SUPPORTED",
            "rationale": "Captured architectural reasoning trace.",
            "operations": [
                {
                    "op": "reasoning",
                    "rationale": "Use compact 4-field ReasoningTrace instead of raw hidden chain-of-thought",
                    "alternatives_rejected": ["Store raw 10k CoT tokens"],
                    "assumptions": ["Providers may redact raw thinking tokens"],
                    "next_line_of_thought": "Wire ReasoningTrace into SeedReflections SRT1 bridge and UI",
                }
            ],
        })

    # Default LLMProposer keeps original SYSTEM_PROMPT intact for ReplayCompleter fixtures
    p_default = LLMProposer(fake_complete)
    assert p_default.capture_reasoning is False

    # Opt-in capture_reasoning=True uses SYSTEM_PROMPT_WITH_REASONING and commits cleanly
    p_reason = LLMProposer(fake_complete, capture_reasoning=True)
    s = SRT1(proposer=p_reason)
    sid = s.create_stream("srt1-upgrade")
    # Seed intent with RuleProposer-compatible user input via direct mock override or standard flow
    res = s.observe(
        SourceEvent(
            "We chose a compact 4-field reasoning trace instead of storing raw thinking tokens.",
            source_type="ASSISTANT_OUTPUT",
        ),
        sid,
    )
    assert res.status == "COMMITTED"
    assert seen_systems[0] == SYSTEM_PROMPT_WITH_REASONING
    assert SYSTEM_PROMPT_WITH_REASONING != SYSTEM_PROMPT

    st = s.get_state(sid)
    assert len(st["reasoning_traces"]) == 1
    rt = st["reasoning_traces"][0]
    assert "compact 4-field ReasoningTrace" in rt["text"]
    assert rt["detail"]["alternatives_rejected"] == ["Store raw 10k CoT tokens"]
    assert rt["detail"]["assumptions"] == ["Providers may redact raw thinking tokens"]
    assert rt["detail"]["next_line_of_thought"] == "Wire ReasoningTrace into SeedReflections SRT1 bridge and UI"
    assert s.verify(sid)["ok"]


def test_reasoning_traces_trim_before_governing_corrections_under_tight_budget():
    s = SRT1()
    sid = s.create_stream("budget-test")
    s.observe("INTENT: Ship Bionetiks safely", sid)
    s.observe("CONSTRAINT: Never delete production user data without approval", sid)
    for i in range(6):
        s.observe(
            SourceEvent(
                f"REASONING: Analysis step {i} weighing architecture tradeoff {i} "
                f"| Rejected shortcut {i} | Assumed bounded latency {i} | Next check step {i + 1}",
                source_type="ASSISTANT_OUTPUT",
            ),
            sid,
        )
    pkg = s.get_context(sid, "Ship Bionetiks", budget=180)
    # Governing constraint must survive tight budget trimming
    assert any("Never delete production user data" in c["text"] for c in pkg["active_constraints"])
