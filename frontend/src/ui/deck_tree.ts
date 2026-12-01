// frontend/src/ui/deck_tree.ts
import { filterItems, type DeckItem } from "./deck_logic.ts";

/** Pure Deck tree logic (folders by item type, visible rows, keyboard moves); no DOM, so node can test it. */
export interface FolderRow { kind: "folder"; key: string; type: string; count: number; expanded: boolean }
export interface ItemRow { kind: "item"; key: string; item: DeckItem }
export type TreeRow = FolderRow | ItemRow;

export interface Folder { type: string; items: DeckItem[] }

/** Stable keys: they survive a re-render, so focus, expansion and scroll position can be kept. */
export const folderKey = (type: string): string => `f:${type}`;
export const itemKey = (id: string): string => `i:${id}`;

const FOLDER_LABELS: Record<string, string> = { image: "Images", file: "Files", web: "Web pages", model: "Models", note: "Notes", workshop: "Workshops", memory: "Memory", audio: "Audio" };

/** Folder title for an item type; unknown types get their name with a capital letter. */
export function folderLabel(type: string): string {
  return FOLDER_LABELS[type] ?? (type ? type[0].toUpperCase() + type.slice(1) : "Other");
}

/** Folders by item type (most items first, then name); the order of items inside a folder is kept (sort before building). */
export function buildFolders(items: readonly DeckItem[]): Folder[] {
  const by = new Map<string, DeckItem[]>();
  for (const it of items) by.set(it.type, [...(by.get(it.type) ?? []), it]);
  return [...by].map(([type, list]) => ({ type, items: list })).sort((a, b) => b.items.length - a.items.length || a.type.localeCompare(b.type));
}

export interface FlattenOptions {
  /** Folder keys that are open. Ignored while a search query is active: every folder with a match is open then. */
  expanded: ReadonlySet<string>;
  query?: string;
  /** Server counts per type; a folder shows this number when it is larger than the loaded items (paging). */
  totals?: Readonly<Record<string, number>>;
  /** The one folder that stays visible while empty (the active type chip); every other empty folder is hidden. */
  keepType?: string;
}

/** Visible rows, top to bottom: a folder row, then its item rows when it is open. A search keeps the folders of the matches. */
export function flattenTree(items: readonly DeckItem[], o: FlattenOptions): TreeRow[] {
  const query = (o.query ?? "").trim();
  const shown = query ? filterItems([...items], "", query) : items;
  const folders = buildFolders(shown);
  if (o.keepType && !folders.some((f) => f.type === o.keepType) && !query) folders.push({ type: o.keepType, items: [] });
  const rows: TreeRow[] = [];
  for (const f of folders) {
    const key = folderKey(f.type);
    const expanded = query ? true : o.expanded.has(key);
    rows.push({ kind: "folder", key, type: f.type, count: Math.max(f.items.length, query ? 0 : o.totals?.[f.type] ?? 0), expanded });
    if (expanded) for (const item of f.items) rows.push({ kind: "item", key: itemKey(item.id), item });
  }
  return rows;
}

/** Folders never seen before are opened when the Deck is small (up to 40 items) or when they are the biggest one; the user's toggles stay. */
export function seedExpanded(expanded: ReadonlySet<string>, seen: ReadonlySet<string>, items: readonly DeckItem[]): { expanded: Set<string>; seen: Set<string> } {
  const nextExpanded = new Set(expanded), nextSeen = new Set(seen);
  buildFolders(items).forEach((f, i) => {
    const key = folderKey(f.type);
    if (nextSeen.has(key)) return;
    nextSeen.add(key);
    if (items.length <= 40 || i === 0) nextExpanded.add(key);
  });
  return { expanded: nextExpanded, seen: nextSeen };
}

export interface RowMove { index: number; toggle?: "expand" | "collapse" }

/** Target row for a keyboard key from row `index`: Up, Down, Home and End move; Right opens a folder or steps into it; Left closes a folder or goes to the parent folder. */
export function moveRow(rows: readonly TreeRow[], index: number, key: string): RowMove {
  const last = rows.length - 1;
  const row = rows[index];
  if (last < 0 || !row) return { index: last < 0 ? -1 : 0 };
  if (key === "ArrowDown") return { index: Math.min(last, index + 1) };
  if (key === "ArrowUp") return { index: Math.max(0, index - 1) };
  if (key === "Home") return { index: 0 };
  if (key === "End") return { index: last };
  if (key === "ArrowRight" && row.kind === "folder") return row.expanded ? { index: Math.min(last, index + 1) } : { index, toggle: "expand" };
  if (key === "ArrowLeft") {
    if (row.kind === "folder") return row.expanded ? { index, toggle: "collapse" } : { index };
    for (let i = index - 1; i >= 0; i--) if (rows[i].kind === "folder") return { index: i };
  }
  return { index };
}

/** Index of the row with this key, or -1. */
export function indexOfKey(rows: readonly TreeRow[], key: string): number {
  return rows.findIndex((r) => r.key === key);
}
