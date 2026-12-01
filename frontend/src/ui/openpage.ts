// frontend/src/ui/openpage.ts
import "./dropnotice.css";
import type { Msg } from "../net";
import { el } from "../views/dom";
import { isSafeUrl, pageTitle, PAGE_WINDOW, windowFeatures } from "./openpage_logic";

const TOAST_MS = 20000;

/** Opens the server-requested site in one big named window; when the browser blocks the pop-up, offers a button (a click is a user gesture). */
export class OpenPage {
  private win: Window | null = null;
  private toast = el("div", "dn-toast");
  private timer = 0;

  constructor() {
    this.toast.hidden = true;
    this.toast.setAttribute("role", "status");
    document.body.append(this.toast);
  }

  onMessage(m: Msg): void {
    if (!isSafeUrl(m.url, m.hosts)) return;
    const url = String(m.url);
    const title = pageTitle(m.title);
    if (!this.open(url)) this.offer(url, title);
  }

  /** Reuses and focuses the window opened before; false when the browser refused to open one. */
  private open(url: string): boolean {
    if (this.win && !this.win.closed) {
      this.win.location.href = url; // checked by isSafeUrl in onMessage
      this.win.focus();
      return true;
    }
    // noopener in the features would make window.open return null (no pop-up detection, no reuse): the opener is cut by hand instead.
    const s = window.screen as Screen & { availLeft?: number; availTop?: number };
    const win = window.open("about:blank", PAGE_WINDOW, windowFeatures(s.availWidth, s.availHeight, s.availLeft ?? 0, s.availTop ?? 0));
    if (!win) return false;
    win.opener = null;
    win.location.replace(url); // url was checked by isSafeUrl in onMessage (https, no credentials, allow-listed host)
    this.win = win;
    return true;
  }

  private offer(url: string, title: string): void {
    clearTimeout(this.timer);
    const text = el("span", "dn-text", "The browser blocked the new window.");
    const btn = el("button", "", `Open ${title}`);
    btn.type = "button";
    btn.onclick = () => { if (this.open(url)) this.hide(); };
    this.toast.replaceChildren(text, btn);
    this.toast.hidden = false;
    this.timer = window.setTimeout(() => this.hide(), TOAST_MS);
  }

  private hide(): void {
    clearTimeout(this.timer);
    this.toast.hidden = true;
  }
}
