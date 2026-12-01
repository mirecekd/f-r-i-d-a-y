// frontend/tests/deck_tree.mjs - pure Deck tree logic: node --experimental-strip-types tests/deck_tree.mjs
import assert from "node:assert/strict";
import { buildFolders, flattenTree, seedExpanded, moveRow, indexOfKey, folderLabel, folderKey, itemKey } from "../src/ui/deck_tree.ts";

const mk = (id, type, title, extra = {}) => ({ id, type, title, created_at: 1, updated_at: 1, pinned: false, tags: [], parent_ids: [], ...extra });
const items = [mk("a", "image", "Cat"), mk("b", "file", "Report"), mk("c", "image", "Dog"), mk("d", "note", "Idea", { tags: ["cat"] }), mk("e", "image", "Fox")];

// grouping: most items first, then name; item order inside a folder is kept
const folders = buildFolders(items);
assert.deepEqual(folders.map((f) => f.type), ["image", "file", "note"]);
assert.deepEqual(folders[0].items.map((i) => i.id), ["a", "c", "e"]);
assert.deepEqual(buildFolders([mk("x", "web", "W"), mk("y", "audio", "A")]).map((f) => f.type), ["audio", "web"]);
assert.deepEqual(buildFolders([]), []);

// flatten: a collapsed folder is one row; an open one is followed by its items
let rows = flattenTree(items, { expanded: new Set() });
assert.deepEqual(rows.map((r) => r.key), ["f:image", "f:file", "f:note"]);
assert.equal(rows[0].count, 3);
rows = flattenTree(items, { expanded: new Set([folderKey("image"), folderKey("note")]) });
assert.deepEqual(rows.map((r) => r.key), ["f:image", "i:a", "i:c", "i:e", "f:file", "f:note", "i:d"]);
assert.equal(rows[0].expanded, true);
assert.equal(rows[4].expanded, false);
assert.equal(rows[1].item.title, "Cat");

// totals from the server raise the count when only a page is loaded
rows = flattenTree(items, { expanded: new Set(), totals: { image: 40, file: 1 } });
assert.deepEqual(rows.map((r) => r.count), [40, 1, 1]);

// search keeps the parents of the matches, opens them, and drops folders without a match
rows = flattenTree(items, { expanded: new Set(), query: "cat" });
assert.deepEqual(rows.map((r) => r.key), ["f:image", "i:a", "f:note", "i:d"]);
assert.deepEqual(rows.filter((r) => r.kind === "folder").map((r) => r.count), [1, 1]);
assert.deepEqual(flattenTree(items, { expanded: new Set(), query: "nothing" }), []);
assert.equal(flattenTree(items, { expanded: new Set(), query: "  " }).length, 3);

// empty folders: hidden, except the active type chip
assert.deepEqual(flattenTree([], { expanded: new Set() }), []);
rows = flattenTree([], { expanded: new Set(), keepType: "web", totals: { web: 0 } });
assert.deepEqual(rows.map((r) => r.key), ["f:web"]);
assert.equal(rows[0].count, 0);
assert.deepEqual(flattenTree(items, { expanded: new Set(), keepType: "web", query: "cat" }).map((r) => r.key), ["f:image", "i:a", "f:note", "i:d"]); // a search shows matches only

// seeding: small Deck opens all new folders, a big one only the biggest; seen folders keep the user's choice
let s = seedExpanded(new Set(), new Set(), items);
assert.deepEqual([...s.expanded].sort(), ["f:file", "f:image", "f:note"]);
const big = Array.from({ length: 45 }, (_, i) => mk(`n${i}`, i < 30 ? "image" : "note", `T${i}`));
s = seedExpanded(new Set(), new Set(), big);
assert.deepEqual([...s.expanded], ["f:image"]);
s = seedExpanded(new Set(), new Set(["f:image", "f:note"]), big); // the user closed both earlier
assert.equal(s.expanded.size, 0);

// keyboard moves
rows = flattenTree(items, { expanded: new Set([folderKey("image")]) }); // f:image i:a i:c i:e f:file f:note
assert.deepEqual(moveRow(rows, 0, "ArrowDown"), { index: 1 });
assert.deepEqual(moveRow(rows, 5, "ArrowDown"), { index: 5 });
assert.deepEqual(moveRow(rows, 0, "ArrowUp"), { index: 0 });
assert.deepEqual(moveRow(rows, 2, "Home"), { index: 0 });
assert.deepEqual(moveRow(rows, 2, "End"), { index: 5 });
assert.deepEqual(moveRow(rows, 4, "ArrowRight"), { index: 4, toggle: "expand" });
assert.deepEqual(moveRow(rows, 0, "ArrowRight"), { index: 1 });
assert.deepEqual(moveRow(rows, 1, "ArrowRight"), { index: 1 });
assert.deepEqual(moveRow(rows, 0, "ArrowLeft"), { index: 0, toggle: "collapse" });
assert.deepEqual(moveRow(rows, 4, "ArrowLeft"), { index: 4 });
assert.deepEqual(moveRow(rows, 3, "ArrowLeft"), { index: 0 });
assert.deepEqual(moveRow(rows, 1, "x"), { index: 1 });
assert.deepEqual(moveRow([], 0, "ArrowDown"), { index: -1 });
assert.equal(indexOfKey(rows, itemKey("c")), 2);
assert.equal(indexOfKey(rows, "i:zzz"), -1);
assert.deepEqual(["image", "web", "model", "memory", "thing", ""].map(folderLabel), ["Images", "Web pages", "Models", "Memory", "Thing", "Other"]);
console.log("deck_tree: all tests passed");
