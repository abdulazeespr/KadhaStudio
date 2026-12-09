"""The FakeLlm fixtures obey the PRD rules, so week 2+ pipelines can run on them unchanged."""

from kadha_studio.adapters.fakes import FakeLlm
from kadha_studio.adapters.fakes.search import FAKE_RESULTS
from kadha_studio.prompts.schemas import HookSet, ResearchOutput, ScriptOutput


async def test_research_fixture_obeys_res_2() -> None:
    output = await FakeLlm().generate(system="", user="", schema=ResearchOutput)
    assert 5 <= len(output.topics) <= 8
    retrieved = {r.url for r in FAKE_RESULTS}
    for topic in output.topics:
        assert topic.source_urls
        assert set(topic.source_urls) <= retrieved


async def test_hook_fixture_obeys_scr_1() -> None:
    output = await FakeLlm().generate(system="", user="", schema=HookSet)
    assert 5 <= len(output.hooks) <= 10
    assert all(len(h.text.split()) <= 20 for h in output.hooks)


async def test_script_fixture_obeys_scr_3_and_scr_4() -> None:
    output = await FakeLlm().generate(system="", user="", schema=ScriptOutput)
    assert 5 <= len(output.scenes) <= 10
    total = sum(s.est_duration_s for s in output.scenes)
    assert abs(total - 60) <= 60 * 0.15
    for scene in output.scenes:
        assert 3 <= scene.est_duration_s <= 15
        assert 2 <= len(scene.search_keywords) <= 4
        assert all(k.isascii() for k in scene.search_keywords)
