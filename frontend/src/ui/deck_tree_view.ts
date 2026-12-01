// frontend/src/ui/deck_tree_view.ts
import { el } from "../views/dom";
import { isTypingTarget } from "./entitybar_logic";
import { renderRow } from "./deck_row";
import type { DeckItem } from "./deck_logic";
import type { TileHandlers } from "./deck_tile";
import { flattenTree, folderLabel, indexOfKey, moveRow, seedExpanded, type FolderRow, type TreeRow } from "./deck_tree";

export interface TreeInput {
  /** Items already sorted; the order inside a folder is kept. */
  items: DeckItem[];
  query: string;
  totals: Record<string, number>;
  /** Active type chip: its folder stays visible when empty. */
  keepType: string;
  hasMore: boolean;
  emptyText: string;
}

/**
 * The Deck as a scrollable tree: folder rows by type, item rows inside. The root is the scroll container (wheel, touch and the
 * hand adapter in deck_gesture.ts all scroll it). All rows are in the DOM: fine up to a few hundred; virtualise beyond ~500 rows if the Deck ever grows that large.
 */
export class DeckTreeView {
  readonly root = el("div", "dk-tree");
  private expanded = new Set<string>();
  private seen = new Set<string>();
  private rows: TreeRow[] = [];
  private focusKey = "";
  private last: TreeInput | null = null;

  constructor(private handlers: TileHandlers, private loadMore: () => void) {
    this.root.setAttribute("role", "tree");
    this.root.onkeydown = (e) => this.onKey(e);
  }

  /** The folder or item row element under a screen point (for the hand cursor), or null. */
  rowAt(x: number, y: number): HTMLElement | null {
    return (document.elementFromPoint(x, y) as HTMLElement | null)?.closest<HTMLElement>(".dk-row, .dk-folder") ?? null;
  }

  /** Redraws all rows; unseen folders get their default open state, the scroll position and focused row are kept. */
  render(input: TreeInput): void {
    this.last = input;
    const seeded = seedExpanded(this.expanded, this.seen, input.items);
    this.expanded = seeded.expanded;
    this.seen = seeded.seen;
    this.rows = flattenTree(input.items, { expanded: this.expanded, query: input.query, totals: input.totals, keepType: input.keepType });
    const top = this.root.scrollTop;
    const now = Date.now() / 1000;
    const nodes = this.rows.map((r) => (r.kind === "folder" ? this.folder(r) : renderRow(r.item, r.key, this.handlers, now)));
    this.root.replaceChildren(...nodes);
    if (!input.items.length) this.root.append(el("div", "dk-empty", input.emptyText));
    else if (input.hasMore) {
      const more = el("button", "dk-more-page", "Load more");
      more.type = "button";
      more.onclick = () => this.loadMore();
      this.root.append(more);
    }
    this.root.scrollTop = top;
    if (indexOfKey(this.rows, this.focusKey) < 0) this.focusKey = this.rows[0]?.key ?? "";
    this.nodeOf(this.focusKey)?.setAttribute("tabindex", "0");
  }

  private folder(r: FolderRow): HTMLElement {
    const f = el("div", "dk-folder");
    f.dataset.key = r.key;
    f.setAttribute("role", "treeitem");
    f.setAttribute("aria-expanded", String(r.expanded));
    f.tabIndex = -1;
    f.append(el("span", "dk-chev", r.expanded ? "\u25be" : "\u25b8"), el("span", "dk-fname", folderLabel(r.type)), el("span", "dk-count", String(r.count)));
    f.onclick = () => this.toggle(r.key);
    return f;
  }

  private toggle(key: string, to?: boolean): void {
    const open = to ?? !this.expanded.has(key);
    if (open) this.expanded.add(key); else this.expanded.delete(key);
    this.focusKey = key;
    if (this.last) this.render(this.last);
    this.nodeOf(key)?.focus();
  }

  private nodeOf(key: string): HTMLElement | null {
    return [...this.root.querySelectorAll<HTMLElement>("[data-key]")].find((n) => n.dataset.key === key) ?? null;
  }

  private onKey(e: KeyboardEvent): void {
    if (isTypingTarget(e.target as HTMLElement | null)) return;
    const node = (e.target as HTMLElement).closest<HTMLElement>("[data-key]");
    const at = node ? indexOfKey(this.rows, node.dataset.key ?? "") : -1;
    if (at < 0) return;
    const row = this.rows[at];
    if ((e.key === "Enter" || e.key === " ") && e.target === node) {
      e.preventDefault();
      if (row.kind === "folder") this.toggle(row.key);
      else this.handlers.open(row.item);
      return;
    }
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    const mv = moveRow(this.rows, at, e.key);
    if (mv.toggle) return this.toggle(row.key, mv.toggle === "expand");
    const target = this.rows[mv.index];
    if (!target) return;
    this.nodeOf(this.focusKey)?.setAttribute("tabindex", "-1");
    this.focusKey = target.key;
    const next = this.nodeOf(target.key);
    next?.setAttribute("tabindex", "0");
    next?.focus();
  }
}
