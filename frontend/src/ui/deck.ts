// frontend/src/ui/deck.ts
import "./deck.css";
import type * as THREE from "three";
import type { Msg, Net } from "../net";
import { el } from "../views/dom";
import { startTileDrag } from "./deck_drag";
import { filterItems, SORT_LABELS, sortItems, typeChips, type DeckItem, type SortMode } from "./deck_logic";
import { linkInput } from "./deck_url";
import type { TileHandlers } from "./deck_tile";
import { DeckHand } from "./deck_gesture";
import { DeckTreeView } from "./deck_tree_view";
import { isTypingTarget } from "./entitybar_logic";
import { Dropdown } from "./voicepick";
import { dropChatText } from "./workshop_logic";

const SEARCH_DEBOUNCE_MS = 250;

/** The Deck window: a glass folder tree (one folder per item type) of everything saved or created; rows are opened, placed on the desk or dragged onto it. */
export class Deck {
  private panel = el("section", "dk-panel");
  private search = el("input", "dk-search");
  private sort = new Dropdown("Razeni", (id) => { this.mode = id as SortMode; this.syncSort(); this.render(); });
  private chips = el("div", "dk-chips");
  private tree: DeckTreeView;
  /** Hand-gesture adapter: point, select and a pinch drag work on the open panel (see deck_gesture.ts). */
  readonly hand: DeckHand;
  private items: DeckItem[] = [];
  private total = 0;
  private byType: Record<string, number> = {};
  private type = "";
  private mode: SortMode = "newest";
  private timer = 0;
  private loadingMore = false;

  constructor(
    private net: Net,
    private button: HTMLElement,
    private canvas: HTMLElement,
    private camera: THREE.PerspectiveCamera,
    private ask: (text: string) => void,
    private inWorkshop: () => boolean = () => false,
  ) {
    this.panel.hidden = true;
    this.panel.setAttribute("role", "dialog");
    this.panel.setAttribute("aria-label", "Deck");
    this.search.type = "search";
    this.search.placeholder = "Search the Deck...";
    this.search.setAttribute("aria-label", "Search the Deck");
    this.search.oninput = () => { clearTimeout(this.timer); this.timer = window.setTimeout(() => this.request(false), SEARCH_DEBOUNCE_MS); };
    this.syncSort();
    const close = el("button", "dk-close", "Close");
    close.type = "button";
    close.style.minHeight = "44px";
    close.onclick = () => this.setOpen(false);
    const top = el("div", "dk-top");
    const newShop = el("button", "dk-newshop", "New workshop");
    newShop.type = "button";
    newShop.style.minHeight = "44px";
    newShop.onclick = () => this.net.send({ t: "workshop_new" });
    top.append(el("span", "dk-name", "DECK"), this.search, linkInput(net), this.sort.root, newShop, close);
    this.tree = new DeckTreeView(this.handlers, () => this.request(true));
    this.hand = new DeckHand(this.panel, this.tree.root);
    this.panel.append(top, this.chips, this.tree.root);
    document.body.append(this.panel);
    button.onclick = () => this.setOpen(!this.isOpen());
    button.setAttribute("aria-expanded", "false");
    addEventListener("keydown", (e) => {
      if (e.key === "Escape" && this.isOpen()) { e.preventDefault(); this.setOpen(false); }
      else if ((e.key === "d" || e.key === "D") && !e.ctrlKey && !e.metaKey && !e.altKey && !isTypingTarget(e.target as HTMLElement | null)) this.setOpen(!this.isOpen());
    }, true);
    net.on((m) => this.onMessage(m));
  }

  isOpen(): boolean {
    return this.panel.hidden === false;
  }

  setOpen(open: boolean): void {
    this.panel.hidden = !open;
    this.button.setAttribute("aria-expanded", String(open));
    this.button.classList.toggle("on", open);
    if (open) { this.request(false); this.search.focus(); }
  }

  private request(more: boolean): void {
    this.loadingMore = more;
    this.net.send({ t: "deck_list", ...(this.type ? { type: this.type } : {}), ...(this.search.value.trim() ? { q: this.search.value.trim() } : {}), offset: more ? this.items.length : 0 });
  }

  private onMessage(m: Msg): void {
    if (m.t === "deck") {
      const got = (Array.isArray(m.items) ? m.items : []) as DeckItem[];
      this.items = this.loadingMore ? [...this.items, ...got] : got;
      this.loadingMore = false;
      this.total = Number(m.total ?? this.items.length);
      this.byType = m.stats?.by_type ?? {};
      this.render();
    } else if (m.t === "deck_changed" && this.isOpen()) this.request(false);
    else if (m.t === "workshop" && m.op === "enter") this.setOpen(false);
  }

  private handlers: TileHandlers = {
    open: (it) => this.net.send(it.type === "workshop" ? { t: "workshop_open", id: it.id } : { t: "deck_open", id: it.id }),
    place: (it) => this.net.send(it.type === "workshop" ? { t: "workshop_open", id: it.id } : { t: "deck_place", id: it.id }),
    pin: (it) => this.net.send({ t: "deck_pin", id: it.id, pinned: !it.pinned }),
    tag: (it, tags) => this.net.send({ t: "deck_tag", id: it.id, tags }),
    forget: (it) => this.net.send({ t: "deck_forget", id: it.id }),
    parent: (it) => this.net.send({ t: "deck_open", id: it.parent_ids[0] }),
    dragStart: (it, e) => startTileDrag(it, e, this.panel, {
      canvas: this.canvas,
      camera: this.camera,
      onDesk: (item, pos) => (this.inWorkshop() ? this.ask(dropChatText(item.title, item.id)) : this.net.send({ t: "deck_place", id: item.id, ...(pos ? { pos } : {}) })),
      onChat: (item) => this.ask(`Use ${item.title} (${item.id})`),
    }),
  };

  /** Shows the active sort mode in the dropdown (same look as the model and voice pickers). */
  private syncSort(): void {
    this.sort.update(
      (Object.keys(SORT_LABELS) as SortMode[]).map((id) => ({ id, label: SORT_LABELS[id] })),
      this.mode,
    );
  }

  private render(): void {
    this.chips.replaceChildren();
    for (const c of typeChips(this.byType, Object.values(this.byType).reduce((a, b) => a + b, 0) || this.total)) {
      const b = el("button", `dk-fchip${c.type === this.type ? " on" : ""}`, `${c.type || "all"} ${c.count}`);
      b.type = "button";
      b.setAttribute("aria-pressed", String(c.type === this.type));
      b.onclick = () => { this.type = c.type; this.request(false); };
      this.chips.append(b);
    }
    const shown = sortItems(filterItems(this.items, this.type, this.search.value), this.mode);
    this.tree.render({
      items: shown,
      query: this.search.value,
      totals: this.byType,
      keepType: this.type,
      hasMore: this.items.length < this.total,
      emptyText: this.search.value || this.type ? "Nothing found." : "The Deck is empty so far. Drop a file on the desk or ask Friday to create something.",
    });
  }
}
