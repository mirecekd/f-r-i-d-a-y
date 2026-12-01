// frontend/tests/ui_text.mjs - the interface is English: no Czech words or diacritics in frontend/src or index.html - node --experimental-strip-types tests/ui_text.mjs
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const ROOT = new URL("..", import.meta.url).pathname;
/** Files that may hold Czech: none today (native language names arrive from the server). */
const ALLOWLIST = new Set([]);
const DIACRITICS = /[ěščřžýáíéúůďťňĚŠČŘŽ]/;
const WORDS = new RegExp(
  "\\b(Zavrit|Otevrit|Spojit|Zeptat|Pridat|Zaznam|Sonda|Hledam|Hledat|Vzpominam|Stavim|Pracuji|Divam|Volam|Nova|Nove|Zrusit|Zadne|Palec|Zkriz|Zapomenout|Dilna|Dilnu|Dilny|Zdroje|Gesta|Hlas|Jazyk|Premysleni|Zvuk|Zpet|Ulozit|Nahrano|Nahravam|PRIPRAV|Postav|Kamera|Obe|Ukaz|mavni|Nastaveni|Pamet|Pripnout|Odepnout|Stitky|Stahnout|Obnovit|Shrnout|Smazat|Odebrat|Vysledky|Vysledek|Polozka|Nazev|Nenalezeno|Pouzij|Pridej|Odeber|Rekni|Napis|Pust|soubor|obrazek|neni|zatim|pred|vcera)\\b",
  "i",
);

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p, out);
    else if (/\.(ts|js|html)$/.test(name)) out.push(p);
  }
  return out;
}

/** Strips comments so that only strings and code are scanned (comments may mention old words in history notes). */
const stripComments = (line) => line.replace(/\/\/.*$/, "").replace(/\/\*.*?\*\//g, "");

const files = [...walk(join(ROOT, "src")), join(ROOT, "index.html")];
const bad = [];
for (const f of files) {
  const rel = relative(ROOT, f);
  if (ALLOWLIST.has(rel)) continue;
  readFileSync(f, "utf8").split("\n").forEach((line, i) => {
    const code = f.endsWith(".html") ? line : stripComments(line);
    const m = code.match(DIACRITICS) ?? code.match(WORDS);
    if (m) bad.push(`${rel}:${i + 1}: "${m[0]}"`);
  });
}
if (bad.length) {
  console.error(`FAIL: Czech text in the interface (${bad.length}):\n${bad.join("\n")}`);
  process.exit(1);
}
console.log(`ok: ${files.length} files, no Czech words or diacritics`);
