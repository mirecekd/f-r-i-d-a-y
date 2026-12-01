// frontend/src/views/memory_drawer.ts
import "./memory_filters.css";
import { el } from "./dom";
import { action, row, section, segmented, toggle } from "./memory_drawer_ui";
import { LABEL_MODES, PRESETS, TIME_RANGES, type FilterState } from "./memory_filters";
import type { DataStats, FilterResult } from "./memory_filters_apply";
import { KINDS_ORDER, KIND_COLOR, type Kind } from "./memory_orbs";

export interface DrawerHooks {
  patch(p: Partial<FilterState>): void;
  preset(id: (typeof PRESETS)[number][0]): void;
  reset(): void;
  solo(project: string): void;
  recenter(): void;
  close(): void;
}

export interface Drawer {
  root: HTMLElement;
  sync(s: FilterState, r: FilterResult): void;
}

export function buildDrawer(hooks: DrawerHooks, stats: DataStats, totals: Record<Kind, number>): Drawer {
  const root = el("aside", "mgf");
  root.id = "mg-filters";
  root.setAttribute("aria-label", "Memory filters");
  const head = el("div", "mgf-head");
  const x = action("Close", hooks.close, "mgf-x");
  x.setAttribute("aria-label", "Close filters");
  head.append(el("strong", "", "Filters"), x);

  const presets = section("Presets");
  const types = section("Types");
  const projects = section("Projects");
  const time = section("Time");
  const links = section("Relations");
  const view = section("Display");
  const projSearch = el("input", "mgf-q");
  projSearch.type = "search";
  projSearch.placeholder = "Search projects...";
  projSearch.setAttribute("aria-label", "Search projects");
  const projList = el("div", "mgf-list");
  projects.body.append(projSearch, projList);
  let last: FilterState | null = null;
  projSearch.oninput = () => last && fillProjects(last);

  function fillProjects(s: FilterState): void {
    const q = projSearch.value.trim().toLowerCase();
    const hidden = new Set(s.hiddenProjects);
    const items = stats.projects.filter(([p]) => p.toLowerCase().includes(q));
    projList.replaceChildren(
      ...items.map(([p, n]) => {
        const r = row(
          toggle(p || "(no project)", n, !hidden.has(p), (on) => hooks.patch({ hiddenProjects: on ? s.hiddenProjects.filter((h) => h !== p) : [...s.hiddenProjects, p] })),
          action("Only this", () => hooks.solo(p), "mgf-solo"),
        );
        r.classList.add("mgf-prow");
        return r;
      }),
    );
  }

  function fill(s: FilterState): void {
    presets.body.replaceChildren(
      segmented((s.preset === "custom" ? [...PRESETS, ["custom", "Custom"]] : PRESETS) as [string, string][], s.preset, (v) => v !== "custom" && hooks.preset(v as (typeof PRESETS)[number][0]), "Predvolba"),
      action("Default", hooks.reset),
    );
    const setKinds = (on: (k: Kind) => boolean) => hooks.patch({ kinds: Object.fromEntries(KINDS_ORDER.map((k) => [k, on(k)])) as Record<Kind, boolean> });
    types.body.replaceChildren(
      ...KINDS_ORDER.map((k) => toggle(k === "memory" ? "memory (thoughts)" : k, totals[k], s.kinds[k], (on) => hooks.patch({ kinds: { ...s.kinds, [k]: on } }), KIND_COLOR[k])),
      row(action("All", () => setKinds(() => true)), action("None", () => setKinds(() => false)), action("Only projects", () => setKinds((k) => k === "project"))),
    );
    fillProjects(s);
    time.body.replaceChildren(segmented(TIME_RANGES, s.time, (time) => hooks.patch({ time }), "Time range"));
    const hiddenLinks = new Set(s.hiddenLinks);
    links.body.replaceChildren(
      ...stats.linkKinds.map(([k, n]) => toggle(k || "(no kind)", n, !hiddenLinks.has(k), (on) => hooks.patch({ hiddenLinks: on ? s.hiddenLinks.filter((h) => h !== k) : [...s.hiddenLinks, k] }))),
      toggle("Hide isolated nodes", null, s.hideOrphans, (hideOrphans) => hooks.patch({ hideOrphans })),
      el("div", "mgf-lab", "Only around the selected node"),
      segmented<"0" | "1" | "2">([["0", "Off"], ["1", "1 hop"], ["2", "2 hops"]], String(s.focusDepth) as "0", (v) => hooks.patch({ focusDepth: Number(v) as 0 | 1 | 2 }), "Around the selection"),
    );
    const size = el("input", "mgf-range");
    size.type = "range";
    size.min = "0.5";
    size.max = "2";
    size.step = "0.1";
    size.value = String(s.nodeSize);
    size.setAttribute("aria-label", "Node size");
    size.oninput = () => hooks.patch({ nodeSize: Number(size.value) });
    view.body.replaceChildren(
      el("div", "mgf-lab", "Labels"),
      segmented(LABEL_MODES, s.labels, (labels) => hooks.patch({ labels }), "Labels"),
      toggle("Particles on links", null, s.particles, (particles) => hooks.patch({ particles })),
      toggle("Size by weight", null, s.sizeByWeight, (sizeByWeight) => hooks.patch({ sizeByWeight })),
      toggle("Auto-rotate", null, s.autoRotate, (autoRotate) => hooks.patch({ autoRotate })),
      el("div", "mgf-lab", "Node size"),
      size,
      toggle("Freeze the layout", null, s.frozen, (frozen) => hooks.patch({ frozen })),
      action("Recenter", hooks.recenter),
    );
  }

  const scroll = el("div", "mgf-scroll");
  scroll.append(presets.root, types.root, projects.root, time.root, links.root, view.root);
  root.append(head, scroll);
  return {
    root,
    sync(s) {
      last = s;
      fill(s);
    },
  };
}
