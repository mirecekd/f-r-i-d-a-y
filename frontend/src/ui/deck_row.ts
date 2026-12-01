// frontend/src/ui/deck_row.ts
import { el } from "../views/dom";
import { relativeTime, provenance, type DeckItem } from "./deck_logic";
import { button, menu, thumb, type TileHandlers } from "./deck_tile";

/** One item row of the Deck tree: thumbnail (drag handle), name, subtitle with tags, age and the same actions the tile had. */
export function renderRow(item: DeckItem, key: string, h: TileHandlers, nowSeconds: number): HTMLElement {
  const row = el("div", "dk-row");
  row.dataset.key = key;
  row.dataset.id = item.id;
  row.setAttribute("role", "treeitem");
  row.tabIndex = -1;
  const body = el("div", "dk-body");
  const sub = el("div", "dk-subline");
  sub.append(el("span", "dk-sub", item.subtitle ?? ""));
  for (const t of item.tags) sub.append(el("span", "dk-chip", t));
  body.append(el("div", "dk-title", item.title), sub);
  const from = provenance(item);
  if (from) body.append(button(from, "dk-from", "Open the original item", () => h.parent(item)));
  body.onclick = () => h.open(item);
  const star = button(item.pinned ? "\u2605" : "\u2606", "dk-star", item.pinned ? "Unpin" : "Pin", () => h.pin(item));
  star.setAttribute("aria-pressed", String(item.pinned));
  const shop = item.type === "workshop";
  const place = button(shop ? "Open workshop" : "To desk", "dk-place", shop ? "Enter the workshop" : "Place on the desk", () => h.place(item));
  const more = button("...", "dk-more", "More actions", () => {
    const old = row.querySelector(".dk-menu");
    if (old) return old.remove();
    row.append(menu(item, h, () => row.querySelector(".dk-menu")?.remove()));
  });
  row.append(thumb(item, h), body, el("div", "dk-meta", relativeTime(item.updated_at, nowSeconds)), star, place, more);
  row.addEventListener("dblclick", () => h.open(item));
  return row;
}
