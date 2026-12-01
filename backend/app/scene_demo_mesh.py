# backend/app/scene_demo_mesh.py
"""A tiny Z-up ASCII STL (tetrahedron) as a data URI for the `mesh` demo object."""

import base64

_FACES = [((1, 1, 1), (-1, -1, 1), (-1, 1, -1)), ((1, 1, 1), (1, -1, -1), (-1, -1, 1)),
          ((1, 1, 1), (-1, 1, -1), (1, -1, -1)), ((-1, -1, 1), (1, -1, -1), (-1, 1, -1))]


def tetrahedron_stl_uri() -> str:
    lines = ["solid tetra"]
    for face in _FACES:
        lines.append("facet normal 0 0 0\n outer loop")
        lines += [f"  vertex {x} {y} {z}" for x, y, z in face]
        lines.append(" endloop\nendfacet")
    lines.append("endsolid tetra\n")
    return "data:model/stl;base64," + base64.b64encode("\n".join(lines).encode()).decode()
