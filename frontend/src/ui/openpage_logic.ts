// frontend/src/ui/openpage_logic.ts - pure helpers of the open_page window (no DOM, tested with node)

export const PAGE_WINDOW = "friday-page";
export const BUILTIN_HOSTS = ["www.worldmonitor.app"];
const MAX_URL = 300;
const SCREEN_SHARE = 0.9;

/** True for a plain https URL (no credentials, at most 300 characters) whose host is built in or sent by the server. */
export function isSafeUrl(url: unknown, serverHosts: unknown = []): boolean {
  if (typeof url !== "string" || !url || url.length > MAX_URL) return false;
  let u: URL;
  try { u = new URL(url); } catch { return false; }
  if (u.protocol !== "https:" || u.username || u.password || !u.hostname) return false;
  const extra = Array.isArray(serverHosts) ? serverHosts.filter((h): h is string => typeof h === "string") : [];
  return [...BUILTIN_HOSTS, ...extra].some((h) => h.toLowerCase() === u.hostname.toLowerCase());
}

/** window.open features: about 90 percent of the available screen, centred. */
export function windowFeatures(availWidth: number, availHeight: number, availLeft = 0, availTop = 0): string {
  const w = Math.max(320, Math.round(availWidth * SCREEN_SHARE));
  const h = Math.max(240, Math.round(availHeight * SCREEN_SHARE));
  const left = Math.max(0, Math.round(availLeft + (availWidth - w) / 2));
  const top = Math.max(0, Math.round(availTop + (availHeight - h) / 2));
  return `popup=yes,width=${w},height=${h},left=${left},top=${top}`;
}

/** Short label for the window and the blocked-pop-up button. */
export function pageTitle(title: unknown): string {
  const t = typeof title === "string" ? title.replace(/\s+/g, " ").trim().slice(0, 80) : "";
  return t || "page";
}
