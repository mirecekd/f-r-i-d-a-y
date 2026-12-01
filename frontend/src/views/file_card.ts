// frontend/src/views/file_card.ts
import "./file_card.css";
import { el, safeUrl } from "./dom";
import { fileIcon, formatSize } from "./file_icon";
import { renderTable } from "./table";
import type { Renderer } from "./types";

/** Hooks wired by ui/imagedrop.ts: the buttons send chat messages. */
export const fileCardActions = { chat: (_text: string): void => {} };

function section(title: string): HTMLElement {
  const s = el("div", "fc-sec");
  s.append(el("div", "fc-h", title));
  return s;
}

/**
 * data: `{id, name, kind, size, title, summary, meta, outline[], tables?: [{name, columns, rows}], text_excerpt,
 * truncated, download_url, note?}`. All text goes through textContent.
 */
export const renderFileCard: Renderer = (body, data) => {
  const name = String(data?.name ?? "file");
  const card = el("div", "v-filecard");
  const head = el("div", "fc-head");
  const titles = el("div", "fc-titles");
  titles.append(el("div", "fc-title", String(data?.title || name)), el("div", "fc-sub", `${name} - ${formatSize(Number(data?.size) || 0)}`));
  const badge = el("span", `fc-badge k-${String(data?.kind)}`, String(data?.kind ?? "file"));
  head.append(fileIcon(String(data?.kind)), titles, badge);
  card.append(head);

  const metaBits = Object.entries(data?.meta ?? {}).filter(([, v]) => typeof v === "string" || typeof v === "number").slice(0, 5);
  if (metaBits.length) card.append(el("div", "fc-meta", metaBits.map(([k, v]) => `${k}: ${v}`).join("  |  ")));
  if (data?.note) card.append(el("div", "fc-note", String(data.note)));
  if (data?.summary) card.append(el("p", "fc-summary", String(data.summary)));

  const excerpt = el("pre", "fc-excerpt", String(data?.text_excerpt ?? ""));
  const outline: string[] = Array.isArray(data?.outline) ? data.outline.map(String) : [];
  if (outline.length) {
    const sec = section(data?.kind === "zip" ? "Contents" : "Outline");
    const list = el("ul", "fc-outline");
    for (const h of outline) {
      const li = el("li", "", h);
      li.onclick = () => {
        const at = excerpt.textContent?.indexOf(h) ?? -1;
        if (at < 0) return;
        excerpt.scrollTop = (at / Math.max(excerpt.textContent!.length, 1)) * excerpt.scrollHeight;
      };
      list.append(li);
    }
    sec.append(list);
    card.append(sec);
  }

  for (const t of Array.isArray(data?.tables) ? data.tables : []) {
    const sec = section(String(t?.name ?? "Table"));
    const holder = el("div", "fc-table");
    try {
      renderTable(holder, t);
    } catch (e) {
      holder.textContent = (e as Error).message;
    }
    sec.append(holder);
    card.append(sec);
  }

  if (excerpt.textContent) {
    const sec = section(data?.truncated ? "Text (beginning)" : "Text");
    sec.append(excerpt);
    card.append(sec);
  }

  const bar = el("div", "fc-actions");
  const source = safeUrl(data?.source_url);
  if (source) {
    const o = el("a", "fc-btn", "Open the original");
    o.href = source;
    o.target = "_blank";
    o.rel = "noopener noreferrer";
    bar.append(o);
  }
  const href = safeUrl(data?.download_url);
  if (href) {
    const a = el("a", "fc-btn", "Download");
    a.href = href;
    a.setAttribute("download", name);
    bar.append(a);
  }
  if (data?.web_id) {
    const refresh = el("button", "fc-btn", "Refresh");
    refresh.onclick = () => fileCardActions.chat(`Refresh the page ${String(data.web_id)}`);
    bar.append(refresh);
  }
  const more = el("button", "fc-btn", "Read more");
  more.onclick = () => fileCardActions.chat(data?.web_id ? `Read the next part of the page ${String(data.web_id)}` : `Read the next part of the file ${name}`);
  const sum = el("button", "fc-btn", "Summarize");
  sum.onclick = () => fileCardActions.chat(data?.web_id ? `Summarize the page ${String(data.web_id)}` : `Summarize the file ${name}`);
  bar.append(more, sum);
  card.append(bar);
  body.append(card);
};
