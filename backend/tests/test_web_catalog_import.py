# backend/tests/test_web_catalog_import.py
"""import_model and the model route: formats, zips, hostile redirects, size caps, idempotence, sidecar (no network)."""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from web_catalog_helpers import BIN, COMMONS, GLB, STL, UPLOAD, api, net_of, page, zip_of
from web_helpers import http_answer, redirect

from app import main
from app.assets.web import store
from app.assets.web.import_ import import_model
from app.webpages.urlguard import UrlRefused

HANDLE_STL = "commons:File:Left Humerus.stl"
HANDLE_GLB = "commons:File:Cube.glb"


def run(handle, *answers):
    net, fake = net_of(*answers)
    return asyncio.run(import_model(handle, net=net)), fake


def refused(handle, *answers, match=""):
    net, fake = net_of(*answers)
    with pytest.raises(UrlRefused, match=match):
        asyncio.run(import_model(handle, net=net))
    assert not list(store.web_dir().glob("*.*")) if store.web_dir().exists() else True
    return fake


def test_glb_import_writes_model_and_sidecar():
    done, _ = run(HANDLE_GLB, api(page("Cube.glb", lic="cc0")), http_answer(200, BIN, GLB))
    assert done.downloaded and done.ext == "glb" and store.WEB_ID_RE.fullmatch(done.asset_id)
    assert store.model_path(done.asset_id, "glb").read_bytes() == GLB
    side = json.loads((store.web_dir() / f"{done.asset_id}.json").read_text())
    assert {"title", "author", "license", "license_url", "source", "page_url", "imported_at", "bytes"} <= side.keys()
    assert side["license"] == "CC0-1.0" and side["bytes"] == len(GLB) and side["source"] == "commons" and side["author"] == "A. Author"
    assert not list(store.web_dir().glob(".*.part"))


def test_binary_stl_inside_a_zip_with_one_model():
    zipped = zip_of({"readme.txt": b"hi", "bone.stl": STL})
    done, _ = run(HANDLE_STL, api(page("Left Humerus.stl")), http_answer(200, "application/zip", zipped))
    assert done.ext == "stl" and store.model_path(done.asset_id, "stl").read_bytes() == STL


def test_ascii_stl_obj_and_ply_pass_their_magic():
    ascii_stl = b"solid x\n facet normal 0 0 1\n endfacet\nendsolid x\n"
    for name, data in (("A.stl", ascii_stl), ("B.obj", b"# c\nv 0 0 0\nv 1 0 0\nf 1 2 2\n"), ("C.ply", b"ply\nformat ascii 1.0\nend_header\n")):
        done, _ = run(f"commons:File:{name}", api(page(name)), http_answer(200, BIN, data))
        assert store.model_path(done.asset_id, name[-3:]).read_bytes() == data


def test_import_is_idempotent_and_reuses_the_stored_file():
    first, _ = run(HANDLE_STL, api(page("Left Humerus.stl")), http_answer(200, BIN, STL))
    second, fake = run(HANDLE_STL)
    assert second.asset_id == first.asset_id and not second.downloaded and fake.connects == []


def test_zip_with_two_models_is_refused():
    zipped = zip_of({"a.stl": STL, "b.stl": STL})
    refused(HANDLE_STL, api(page("Left Humerus.stl")), http_answer(200, "application/zip", zipped), match="exactly one")


def test_zip_with_no_model_and_encrypted_or_broken_zip_are_refused():
    refused(HANDLE_STL, api(page("Left Humerus.stl")), http_answer(200, "application/zip", zip_of({"a.txt": b"x"})), match="exactly one")
    refused(HANDLE_STL, api(page("Left Humerus.stl")), http_answer(200, "application/zip", b"PK\x03\x04garbage"), match="damaged|read")


def test_zip_bomb_is_refused():
    bomb = zip_of({"bomb.stl": b"\x00" * (40 * 1024 * 1024)})
    assert len(bomb) < 1024 * 1024
    refused(HANDLE_STL, api(page("Left Humerus.stl")), http_answer(200, "application/zip", bomb), match="too large|suspicious")


def test_zip_entry_larger_than_cap_is_refused(monkeypatch):
    monkeypatch.setenv("FRIDAY_MODEL_MAX_MB", "1")
    data = zip_of({"m.stl": bytes(range(256)) * 8000})  # 2 MB of low-ratio data
    refused(HANDLE_STL, api(page("Left Humerus.stl")), http_answer(200, "application/zip", data), match="large|MB")


