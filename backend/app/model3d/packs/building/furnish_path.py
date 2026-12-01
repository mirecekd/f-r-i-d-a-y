# backend/app/model3d/packs/building/furnish_path.py
"""Walking-path check: a 0.1 m grid over the room, items and walls eroded by about half the path width, breadth-first search."""

import math
from collections import deque

from app.model3d.packs.building.furnish_geom import Point, RoomCtx, in_room, inside

CELL = 0.1
RADIUS2 = 12  # squared erosion radius in cells (about 0.35 m: half of the 0.8 m path, minus the cell size)
DISK = [(i, j) for i in range(-4, 5) for j in range(-4, 5) if i * i + j * j <= RADIUS2]
Cell = tuple[int, int]


class PathCheck:
    """Every door of the room that can reach the room centre without items must still reach it with them."""

    def __init__(self, room: RoomCtx) -> None:
        xs, ys = [p[0] for p in room.poly], [p[1] for p in room.poly]
        self.x0, self.y0 = min(xs), min(ys)
        self.nx, self.ny = int((max(xs) - self.x0) / CELL) + 1, int((max(ys) - self.y0) / CELL) + 1
        self.room, self.memo = room, {}
        out = {(i, j) for i in range(self.nx) for j in range(self.ny) if not in_room(self.point((i, j)), room)}
        self.base = self._dilate(out)
        found = [self._near(self.base, [o.centre[0] + o.n[0] * 0.45, o.centre[1] + o.n[1] * 0.45]) for o in room.doors()]
        goal = self._near(self.base, room.centroid, 3.0)
        self.starts: list[Cell] = [s for s in found if s is not None and goal is not None and self._reach(self.base, s, goal)]
        self.enabled = goal is not None and bool(self.starts)

    def point(self, c: Cell) -> Point:
        return [self.x0 + (c[0] + 0.5) * CELL, self.y0 + (c[1] + 0.5) * CELL]

    def _dilate(self, cells: set[Cell]) -> set[Cell]:
        return {(i + a, j + b) for i, j in cells for a, b in DISK}

    def _near(self, blocked: set[Cell], pt: Point, reach: float = 0.5) -> Cell | None:
        """The passable cell closest to `pt` within `reach` metres."""
        k = int(reach / CELL)
        ci, cj = int((pt[0] - self.x0) / CELL), int((pt[1] - self.y0) / CELL)
        best: tuple[float, Cell] | None = None
        for i in range(ci - k, ci + k + 1):
            for j in range(cj - k, cj + k + 1):
                if 0 <= i < self.nx and 0 <= j < self.ny and (i, j) not in blocked:
                    d = math.dist(self.point((i, j)), pt)
                    if d <= reach and (best is None or d < best[0]):
                        best = (d, (i, j))
        return best[1] if best else None

    def _reach(self, blocked: set[Cell], start: Cell, goal: Cell) -> bool:
        seen, queue = {start}, deque([start])
        while queue:
            i, j = queue.popleft()
            if (i, j) == goal:
                return True
            for n in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if 0 <= n[0] < self.nx and 0 <= n[1] < self.ny and n not in seen and n not in blocked:
                    seen.add(n)
                    queue.append(n)
        return False

    def _cells(self, quad: list[Point]) -> set[Cell]:
        key = tuple(round(v, 3) for p in quad for v in p)
        if key not in self.memo:
            i0, i1 = int((min(p[0] for p in quad) - self.x0) / CELL) - 1, int((max(p[0] for p in quad) - self.x0) / CELL) + 1
            j0, j1 = int((min(p[1] for p in quad) - self.y0) / CELL) - 1, int((max(p[1] for p in quad) - self.y0) / CELL) + 1
            hit = {(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1) if inside(self.point((i, j)), quad)}
            self.memo[key] = self._dilate(hit)
        return self.memo[key]

    def clear(self, quads: list[list[Point]]) -> bool:
        """True when the doors still reach the free cell nearest the room centre with the item boxes `quads` in place."""
        if not self.enabled:
            return True
        blocked = set(self.base)
        for q in quads:
            blocked |= self._cells(q)
        goal = self._near(blocked, self.room.centroid, 3.0)
        return goal is not None and all(s not in blocked and self._reach(blocked, s, goal) for s in self.starts)
