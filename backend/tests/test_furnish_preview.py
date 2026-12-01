# backend/tests/test_furnish_preview.py
from app.model3d.packs.building.furnish import furnish_spec
from app.model3d.packs.building.furnish_preview import render_spec


def test_preview_draws_a_furnished_room_with_its_size_and_some_non_white_pixels():
    spec = {"storeys": [{"name": "G", "rooms": [{"id": "r", "name": "Bedroom", "rect": [0, 0, 3, 4]}],
                         "openings": [{"room": "r", "side": "s", "kind": "door", "offset": 1}]}]}
    furnished, _ = furnish_spec(spec)
    img = render_spec(furnished, px_per_m=50)
    assert img.size == (3 * 50 + 60, 4 * 50 + 60)
    bare = render_spec(spec, px_per_m=50)
    assert img.tobytes() != bare.tobytes()


def test_preview_accepts_an_item_without_position_or_size():
    spec = {"storeys": [{"name": "G", "rooms": [{"id": "r", "name": "Room", "rect": [0, 0, 3, 4]}],
                         "furniture": [{"kind": "bed", "room": "r"}]}]}
    bare = render_spec({"storeys": [{"name": "G", "rooms": [{"id": "r", "name": "Room", "rect": [0, 0, 3, 4]}]}]})
    assert render_spec(spec).tobytes() != bare.tobytes()
