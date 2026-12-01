// frontend/tests/settings_page/entry.ts
import { Models } from "../../src/ui/models";
import { Settings } from "../../src/ui/settings";

const listeners: ((m: any) => void)[] = [];
const sent: any[] = [];
const net = { on: (f: (m: any) => void) => listeners.push(f), send: (m: any) => sent.push(m), emit: (m: any) => listeners.forEach((f) => f(m)) } as any;
const settings = new Settings(net, document.getElementById("settingsbtn")!);
new Models(net, settings.section("Models"));
(window as any).net = net;
(window as any).sent = sent;
(window as any).ready = true;
