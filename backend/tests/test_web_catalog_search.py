# backend/tests/test_web_catalog_search.py
"""search_web: merging, failing sources, licence policy, the NC flag and ranking (no network)."""

import asyncio

import pytest
from web_catalog_helpers import api, net_of, page
from web_helpers import http_answer

from app.assets.web import license as lic
from app.assets.web import search as web_search
from app.assets.web.sources import load_sources


def run(net, query="humerus", **kw):
    return asyncio.run(web_search.search_web(query, net=net, **kw))


def test_sources_json_lists_commons_active_and_keyed_ones_disabled():
    sources = load_sources()
    assert sources["commons"].active() and sources["commons"].needs_key_env is None
    assert not sources["sketchfab"].active() and sources["sketchfab"].needs_key_env == "SKETCHFAB_TOKEN"
    assert all(s.hosts and s.search_url.startswith("https://") for s in sources.values())


def test_hit_fields_and_html_stripped():
    net, _ = net_of(api(page("Human humerus 1.stl", size=5000)))
    hit = run(net).hits[0]
    pub = hit.public()
    assert pub["source"] == "commons" and pub["author"] == "A. Author" and pub["license"] == "CC-BY-4.0"
    assert pub["formats"] == ["stl"] and pub["size_hint"] == 5000 and pub["download"] == pub["handle"] == "commons:File:Human humerus 1.stl"
    assert pub["page_url"].startswith("https://commons.wikimedia.org/wiki/File:") and pub["preview_url"] and pub["license_url"]


def test_failing_source_is_reported_and_does_not_fail_the_search(monkeypatch):
    net, _ = net_of(http_answer(500, "text/plain", b"boom"))
    res = run(net)
    assert res.hits == [] and res.skipped == ["commons"]
    assert web_search.public(res)["skipped_sources"] == ["commons"]


def test_one_failing_adapter_leaves_the_others(monkeypatch):
    class Boom:
        async def search(self, *a):
            raise OSError("down")

    sources = load_sources()
    monkeypatch.setitem(sources, "other", sources["commons"].__class__(**{**sources["commons"].__dict__, "id": "other", "adapter": "boom"}))
    monkeypatch.setitem(web_search.ADAPTERS, "boom", Boom())
    net, _ = net_of(api(page("Left Humerus.stl")))
    res = run(net)
    assert [h.title for h in res.hits] == ["Left Humerus"] and res.skipped == ["other"]


def test_unknown_licence_gpl_and_nd_are_dropped():
    net, _ = net_of(api(page("A humerus.stl", lic="gpl"), page("B humerus.stl", lic="cc-by-nd-4.0"), page("C humerus.stl", lic="")))
    assert run(net).hits == []


def test_nc_licence_excluded_unless_env_flag(monkeypatch):
    pages = api(page("Humerus nc.stl", lic="cc-by-nc-4.0"), page("Humerus ok.stl", lic="cc0"))
    assert [h.license for h in run(net_of(pages)[0]).hits] == ["CC0-1.0"]
    monkeypatch.setenv("FRIDAY_ALLOW_NC_MODELS", "1")
    hits = run(net_of(pages)[0]).hits
    assert sorted(h.license for h in hits) == ["CC-BY-NC-4.0", "CC0-1.0"] and any(h.nc for h in hits)


def test_ranking_prefers_title_match_then_glb_over_stl():
    net, _ = net_of(api(page("Humerus.stl"), page("Skull.glb"), page("Humerus.glb")))
    assert [h.id for h in run(net).hits] == ["File:Humerus.glb", "File:Humerus.stl", "File:Skull.glb"]


def test_non_3d_files_oversize_and_limit(monkeypatch):
    monkeypatch.setenv("FRIDAY_MODEL_MAX_MB", "1")
    net, _ = net_of(api(page("Photo.jpg"), page("Big humerus.stl", size=5 * 1024 * 1024), *[page(f"Humerus {i}.stl") for i in range(5)]))
    hits = run(net, limit=3).hits
    assert len(hits) == 3 and all(h.formats == ["stl"] and (h.size_hint or 0) <= 1024 * 1024 for h in hits)


def test_disabled_or_unknown_source_filter_returns_nothing():
    net, fake = net_of(api(page("Humerus.stl")))
    assert run(net, sources=["sketchfab"]).hits == [] and fake.connects == []


@pytest.mark.parametrize("raw,expected", [
    ("CC BY-SA 2.1 jp", ("CC-BY-SA-2.1-JP", False)), ("cc-by-4.0", ("CC-BY-4.0", False)), ("CC0", ("CC0-1.0", False)),
    ("cc-by-nc-sa-3.0", ("CC-BY-NC-SA-3.0", True)), ("PD", ("PDM-1.0", False)), ("GPLv3", (None, False)),
    ("CC BY-ND 4.0", (None, False)), (None, (None, False)),
])
def test_licence_normalisation(raw, expected):
    assert lic.normalize(raw) == expected