@pytest.mark.parametrize("target", [
    "https://evil.example/m.stl", "https://127.0.0.1/m.stl", "https://169.254.169.254/x", "http://upload.wikimedia.org/m.stl",
    "https://[::1]/m.stl",
])
def test_redirect_to_foreign_or_private_host_is_refused(target):
    fake = refused(HANDLE_STL, api(page("Left Humerus.stl")), redirect(target), http_answer(200, BIN, STL), match="host|forbidden|port|http")
    assert len(fake.connects) == 2  # lookup + the first download hop only


def test_redirect_inside_the_catalog_hosts_is_followed():
    done, _ = run(HANDLE_STL, api(page("Left Humerus.stl")), redirect(f"https://{UPLOAD}/other.stl"), http_answer(200, BIN, STL))
    assert done.downloaded


def test_download_url_pointing_to_a_private_name_is_refused():
    fake = refused(HANDLE_STL, api(page("Left Humerus.stl", url="https://127.0.0.1/m.stl")), match="not a host")
    assert len(fake.connects) == 1


def test_host_resolving_to_a_private_ip_is_refused():
    from web_helpers import FakeNet, resolver

    from app.assets.web.http import Net
    fake = FakeNet([api(page("Left Humerus.stl"))])
    net = Net(resolver({COMMONS: ["10.0.0.5"]}), fake.factory)
    with pytest.raises(UrlRefused, match="forbidden"):
        asyncio.run(import_model(HANDLE_STL, net=net))
    assert fake.connects == []


def test_oversize_declared_and_streamed_are_refused(monkeypatch):
    monkeypatch.setenv("FRIDAY_MODEL_MAX_MB", "1")
    big = b"\x00" * (2 * 1024 * 1024)
    refused(HANDLE_STL, api(page("Left Humerus.stl", size=2 * 1024 * 1024)), match="larger")
    refused(HANDLE_STL, api(page("Left Humerus.stl", size=10)), http_answer(200, BIN, big), match="larger")
    refused(HANDLE_STL, api(page("Left Humerus.stl", size=10)), http_answer(200, BIN, big, length=False), match="larger")


def test_wrong_magic_is_refused_and_nothing_is_written():
    refused(HANDLE_STL, api(page("Left Humerus.stl")), http_answer(200, BIN, b"<html>login</html>"), match="not a valid stl")
    refused(HANDLE_GLB, api(page("Cube.glb")), http_answer(200, BIN, b"glTF"), match="not a valid glb")


def test_forbidden_licence_is_refused_even_with_a_stale_handle():
    refused(HANDLE_STL, api(page("Left Humerus.stl", lic="cc-by-nc-4.0")), match="not allowed")


def test_unknown_source_or_garbage_handle_is_refused_without_network():
    for bad in ("sketchfab:abc", "nope:File:x.stl", "commons:", "no-colon", "commons:Not a file.stl"):
        fake = refused(bad, match="unknown or disabled|not a Wikimedia")
        assert fake.connects == []


def test_route_serves_with_media_type_and_nosniff():
    done, _ = run(HANDLE_STL, api(page("Left Humerus.stl")), http_answer(200, BIN, STL))
    client = TestClient(main.app)
    r = client.get(f"/asset-models/{done.asset_id}.stl")
    assert r.status_code == 200 and r.content == STL and r.headers["content-type"] == "model/stl"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert client.get(f"/asset-models/{done.asset_id}.glb").status_code == 404  # extension must be the stored format
    assert client.get(f"/asset-models/{done.asset_id}.json").status_code == 404


def test_route_media_types_for_obj_and_ply():
    obj, _ = run("commons:File:B.obj", api(page("B.obj")), http_answer(200, BIN, b"v 0 0 0\n"))
    assert TestClient(main.app).get(f"/asset-models/{obj.asset_id}.obj").headers["content-type"].startswith("text/plain")


@pytest.mark.parametrize("name", [
    "../secrets.glb", "..%2f..%2fetc%2fpasswd", "w" + "0" * 20 + ".stl", "w" + "0" * 19 + ".stl", "W" + "0" * 20 + ".stl", ".stl",
    "w" + "0" * 20, "w" + "0" * 20 + ".exe", "w" + "0" * 20 + ".stl.stl", "wxyz" + "0" * 17 + ".stl", "%2e%2e%2fw" + "0" * 20 + ".stl",
])
def test_route_traversal_and_bad_names_are_404(name):
    assert TestClient(main.app).get(f"/asset-models/{name}").status_code == 404


def test_route_sidecar_without_model_file_is_404():
    store.web_dir().mkdir(parents=True)
    aid = "w" + "a" * 20
    (store.web_dir() / f"{aid}.json").write_text(json.dumps({"format": "stl", "title": "t"}))
    assert TestClient(main.app).get(f"/asset-models/{aid}.stl").status_code == 404
