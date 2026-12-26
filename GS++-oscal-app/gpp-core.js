/* ==GPP-CORE-START== v1  ————————————————————————————————————————————————
   Gemeinsamer Kern aller GS++-oscal-app: Konfiguration, Prompt-Registrierung,
   Quellen-Pins und der Artefaktspeicher.

   WICHTIG — alle Apps binden diese Datei per <script src="gpp-core.js"> ein;
   sie muss neben den HTML-Dateien liegen (Weitergabe nur als kompletter
   Ordner bzw. GS++-oscal-app.zip). Fehlt sie, zeigt jede App beim Start eine
   deutliche Fehlermeldung statt still zu scheitern. Einzeldatei-Portabilität
   ist ab Version 3 bewusst aufgegeben.

   Ablage:
     localStorage  gpp:cfg:*   Konfiguration (klein, synchron beim Start lesbar)
     IndexedDB     gpp-artefacts/artefacts   Artefakte (OSCAL-Dokumente, oft > 500 kB;
                   localStorage wäre nach wenigen SSPs voll)
     IndexedDB     gpp-remote/outbox   noch nicht übertragene Datenbank-Pushes
                   (eigene DB, damit alte Kern-Stände im Cache nie an einer
                   hochgezählten gpp-artefacts-Version scheitern)
     IndexedDB     gpp-ai-cache/results   Ergebnisse von KI-Aufrufen je Chunk (v4)
   ———————————————————————————————————————————————————————————————————— */
/* Wird erhöht, sobald der Kern etwas anbietet, ohne das die Werkzeuge nicht mehr
   starten (v2: gppFloatingSave, gppAttrArg; v3: gppRemote — Sync mit der
   gemeinsamen Datenbank). Jede Seite prüft beim Start gegen
   ihren Mindeststand — nur so fällt ein alter, aus dem Browser-Cache geladener
   Kern auf, statt beim ersten Aufruf einer neuen Funktion das ganze Skript
   abzubrechen. Die Prüfung auf ein beliebiges Symbol reicht dafür nicht.
   v4: gppAi (KI-Aufrufe mit Schema, Pool, Chunking, Cache) und gppDocText
   (Text aus PDF/DOCX/…) — Generator und Editor haben keine eigene Kopie mehr.
   4.3: gppMappings (zentrale Multi-Standard-Mapping-Anzeige ED23, ISO 27001/2,
   C5:2026, ENISA NIS2) — die vier Apps haben keine eigene ED23-Kopie mehr.
   4.4: gppAi.chatWithTools (Tool-Schleife fuer Gemini, OpenRouter, OpenAI +
   ReAct-Fallback) und gppAgentHost (postMessage-Bruecke fuer gpp-agent.js).
   4.5: gppLoadLib("gpp-oscal-validate.js") / oscalValidate (Lazy-Load der
   ausgelagerten 570-KB-OSCAL-1.2.2-Validierungsbibliothek unter https:// und
   file:// ohne Boot-Overhead).
   4.6: gppFilterDock reiht sich im normalen Flex-Fluss in #sidebar (oder
   container) ein und nutzt Design-Tokens aus gpp-core.css statt position:fixed
   ueber dem ersten Navigationseintrag (ERRATA E-003).
   4.7: Eigener Versions-Cache-Buster fuer gpp-agent.js (ERRATA E-007).
   4.8: C5:2026-Katalog auf fd0e5273 umgepinnt (Issue #62, ohne gc-undefined).
   4.9: Methodik-Profile auf 84fcf68c (alle 19 SOLLTE-Methodik-Controls inkl.
   VRB.6.2/VRB.7.1) umgepinnt; gppRegisterPrompts meldet Registrierungen per
   CustomEvent/postMessage an config.html (Issue #67). */
const GPP_CORE_VERSION = "5.0";
const GPP_AGENT_SCRIPT_VERSION = "1.2.4";
const GPP_CFG_PREFIX = "gpp:cfg:";
const _GPP_CORE_BASE_URL = (typeof document !== "undefined" && document.currentScript && document.currentScript.src)
  ? document.currentScript.src.replace(/[^/?#]+(?:\?.*)?(?:#.*)?$/, "")
  : "";

/* gpp-core.css gehoert seit Issue #40 zum Kern (Design-Tokens, Scrollbalken):
   die Seiten tragen ihre Farben nicht mehr selbst. Fehlt das Stylesheet, ist
   alles grau — das soll im Log stehen, nicht geraten werden. Kein Abbruch:
   die Werkzeuge funktionieren, sie sehen nur falsch aus. */
if (typeof document !== "undefined" && typeof getComputedStyle === "function") {
  try {
    if (!getComputedStyle(document.documentElement).getPropertyValue("--bg-deep").trim()) {
      console.error("gpp-core.css fehlt oder wurde nicht geladen — bitte die komplette Sammlung (Ordner bzw. GS++-oscal-app.zip) entpacken; Farben und Scrollbalken kommen aus dem gemeinsamen Stylesheet.");
    }
  } catch (e) { /* kein DOM (Worker o. ae.) */ }
}

/* ---------- Farbschema (Issue #40) ----------
   Die Tokens liegen in gpp-core.css; hier nur das Attribut am <html> und die
   gemerkte Wahl. Das erste Setzen uebernimmt ein Snippet im <head> jeder Seite
   (dieser Kern laedt erst am Ende des Bodys); hier kommen Wechsel zur Laufzeit
   und die Uebernahme aus anderen Tabs (storage-Event) dazu. */
const GPP_THEME_KEY = "ui:theme";
const gppTheme = {
  options: [["dark", "Dunkel"], ["light", "Hell"], ["system", "System"]],
  get() {
    const v = localStorage.getItem(GPP_CFG_PREFIX + GPP_THEME_KEY) || "dark";
    return ["dark", "light", "system"].includes(v) ? v : "dark";
  },
  /* Wirksames Schema — bei "system" entscheidet das Betriebssystem. */
  effective() {
    const v = this.get();
    if (v !== "system") return v;
    return (typeof matchMedia === "function" && matchMedia("(prefers-color-scheme: light)").matches) ? "light" : "dark";
  },
  label(v) { const o = this.options.find(x => x[0] === (v || this.get())); return o ? o[1] : "Dunkel"; },
  apply(v, doc) {
    const root = (doc || document).documentElement;
    v = v || this.get();
    if (v === "system") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", v);
  },
  set(v) {
    localStorage.setItem(GPP_CFG_PREFIX + GPP_THEME_KEY, v);
    this.apply(v);
  },
  /* Naechster Wert fuer einen Kreis-Knopf: Dunkel -> Hell -> System -> Dunkel */
  next() { const i = this.options.findIndex(x => x[0] === this.get()); return this.options[(i + 1) % this.options.length][0]; },
};
if (typeof document !== "undefined") {
  try { gppTheme.apply(); } catch (e) { /* kein DOM */ }
  window.addEventListener("storage", e => { if (e.key === GPP_CFG_PREFIX + GPP_THEME_KEY) gppTheme.apply(); });
}

/* ---------- Listenfilter ----------
   Eine Liste mit mehr als `min` Eintraegen (Vorgabe 10) bekommt als ersten
   Eintrag ein Suchfeld, das die Eintraege per Textvergleich ein- und ausblendet
   — Zielobjekte im Generator, Komponenten im Editor, Artefakte in der
   Uebersicht. Aufruf nach JEDEM Neu-Rendern des Containers; der Suchtext
   ueberlebt das Neu-Rendern (gemerkt je Container-ID). Ausblenden ueber eine
   Klasse mit !important, weil Eintraege oft eigene display-Klassen (flex)
   tragen, gegen die das hidden-Attribut verliert. */
const _gppListFilterText = new Map();
function gppListFilter(container, opts = {}) {
  if (!container) return 0;
  const min = opts.min ?? 10;
  const key = opts.key || container.id || "";
  const alt = container.querySelector(":scope > .gpp-listfilter");
  if (alt) alt.remove();
  const items = [...container.querySelectorAll(opts.item || ":scope > *")].filter(el => !el.classList.contains("gpp-listfilter"));
  items.forEach(el => el.classList.remove("gpp-listfilter-hidden"));
  if (items.length <= min) return items.length;

  const wrap = document.createElement(/^(UL|OL)$/.test(container.tagName) ? "li" : "div");
  wrap.className = "gpp-listfilter";
  const input = document.createElement("input");
  input.type = "search"; input.autocomplete = "off"; input.spellcheck = false;
  input.placeholder = opts.placeholder || `${items.length} Einträge filtern …`;
  input.setAttribute("aria-label", "Liste filtern");
  input.value = _gppListFilterText.get(key) || "";
  const count = document.createElement("span");
  count.className = "gpp-listfilter-count";
  const apply = () => {
    const q = input.value.trim().toLowerCase();
    let n = 0;
    items.forEach(el => {
      const hit = !q || (el.textContent || "").toLowerCase().includes(q);
      el.classList.toggle("gpp-listfilter-hidden", !hit);
      if (hit) n++;
    });
    count.textContent = q ? `${n} / ${items.length}` : String(items.length);
    _gppListFilterText.set(key, input.value);
  };
  input.addEventListener("input", apply);
  input.addEventListener("keydown", e => { if (e.key === "Escape") { input.value = ""; apply(); } });
  wrap.append(input, count);
  container.prepend(wrap);
  apply();
  return items.length;
}

/* ---------- Zentrale Gemini-4-Modellliste (Stand Dezember 2026) ----------
   Eine Quelle der Wahrheit fuer config.html und alle Werkzeug-Shims.
   gemini-4-argon ist abgekündigt (15.12.2026 Redirect auf Carbon) und bewusst
   ausgeschlossen; gemini-3.5-flash und alte Previews ebenso. */
const GPP_GEMINI_MODELS = [
  { id: "gemini-4-hydrogen",   label: "gemini-4-hydrogen (Standard · Free & Paid · $1.50/$7.50)", xhigh: true,  longDecode: true },
  { id: "gemini-4-neon",       label: "gemini-4-neon (Judge / Prüfung · Paid · $3/$15)",          xhigh: true,  longDecode: true },
  { id: "gemini-4-carbon",     label: "gemini-4-carbon (Tiefstes Reasoning · Paid · $4/$20)",     xhigh: false, longDecode: true },
  { id: "gemini-3.8-flash",    label: "gemini-3.8-flash (Vorgänger-Flash · GA)",                  xhigh: false, longDecode: false },
  { id: "gemini-3.6-flash",    label: "gemini-3.6-flash (GA)",                                    xhigh: false, longDecode: false },
  { id: "gemini-3.5-flash-lite", label: "gemini-3.5-flash-lite (Schnell / Günstig · GA)",         xhigh: false, longDecode: false },
];
const GPP_DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen";
const GPP_RETIRED_GEMINI_MAP = {
  "gemini-4-argon": "gemini-4-neon",
  "gemini-3.7-flash": "gemini-3.8-flash",
  "gemini-3.5-flash": "gemini-4-hydrogen",
  "gemini-3.1-flash-lite": "gemini-3.5-flash-lite",
  "gemini-3.1-flash-lite-preview": "gemini-3.5-flash-lite",
  "gemini-3-flash-preview": "gemini-4-hydrogen",
  "gemini-3-pro-preview": "gemini-4-neon",
  "gemini-3.1-pro-preview": "gemini-4-neon",
  "gemini-2.5-pro": "gemini-4-hydrogen",
  "gemini-2.5-flash": "gemini-4-hydrogen",
  "gemini-2.0-flash": "gemini-4-hydrogen",
};

/* ---------- Konfiguration ---------- */
const GPP_CFG_DEFAULTS = {
  "ai:backend": "gemini",
  // Farbschema aller Seiten: dark | light | system (Issue #40). Dunkel ist die
  // Vorgabe, weil die Sammlung so gebaut wurde und Umsteiger nichts merken sollen.
  "ui:theme": "dark",
  "ai:model:gemini": GPP_DEFAULT_GEMINI_MODEL,
  "ai:model:openrouter": "",
  // Dritter Weg: ein selbst betriebener OpenAI-kompatibler Endpoint
  // (vLLM, LM Studio, Ollama, LiteLLM, Azure-Proxy …).
  "ai:model:openai": "",
  "ai:base:openai": "",
  "ai:thinking": "medium",
  "ai:effort": "medium",
  // Maximales kombiniertes Thinking+Output-Budget (Gemini 4: synchron 65536,
  // Long Decode ueber continuationToken-Hops bis 1048576 abzgl. Input).
  "ai:maxoutput": "65536",
  "ai:grounding": "0",
  "ai:checker:backend": "same",
  "ai:checker:model": "",
  "ai:or:structuredonly": "1",
  // Beschreibt die Institution (KRITIS, NIS2, Branche …) und geht als
  // Hintergrund in die KI-Aufrufe aller Werkzeuge ein.
  "ai:context": "",
  // Optionaler GitHub-Token nur fürs Auflisten von Verzeichnissen (read-only
  // genügt). Ohne ihn gelten 60 Anfragen/Stunde; die Browser-Anmeldung an
  // github.com zählt dabei nicht, api.github.com wertet keine Cookies aus.
  "gh:token": "",
  "run:concurrency": "4",
  // Zwei Chunk-Begriffe, bewusst getrennt: der Validator zerlegt nach ANZAHL
  // (Befunde je Aufruf), die Generatoren nach ZEICHEN (Dokumenttext je Aufruf).
  // Ein gemeinsamer Schlüssel hätte in der jeweils anderen Einheit unsinnige
  // Werte erzeugt — 6 Zeichen bzw. 28000 Befunde.
  "run:chunk": "6",
  "run:chunkchars": "28000",
  "run:retries": "2",
  // Gemeinsame Datenbank (optional, Abschnitt "Zusammenarbeit" in config.html).
  // Ohne db:url verhält sich die Sammlung exakt wie ohne diese Schlüssel.
  "db:url": "",
  "db:anonkey": "",
  "db:auth:mode": "passwort",
  "db:auth:provider": "keycloak",
  "db:email": "",
  // Opt-in für dauerhaftes Speichern von Secrets (API-Keys, GitHub-Token) im
  // localStorage. Standardmäßig aus: Secrets bleiben nur im sessionStorage / Speicher.
  "sec:persist:localStorage": "0",
};

const GPP_SECRET_PERSIST_KEY = "sec:persist:localStorage";
const _gppSecretMem = new Map();
function _gppIsSecretKey(key) {
  return key === "gh:token" || String(key || "").startsWith("ai:key:");
}
function _gppSessionGet(fullKey) {
  try { return sessionStorage.getItem(fullKey); } catch (e) { return null; }
}
function _gppSessionSet(fullKey, val) {
  try { sessionStorage.setItem(fullKey, val); } catch (e) { /* private mode / quota */ }
}
function _gppSessionRemove(fullKey) {
  try { sessionStorage.removeItem(fullKey); } catch (e) { /* noop */ }
}
function _gppMigrateLegacySecrets() {
  let migrated = 0;
  try {
    if (localStorage.getItem(GPP_CFG_PREFIX + GPP_SECRET_PERSIST_KEY) === "1") return 0;
    for (const fullKey of Object.keys(localStorage)) {
      if (!fullKey.startsWith(GPP_CFG_PREFIX)) continue;
      const key = fullKey.slice(GPP_CFG_PREFIX.length);
      if (!_gppIsSecretKey(key)) continue;
      const val = localStorage.getItem(fullKey);
      if (val) {
        _gppSecretMem.set(key, val);
        if (_gppSessionGet(fullKey) === null) _gppSessionSet(fullKey, val);
        migrated++;
      }
      localStorage.removeItem(fullKey);
    }
  } catch (e) { /* kein Storage */ }
  return migrated;
}

function _gppMigrateLegacyAiSettings() {
  try {
    const mKey = GPP_CFG_PREFIX + "ai:model:gemini";
    const curModel = localStorage.getItem(mKey);
    if (curModel && GPP_RETIRED_GEMINI_MAP[curModel]) {
      localStorage.setItem(mKey, GPP_RETIRED_GEMINI_MAP[curModel]);
    }
    /* Gemini 4 lehnt thinkingLevel="minimal" mit HTTP 400 ab -> auf "low" heben. */
    const tKey = GPP_CFG_PREFIX + "ai:thinking";
    if (localStorage.getItem(tKey) === "minimal") {
      localStorage.setItem(tKey, "low");
    }
  } catch (e) { /* kein Storage */ }
}
_gppMigrateLegacyAiSettings();

const gppCfg = {
  _migratedSecretsCount: _gppMigrateLegacySecrets(),
  isSecretKey: _gppIsSecretKey,
  persistSecrets() {
    return localStorage.getItem(GPP_CFG_PREFIX + GPP_SECRET_PERSIST_KEY) === "1";
  },
  setPersistSecrets(enabled) {
    const on = !!enabled;
    localStorage.setItem(GPP_CFG_PREFIX + GPP_SECRET_PERSIST_KEY, on ? "1" : "0");
    try {
      const secretKeys = new Set(["ai:key:gemini", "ai:key:openrouter", "ai:key:openai", "gh:token", ..._gppSecretMem.keys()]);
      try {
        for (const k of Object.keys(sessionStorage)) {
          if (k.startsWith(GPP_CFG_PREFIX)) {
            const shortKey = k.slice(GPP_CFG_PREFIX.length);
            if (_gppIsSecretKey(shortKey)) secretKeys.add(shortKey);
          }
        }
      } catch (e) { /* kein sessionStorage */ }
      for (const k of Object.keys(localStorage)) {
        if (k.startsWith(GPP_CFG_PREFIX)) {
          const shortKey = k.slice(GPP_CFG_PREFIX.length);
          if (_gppIsSecretKey(shortKey)) secretKeys.add(shortKey);
        }
      }
      for (const key of secretKeys) {
        const fullKey = GPP_CFG_PREFIX + key;
        if (on) {
          const val = _gppSecretMem.get(key) ?? _gppSessionGet(fullKey);
          if (val) localStorage.setItem(fullKey, val);
        } else {
          const val = localStorage.getItem(fullKey);
          if (val) {
            _gppSecretMem.set(key, val);
            if (_gppSessionGet(fullKey) === null) _gppSessionSet(fullKey, val);
          }
          localStorage.removeItem(fullKey);
        }
      }
    } catch (e) { /* Storage nicht verfügbar */ }
  },
  get(key, fallback) {
    if (_gppIsSecretKey(key)) {
      const fullKey = GPP_CFG_PREFIX + key;
      if (_gppSecretMem.has(key)) return _gppSecretMem.get(key);
      const sv = _gppSessionGet(fullKey);
      if (sv !== null) { _gppSecretMem.set(key, sv); return sv; }
      if (this.persistSecrets()) {
        const lv = localStorage.getItem(fullKey);
        if (lv !== null) {
          _gppSecretMem.set(key, lv);
          _gppSessionSet(fullKey, lv);
          return lv;
        }
      }
      return fallback !== undefined ? fallback : (GPP_CFG_DEFAULTS[key] ?? "");
    }
    const v = localStorage.getItem(GPP_CFG_PREFIX + key);
    if (v !== null) return v;
    return fallback !== undefined ? fallback : (GPP_CFG_DEFAULTS[key] ?? "");
  },
  getNum(key, fallback) {
    const n = parseInt(this.get(key), 10);
    return Number.isFinite(n) ? n : fallback;
  },
  getBool(key) { return this.get(key) === "1"; },
  set(key, value) {
    const str = String(value);
    const fullKey = GPP_CFG_PREFIX + key;
    if (_gppIsSecretKey(key)) {
      _gppSecretMem.set(key, str);
      if (str) _gppSessionSet(fullKey, str); else _gppSessionRemove(fullKey);
      if (this.persistSecrets()) {
        if (str) localStorage.setItem(fullKey, str); else localStorage.removeItem(fullKey);
      } else {
        localStorage.removeItem(fullKey);
      }
      return;
    }
    if (key === GPP_SECRET_PERSIST_KEY) {
      this.setPersistSecrets(str === "1");
      return;
    }
    localStorage.setItem(fullKey, str);
  },
  remove(key) {
    const fullKey = GPP_CFG_PREFIX + key;
    if (_gppIsSecretKey(key)) {
      _gppSecretMem.delete(key);
      _gppSessionRemove(fullKey);
    }
    localStorage.removeItem(fullKey);
  },
  /* Backend + Key + Modell in einem Rutsch — was jeder AI-Aufruf braucht.
     Beim eigenen OpenAI-kompatiblen Endpoint kommt die Basis-URL dazu. */
  target(backend) {
    const be = backend || this.get("ai:backend");
    const t = { backend: be, key: this.get("ai:key:" + be), model: this.get("ai:model:" + be) };
    if (be === "openai") t.baseUrl = (this.get("ai:base:openai") || "").replace(/\/+$/, "");
    return t;
  },
  /* true, wenn das Backend die OpenAI-Chat-Completions-Form spricht */
  isOpenAiStyle(backend) {
    const be = backend || this.get("ai:backend");
    return be === "openrouter" || be === "openai";
  },
  /* Endpunkt für Chat-Completions je Backend */
  chatUrl(backend) {
    const be = backend || this.get("ai:backend");
    if (be === "openrouter") return "https://openrouter.ai/api/v1/chat/completions";
    if (be === "openai") {
      const base = (this.get("ai:base:openai") || "").replace(/\/+$/, "");
      return base ? base + "/chat/completions" : "";
    }
    return "";
  },
  /* true, wenn für das aktive Backend ein Key hinterlegt ist */
  ready(backend) { return !!this.target(backend).key; },
  all() {
    const out = {};
    for (const k of Object.keys(localStorage)) {
      if (k.startsWith(GPP_CFG_PREFIX)) out[k.slice(GPP_CFG_PREFIX.length)] = localStorage.getItem(k);
    }
    return out;
  },
};

/* Wert für ein inline-onclick sicher machen: encodeURIComponent lässt
   ! ' ( ) * ~ unkodiert stehen — das Apostroph beendet den JS-String im
   Attribut, ein Name wie "Klaus' Laptop" bricht den Handler, ein präparierter
   Wert führt eigenen Code aus. Nach der zusätzlichen Kodierung des Apostrophs
   besteht das Ergebnis nur noch aus [A-Za-z0-9-_.!~*()%] und ist damit sowohl
   im einfach gequoteten JS-String als auch im doppelt gequoteten HTML-Attribut
   unkritisch. Gegenstück im Handler ist decodeURIComponent(). */
function gppAttrArg(value) {
  return encodeURIComponent(String(value == null ? "" : value)).replace(/'/g, "%27");
}

/* ---------- HTML- & Markdown-Sanitizer (XSS-Schutz) ----------
   Whitelist-Sanitizer für Modell- und Markdown-Ausgaben vor innerHTML.
   Entfernt <script>, <iframe>, <style>, <svg>, Event-Handler (on*) sowie
   unsichere URL-Schemas (javascript:, data:, vbscript:). */
function gppEscapeHtml(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

const _GPP_ALLOWED_TAGS = new Set([
  "P", "BR", "STRONG", "B", "EM", "I", "U", "S", "DEL", "CODE", "PRE",
  "BLOCKQUOTE", "UL", "OL", "LI", "H1", "H2", "H3", "H4", "H5", "H6",
  "HR", "TABLE", "THEAD", "TBODY", "TFOOT", "TR", "TH", "TD", "A",
  "SPAN", "DIV", "SUB", "SUP", "DL", "DT", "DD",
]);
const _GPP_DROP_SUBTREE_TAGS = new Set([
  "SCRIPT", "STYLE", "IFRAME", "OBJECT", "EMBED", "APPLET", "FORM",
  "INPUT", "BUTTON", "TEXTAREA", "SELECT", "META", "LINK", "BASE",
  "SVG", "MATH", "TEMPLATE", "NOSCRIPT", "IMG", "VIDEO", "AUDIO", "SOURCE",
]);
function _gppSafeHref(raw) {
  const cleaned = String(raw || "").replace(/[\u0000-\u001f\u007f\s]+/g, "").toLowerCase();
  if (!cleaned) return "";
  if (cleaned.startsWith("#") || cleaned.startsWith("http://") || cleaned.startsWith("https://") || cleaned.startsWith("mailto:")) {
    return String(raw).trim();
  }
  return "";
}
function gppSanitizeHtml(dirtyHtml) {
  const input = String(dirtyHtml == null ? "" : dirtyHtml);
  if (typeof DOMParser === "undefined") return gppEscapeHtml(input);
  const doc = new DOMParser().parseFromString(input, "text/html");
  const cleanNode = (node) => {
    for (let child = node.firstChild; child;) {
      const next = child.nextSibling;
      if (child.nodeType === 1) {
        const tag = child.tagName.toUpperCase();
        if (_GPP_DROP_SUBTREE_TAGS.has(tag)) {
          child.remove();
        } else if (!_GPP_ALLOWED_TAGS.has(tag)) {
          cleanNode(child);
          while (child.firstChild) node.insertBefore(child.firstChild, child);
          child.remove();
        } else {
          for (const attr of Array.from(child.attributes)) {
            const name = attr.name.toLowerCase();
            if (name.startsWith("on") || name === "style") {
              child.removeAttribute(attr.name);
              continue;
            }
            if (tag === "A" && name === "href") {
              const safe = _gppSafeHref(attr.value);
              if (safe) {
                child.setAttribute("href", safe);
                if (/^https?:\/\//i.test(safe)) {
                  child.setAttribute("target", "_blank");
                  child.setAttribute("rel", "noopener noreferrer");
                }
              } else {
                child.removeAttribute("href");
              }
            } else if (tag === "A" && name === "title") {
              // erlaubt
            } else if ((tag === "TH" || tag === "TD") && (name === "colspan" || name === "rowspan" || name === "align")) {
              if ((name === "colspan" || name === "rowspan") && !/^\d+$/.test(attr.value)) child.removeAttribute(attr.name);
            } else if ((tag === "CODE" || tag === "PRE") && name === "class") {
              if (!/^[a-zA-Z0-9 _-]+$/.test(attr.value)) child.removeAttribute(attr.name);
            } else {
              child.removeAttribute(attr.name);
            }
          }
          cleanNode(child);
        }
      } else if (child.nodeType === 8) {
        child.remove();
      }
      child = next;
    }
  };
  cleanNode(doc.body);
  return doc.body.innerHTML;
}

function gppRenderMarkdown(md) {
  const raw = String(md == null ? "" : md);
  if (typeof marked !== "undefined" && typeof marked.parse === "function") {
    return gppSanitizeHtml(marked.parse(raw));
  }
  return gppEscapeHtml(raw).replace(/\r?\n/g, "<br>");
}

/* Hängt den zentral gesetzten Unternehmenskontext an eine System-Instruktion
   oder — wo ein Werkzeug keine hat — an den Prompt selbst. config.html sagt zu,
   dass dieser Text in die KI-Aufrufe eingeht; eingelöst wird die Zusage hier,
   an der einen Backend-Weiche jedes Werkzeugs. Ohne gesetzten Kontext bleibt
   der Text unverändert — kein leerer Absatz, keine Änderung am Prompt-Hash. */
function gppWithContext(systemOrPrompt) {
  const ctx = (gppCfg.get("ai:context") || "").trim();
  const base = systemOrPrompt == null ? "" : String(systemOrPrompt);
  if (!ctx) return base;
  return (base ? base + "\n\n" : "") +
    "Berücksichtige zwingend folgenden Unternehmenskontext für deine Antwort:\n" + ctx;
}

/* ---------- Prompts: Selbstregistrierung ----------
   Die Default-Texte bleiben als Konstanten im jeweiligen Tool: dort stehen sie
   neben dem Code, der sie benutzt, und ändern sich mit ihm. Beim Start meldet
   das Tool sie an; config.html bearbeitet ausschließlich, was angemeldet ist,
   und kennt die Defaults dadurch immer im aktuellen Stand, statt eine zweite
   Kopie zu pflegen, die beim nächsten Prompt-Umbau still veraltet. */
function gppRegisterPrompts(toolId, prompts) {
  const reg = {
    tool: toolId,
    prompts: prompts.map(p => ({
      id: p.id,
      label: p.label,
      placeholders: p.placeholders || [],
      default: p.default,
    })),
  };
  gppWriteIfChanged("promptdefaults:" + toolId, reg);
  try {
    window.dispatchEvent(new CustomEvent("gpp:prompts-registered", { detail: { tool: toolId } }));
  } catch (e) { /* ignore */ }
  try {
    if (window.parent && window.parent !== window && String(location.search || "").includes("gpp_register_only=1")) {
      window.parent.postMessage({ _gppPromptsRegistered: toolId }, "*");
    }
  } catch (e) { /* ignore */ }
}
/* Nur bei tatsächlicher Änderung schreiben — jeder localStorage-Write feuert
   storage-Events in allen offenen Tabs und ließe sie grundlos neu rendern. */
function gppWriteIfChanged(subKey, obj) {
  const key = GPP_CFG_PREFIX + subKey;
  const json = JSON.stringify(obj);
  if (localStorage.getItem(key) !== json) localStorage.setItem(key, json);
}
/* aktiver Prompttext: Nutzerfassung, sonst der registrierte Default */
function gppPrompt(toolId, promptId, fallbackDefault) {
  const stored = localStorage.getItem(GPP_CFG_PREFIX + "prompt:" + toolId + ":" + promptId);
  if (stored !== null && stored.trim()) return stored;
  return fallbackDefault;
}

/* ---------- Atomares Release-Manifest & Quellen-Pins ----------
   Katalog, Mappings und kompatible Profile gehören zusammen: ein einzelnes
   Umpinnen von Profilen gegen einen fest verdrahteten Katalog kann Control-IDs,
   Parameter und Hashes auseinanderziehen. Deshalb liefert gppReleaseManifest
   standardmäßig ein atomares, zusammengehöriges Release-Paket; Einzel-Overrides
   über localStorage ("gpp:cfg:src:<id>") greifen nur im expliziten Experten-Modus
   ("gpp:cfg:src:expertMode" === "1"). */
const GPP_RELEASE_MANIFEST_NS = "https://github.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/ns/release-manifest";
const GPP_RELEASE_MANIFESTS = [
  {
    id: "release-5.8",
    label: "GS++ Release 5.8 (BSI SdT 6d4a2b8 · Tools 7f2b05a)",
    date: "2026-12-26",
    sdtCommit: "6d4a2b8b9cd9764ae8d7ddb94986758ed3cfaca5",
    toolsCommit: "7f2b05a01d280d0612e5d9145ed7c7ac212ef964",
    catalog: {
      commit: "6d4a2b8b9cd9764ae8d7ddb94986758ed3cfaca5",
      sha256: "ae9cdc7ff3aaeb000632148f19631281a60fb6f74c75a75806f8086d69c1f697",
      resourceUuid: "6ac44b3c-472f-50ec-9f9f-be5f03591af1",
      url: "https://raw.githubusercontent.com/BSI-Bund/Stand-der-Technik-Bibliothek/6d4a2b8b9cd9764ae8d7ddb94986758ed3cfaca5/control_layer/Grundschutz%2B%2B/Grundschutz%2B%2B-resolved_catalog.json",
    },
    bsiItgsMap: {
      /* BSI-Mapping ITGS → GS++ bleibt auf dc44ea4f: Stand 6d4a2b8b ist dort
         nur teilweise umgestellt (156/1169 Ziele _<uuid>, 67 veraltete Labels). */
      commit: "dc44ea4fb5815ef84b941a8b5bcc4eaf363daf35",
      sha256: "df7ea11261ace956a3ebb440f60928851a4815f5545775ac9b24e4d3d22f267f",
      url: "https://raw.githubusercontent.com/BSI-Bund/Stand-der-Technik-Bibliothek/dc44ea4fb5815ef84b941a8b5bcc4eaf363daf35/control_layer/Mappings/IT-GS2023-zu-GSpp/ITGS-to-GS%2B%2B-mapping_collection.json",
    },
    sources: {
      "c5-katalog": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/fd0e52731a8e521d55bc3f779d14f5ebc5ba7809/kataloge/c5-2026-oscal-catalog.json",
      "c3a-katalog": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/1880842a9bb07ce5d47cdda929aa31f713bc2cbf/kataloge/c3a_oscal_catalog.json",
      "methodik-profil": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/7f2b05a01d280d0612e5d9145ed7c7ac212ef964/Zielobjektkategorien/profile/process/methodik_process_profile.json",
      "methodik-profil-enhanced": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/7f2b05a01d280d0612e5d9145ed7c7ac212ef964/Zielobjektkategorien/profile/process/methodik_process_profile_enhanced.json",
      "ed23-anforderungen": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/7f2b05a01d280d0612e5d9145ed7c7ac212ef964/hilfsdateien/gpp_ed23_anforderungen.json",
      "enisa-nis2-katalog": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/8f53b428966873cfc3376009899ed680a1b8d792/kataloge/enisa-nis2-2024-2690-oscal-catalog.json",
      "iso27001-mapping": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/7f2b05a01d280d0612e5d9145ed7c7ac212ef964/hilfsdateien/gpp_iso27001_2022_mapping.json",
      "c5-mapping": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/7f2b05a01d280d0612e5d9145ed7c7ac212ef964/hilfsdateien/gpp_c5_2026_mapping.json",
      "enisa-nis2-mapping": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/7f2b05a01d280d0612e5d9145ed7c7ac212ef964/hilfsdateien/gpp_enisa_nis2_mapping.json",
    },
  },
  {
    id: "release-5.2",
    label: "GS++ Release 5.2 (BSI SdT dc44ea4 · Tools 84fcf68)",
    date: "2026-12-15",
    sdtCommit: "dc44ea4fb5815ef84b941a8b5bcc4eaf363daf35",
    toolsCommit: "84fcf68ca039580c2f988ff4c98b29e1c56a63ce",
    catalog: {
      commit: "dc44ea4fb5815ef84b941a8b5bcc4eaf363daf35",
      sha256: "9497c7a94207a2a1f3a20e00bcf72b95c062a8052c4f04a33dd5aaf79ac90d7a",
      resourceUuid: "1743f782-c978-51fd-acd0-81168bc1727f",
      url: "https://raw.githubusercontent.com/BSI-Bund/Stand-der-Technik-Bibliothek/dc44ea4fb5815ef84b941a8b5bcc4eaf363daf35/control_layer/Grundschutz%2B%2B/Grundschutz%2B%2B-resolved_catalog.json",
    },
    bsiItgsMap: {
      commit: "dc44ea4fb5815ef84b941a8b5bcc4eaf363daf35",
      sha256: "df7ea11261ace956a3ebb440f60928851a4815f5545775ac9b24e4d3d22f267f",
      url: "https://raw.githubusercontent.com/BSI-Bund/Stand-der-Technik-Bibliothek/dc44ea4fb5815ef84b941a8b5bcc4eaf363daf35/control_layer/Mappings/IT-GS2023-zu-GSpp/ITGS-to-GS%2B%2B-mapping_collection.json",
    },
    sources: {
      "c5-katalog": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/fd0e52731a8e521d55bc3f779d14f5ebc5ba7809/kataloge/c5-2026-oscal-catalog.json",
      "c3a-katalog": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/1880842a9bb07ce5d47cdda929aa31f713bc2cbf/kataloge/c3a_oscal_catalog.json",
      "methodik-profil": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/84fcf68ca039580c2f988ff4c98b29e1c56a63ce/Zielobjektkategorien/profile/process/methodik_process_profile.json",
      "methodik-profil-enhanced": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/84fcf68ca039580c2f988ff4c98b29e1c56a63ce/Zielobjektkategorien/profile/process/methodik_process_profile_enhanced.json",
      "ed23-anforderungen": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/1880842a9bb07ce5d47cdda929aa31f713bc2cbf/hilfsdateien/gpp_ed23_anforderungen.json",
      /* Multi-Standard-Mappings (gppMappings). Die Dateien entstehen erst mit dem Live-Lauf der
         Mapping-Pipeline; bis zum Umpinnen liefert dieser Commit 404 — gppMappings zeigt dann
         „Mapping-Datei noch nicht geladen / nicht vorhanden". */
      "enisa-nis2-katalog": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/8f53b428966873cfc3376009899ed680a1b8d792/kataloge/enisa-nis2-2024-2690-oscal-catalog.json",
      "iso27001-mapping": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/cc6ada4bef89f070aaa91d44cddf4be56beac81a/hilfsdateien/gpp_iso27001_2022_mapping.json",
      "c5-mapping": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/cc6ada4bef89f070aaa91d44cddf4be56beac81a/hilfsdateien/gpp_c5_2026_mapping.json",
      "enisa-nis2-mapping": "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/cc6ada4bef89f070aaa91d44cddf4be56beac81a/hilfsdateien/gpp_enisa_nis2_mapping.json",
    },
  },
];

const gppReleaseManifest = {
  NS: GPP_RELEASE_MANIFEST_NS,
  list() { return GPP_RELEASE_MANIFESTS.slice(); },
  activeId() {
    try {
      const id = localStorage.getItem(GPP_CFG_PREFIX + "release:manifest");
      if (id && GPP_RELEASE_MANIFESTS.some(m => m.id === id)) return id;
    } catch (e) { /* kein Storage */ }
    return GPP_RELEASE_MANIFESTS[0].id;
  },
  active() {
    const id = this.activeId();
    return GPP_RELEASE_MANIFESTS.find(m => m.id === id) || GPP_RELEASE_MANIFESTS[0];
  },
  setActive(id) {
    if (!GPP_RELEASE_MANIFESTS.some(m => m.id === id)) return false;
    try { localStorage.setItem(GPP_CFG_PREFIX + "release:manifest", id); } catch (e) {}
    return true;
  },
  expertOverridesEnabled() {
    try { return localStorage.getItem(GPP_CFG_PREFIX + "src:expertMode") === "1"; } catch (e) { return false; }
  },
  setExpertOverrides(enabled) {
    try { localStorage.setItem(GPP_CFG_PREFIX + "src:expertMode", enabled ? "1" : "0"); } catch (e) {}
  },
  individualOverrides() {
    const out = [];
    try {
      for (const k of Object.keys(localStorage)) {
        if (k.startsWith(GPP_CFG_PREFIX + "src:") && k !== GPP_CFG_PREFIX + "src:expertMode") {
          out.push({ id: k.slice((GPP_CFG_PREFIX + "src:").length), url: localStorage.getItem(k) });
        }
      }
    } catch (e) {}
    return out;
  },
  clearIndividualOverrides() {
    try {
      for (const k of Object.keys(localStorage)) {
        if (k.startsWith(GPP_CFG_PREFIX + "src:") && k !== GPP_CFG_PREFIX + "src:expertMode") {
          localStorage.removeItem(k);
        }
      }
    } catch (e) {}
  },
  backMatterProps() {
    const m = this.active();
    const overrides = this.expertOverridesEnabled() ? this.individualOverrides() : [];
    const props = [
      { name: "release-manifest-id", ns: GPP_RELEASE_MANIFEST_NS, value: m.id },
      { name: "sdt-commit", ns: GPP_RELEASE_MANIFEST_NS, value: m.sdtCommit },
      { name: "tools-commit", ns: GPP_RELEASE_MANIFEST_NS, value: m.toolsCommit },
    ];
    if (overrides.length) {
      props.push({ name: "expert-source-overrides", ns: GPP_RELEASE_MANIFEST_NS, value: overrides.map(o => o.id).sort().join(",") });
    }
    return props;
  },
};

/* ---------- Control-IDs vs. Labels (SdT-ID-Schema, Issue #69) ----------
   Bis SdT dc44ea4 war die Control-ID lesbar ("GC.1.1"); ab 6d4a2b8 ist sie
   "_<alt-identifier-UUID>" und die lesbare Kennung steht im Prop "label".
   Gruppen: alt id "GC.1" mit Label "1" (nur letztes Segment), neu id "_<uuid>"
   mit Label "GC.1". Statement-Part: alt "GC.1.1_stm", neu "_<uuid>_smt".
   Regel für alle Apps: anzeigen, sortieren, Praktik ableiten, KI-Prompts → Label;
   OSCAL-Referenzen (with-ids, control-id, by-id, href, param-id) → echte id.
   Die Helfer funktionieren mit beiden Schemata, damit ein Umpinnen reiner
   Pin-Wechsel bleibt. Alte Labels nie per Label auf neue Controls übersetzen
   (49 Controls wurden umnummeriert) — Index nur gegen den geladenen Katalog. */
function _gppPropValue(obj, name) {
  const p = ((obj && obj.props) || []).find(x => x && x.name === name && x.value != null && x.value !== "");
  return p ? String(p.value) : "";
}
/* Lesbare Kennung eines Controls (Prop "label", sonst id). */
function gppControlLabel(obj) {
  if (!obj) return "";
  return _gppPropValue(obj, "label") || String(obj.id || "");
}
/* Volle Gruppen-Kennung ("GC", "GC.1") für beide Schemata. */
function gppGroupLabel(group) {
  if (!group) return "";
  const id = String(group.id || "");
  const label = _gppPropValue(group, "label");
  if (!label) return id;
  if (!id || id.startsWith("_") || label === id || label.includes(".")) return label;
  return id; /* altes Schema: Untergruppe "GC.1" trägt nur Label "1" */
}
/* Praktik-Kürzel ("GC") aus Control/Gruppe oder einem Label-String. */
function gppPracticeOf(objOrLabel) {
  /* gppGroupLabel deckt auch Controls ab (altes Schema ohne Label → id, neues → Label). */
  const l = typeof objOrLabel === "string" ? objOrLabel : gppGroupLabel(objOrLabel);
  return String(l || "").split(".")[0];
}
/* Natürliche Sortierung von Labels: GC.1.2 < GC.1.10. */
function gppCompareLabels(a, b) {
  return String(a || "").localeCompare(String(b || ""), "de", { numeric: true, sensitivity: "base" });
}
/* Echte id des Statement-Parts (nie konstruieren — ein Control hat abweichende Part-ids). */
function gppStatementPartId(control) {
  if (!control) return "";
  const p = (control.parts || []).find(x => x && x.name === "statement");
  return (p && p.id) || `${control.id}_smt`;
}
/* Index über einen (aufgelösten) Katalog: id → Control, Label/alt-identifier/Part-id → id.
   resolve(ref) akzeptiert id, Label (auch "#GC.1.1"), alt-identifier oder Part-id;
   ids gewinnen vor Labels. */
function gppControlIndex(catalog) {
  const cat = catalog && catalog.catalog ? catalog.catalog : catalog;
  const byId = new Map(), labelToId = new Map(), labelLcToId = new Map(), altToId = new Map(), partToId = new Map();
  const groupById = new Map(), groupLabelToId = new Map(), parentOf = new Map();
  const addControl = (c, parent) => {
    if (!c || !c.id) return;
    byId.set(c.id, c);
    if (parent) parentOf.set(c.id, parent);
    const label = gppControlLabel(c);
    if (label && !labelToId.has(label)) labelToId.set(label, c.id);
    if (label && !labelLcToId.has(label.toLowerCase())) labelLcToId.set(label.toLowerCase(), c.id);
    const alt = _gppPropValue(c, "alt-identifier");
    if (alt) altToId.set(alt.replace(/^_/, ""), c.id);
    const walkParts = parts => (parts || []).forEach(p => { if (p && p.id) partToId.set(p.id, c.id); if (p) walkParts(p.parts); });
    walkParts(c.parts);
    (c.controls || []).forEach(sc => addControl(sc, parent));
  };
  const walkGroups = (groups, parent) => (groups || []).forEach(g => {
    if (!g) return;
    if (g.id) {
      groupById.set(g.id, g);
      const gl = gppGroupLabel(g);
      if (gl && !groupLabelToId.has(gl)) groupLabelToId.set(gl, g.id);
      if (parent) parentOf.set(g.id, parent);
    }
    (g.controls || []).forEach(c => addControl(c, g));
    walkGroups(g.groups, g);
  });
  if (cat) { walkGroups(cat.groups, null); (cat.controls || []).forEach(c => addControl(c, null)); }
  const resolveId = ref => {
    if (ref == null) return "";
    const r = String(ref).trim().replace(/^#/, "");
    if (!r) return "";
    if (byId.has(r)) return r;
    if (labelToId.has(r)) return labelToId.get(r);
    if (altToId.has(r.replace(/^_/, ""))) return altToId.get(r.replace(/^_/, ""));
    if (partToId.has(r)) return partToId.get(r);
    return labelLcToId.get(r.toLowerCase()) || "";
  };
  return {
    byId, labelToId, altToId, partToId, groupById, groupLabelToId,
    resolveId,
    resolve(ref) { const id = resolveId(ref); return id ? byId.get(id) || null : null; },
    /* Label zu einer Referenz; unbekannte Referenzen bleiben unverändert. */
    label(ref) {
      const id = resolveId(ref);
      if (id) return gppControlLabel(byId.get(id));
      const r = String(ref == null ? "" : ref).replace(/^#/, "");
      return groupById.has(r) ? gppGroupLabel(groupById.get(r)) : r;
    },
    group(ref) {
      const r = String(ref == null ? "" : ref).replace(/^#/, "");
      return groupById.get(r) || groupById.get(groupLabelToId.get(r)) || null;
    },
    parent(id) { return parentOf.get(id) || null; },
    controls() { return [...byId.values()]; },
  };
}

function gppSource(sourceId, pinnedDefaultUrl) {
  if (gppReleaseManifest.expertOverridesEnabled()) {
    try {
      const override = localStorage.getItem(GPP_CFG_PREFIX + "src:" + sourceId);
      if (override) return override;
    } catch (e) {}
  }
  const m = gppReleaseManifest.active();
  if (m && m.sources && m.sources[sourceId]) return m.sources[sourceId];
  return pinnedDefaultUrl;
}
/* meldet eine Quelle für die Übersicht in config.html an */
function gppRegisterSources(toolId, sources) {
  gppWriteIfChanged("srcdefaults:" + toolId, {
    tool: toolId,
    /* fixed: Quelle ist zusätzlich inhaltsgepinnt (SHA-256 im Tool) —
       config.html zeigt sie an, bietet aber kein Umpinnen an. */
    sources: sources.map(s => ({ id: s.id, label: s.label, repo: s.repo, path: s.path, default: s.default, fixed: !!s.fixed })),
  });
}
/* Ein Pin ist genau ein 40-stelliger Commit-SHA — sonst nichts. Branchnamen
   (main, develop, feature/x) sind offensichtlich beweglich, Tags aber ebenso:
   ein Tag lässt sich verschieben, ohne dass die URL sich ändert. Wer hier
   großzügig ist, meldet "gepinnt" für Quellen, die sich morgen still ändern —
   das ist schlimmer als gar keine Anzeige (Handbuch 3.13/3.14, Grundregel 8). */
const GPP_COMMIT_RE = /^[0-9a-f]{40}$/i;

/* raw.githubusercontent.com/<owner>/<repo>/<ref>/<pfad> zerlegen.
   <ref> ist entweder ein Commit/Tag-Segment ODER die dreiteilige Form
   refs/heads/<branch> — wer das übersieht und stumpf ersetzt, baut aus
   .../refs/heads/main/a.json ein kaputtes .../<sha>/heads/main/a.json. */
function gppParseRawUrl(url) {
  const m = String(url || "").match(
    /^https:\/\/raw\.githubusercontent\.com\/([^/]+)\/([^/]+)\/(refs\/(?:heads|tags)\/[^/]+|[^/]+)\/(.+)$/
  );
  return m ? { owner: m[1], repo: m[2], ref: m[3], path: m[4] } : null;
}
/* github.com/<owner>/<repo>/(blob|raw)/<ref>/<pfad> — die Browser-Form derselben Datei */
function gppParseBlobUrl(url) {
  const m = String(url || "").match(
    /^https?:\/\/(?:www\.)?github\.com\/([^/]+)\/([^/]+)\/(?:blob|raw)\/(refs\/(?:heads|tags)\/[^/]+|[^/]+)\/(.+)$/
  );
  return m ? { owner: m[1], repo: m[2], ref: m[3], path: m[4] } : null;
}
/* Meldet true, wenn die URL nachweislich auf einen beweglichen Ref zeigt.
   Bei GitHub-URLs ist das entscheidbar: alles außer einem Commit-SHA ist
   beweglich. Bei fremden Hosts ist es das nicht — dort werden nur die
   eindeutigen Ref-Namen im Pfad gemeldet, damit die Regel keine Fehlalarme
   über Quellen produziert, deren Versionierung wir nicht kennen. */
function gppIsUnpinned(url) {
  const p = gppParseRawUrl(url) || gppParseBlobUrl(url);
  if (p) return !GPP_COMMIT_RE.test(p.ref);
  return /\/(refs\/(?:heads|tags)\/[^/]+|main|master|develop|latest|HEAD)\//.test(String(url || ""));
}
/* Commit-SHA der URL, oder null wenn sie auf einen beweglichen Ref zeigt */
function gppCommitOf(url) {
  const p = gppParseRawUrl(url) || gppParseBlobUrl(url);
  return p && GPP_COMMIT_RE.test(p.ref) ? p.ref : null;
}
/* URL auf einen Commit umschreiben — baut den Pfad neu auf statt zu ersetzen.
   Die Host-Form bleibt erhalten: raw bleibt raw, blob bleibt blob. */
function gppRepinUrl(url, sha) {
  if (!sha) return url;
  const raw = gppParseRawUrl(url);
  if (raw) return `https://raw.githubusercontent.com/${raw.owner}/${raw.repo}/${sha}/${raw.path}`;
  const blob = gppParseBlobUrl(url);
  if (blob) return `https://github.com/${blob.owner}/${blob.repo}/blob/${sha}/${blob.path}`;
  return url;
}

/* ---------- Verzeichnisse aus GitHub auflisten ----------
   Die contents-API braucht eine Anfrage JE Verzeichnis. Mehrere Werkzeuge
   listeten damit beim Start vier bis fünf Verzeichnisse — bei 60 Anfragen pro
   Stunde ohne Anmeldung war das Limit nach wenigen Seitenaufrufen erschöpft
   (HTTP 403). Ein trees-Aufruf mit ?recursive=1 liefert stattdessen den ganzen
   Baum eines Repos auf einmal; er wird 24 h gehalten und bei erschöpftem Limit
   auch abgelaufen weiterverwendet. Gelistet wird gegen einen festen Commit,
   die erzeugten Roh-URLs sind damit gepinnt (Grundregel 8). */
const GPP_TREE_TTL = 24 * 60 * 60 * 1000;

async function gppRepoTree(owner, repo, ref) {
  const key = GPP_CFG_PREFIX + `tree:${owner}/${repo}@${ref}`;
  let cached = null;
  try { cached = JSON.parse(localStorage.getItem(key) || "null"); } catch (e) { /* kaputt */ }
  if (cached && Array.isArray(cached.paths) && Date.now() - cached.ts < GPP_TREE_TTL) {
    return { paths: cached.paths, from: "Cache" };
  }
  try {
    /* Die Anmeldung im Browser hilft hier NICHT: api.github.com wertet keine
       Session-Cookies aus. Nur ein Token im Authorization-Header hebt das
       Limit (60 → 5000 Anfragen/Stunde); optional in config.html hinterlegbar. */
    const token = gppCfg.get("gh:token");
    const r = await fetch(`https://api.github.com/repos/${owner}/${repo}/git/trees/${ref}?recursive=1`,
      token ? { headers: { Authorization: "Bearer " + token } } : undefined);
    if (!r.ok) {
      throw new Error(r.status === 403
        ? (token ? "GitHub lehnt den hinterlegten Token ab oder das Limit ist erschöpft"
                 : "GitHub-Limit erreicht (60 Anfragen/Stunde ohne Anmeldung) — in config.html lässt sich ein Token hinterlegen")
        : `HTTP ${r.status}`);
    }
    const json = await r.json();
    const paths = (json.tree || []).filter(e => e.type === "blob").map(e => e.path);
    try { localStorage.setItem(key, JSON.stringify({ ts: Date.now(), paths })); } catch (e) { /* Quota */ }
    return { paths, from: "GitHub" };
  } catch (e) {
    if (cached && Array.isArray(cached.paths)) {
      return { paths: cached.paths, from: `abgelaufener Cache — ${e.message}`, stale: true };
    }
    throw e;
  }
}

/* Listet Dateien eines Verzeichnisses. `dir` ohne führenden Schrägstrich,
   `ext` optional (z. B. ".json"). Liefert [{name, path, url}] mit gepinnter URL. */
async function gppRepoList({ owner, repo, ref, dir, ext = "", recursive = false }) {
  const { paths, from, stale } = await gppRepoTree(owner, repo, ref);
  const prefix = dir.replace(/^\/+|\/+$/g, "") + "/";
  const files = paths.filter(p => {
    if (!p.startsWith(prefix)) return false;
    if (ext && !p.endsWith(ext)) return false;
    return recursive || !p.slice(prefix.length).includes("/");
  }).map(p => ({
    name: p.slice(p.lastIndexOf("/") + 1),
    path: p,
    url: `https://raw.githubusercontent.com/${owner}/${repo}/${ref}/${p}`,
  }));
  return { files, from, stale };
}

/* ---------- Artefaktspeicher (IndexedDB) ---------- */
const GPP_DB_NAME = "gpp-artefacts";
const GPP_DB_STORE = "artefacts";
const GPP_DB_VERSION = 1;
/* Reihenfolge = Workflow-Stufen aus index.html */
const GPP_STAGES = ["explore", "author", "model", "implement", "assess", "remediate", "validate"];
const GPP_KINDS = ["catalog", "profile", "ssp", "ap", "ar", "poam", "analysis", "workspace", "report"];

function gppDb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(GPP_DB_NAME, GPP_DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(GPP_DB_STORE)) {
        const os = db.createObjectStore(GPP_DB_STORE, { keyPath: "id" });
        os.createIndex("stage", "stage", { unique: false });
        os.createIndex("kind", "kind", { unique: false });
        os.createIndex("updatedAt", "updatedAt", { unique: false });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}
/* Eine Operation je Transaktion. Bewusst ohne await INNERHALB der Transaktion:
   eine IDB-Transaktion schließt sich selbst, sobald der Microtask-Queue leer
   läuft — ein dazwischengeschobenes await lässt sie stillschweigend abbrechen. */
async function gppTx(mode, fn) {
  const db = await gppDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(GPP_DB_STORE, mode);
    const store = tx.objectStore(GPP_DB_STORE);
    let result;
    let req;
    try { req = fn(store); } catch (e) { db.close(); reject(e); return; }
    if (req && typeof req === "object" && "onsuccess" in req) {
      req.onsuccess = () => { result = req.result; };
    }
    tx.oncomplete = () => { db.close(); resolve(result); };
    tx.onerror = () => { db.close(); reject(tx.error); };
    tx.onabort = () => { db.close(); reject(tx.error); };
  });
}
/* Nimmt Text oder fertige Bytes. Text wird als UTF-8 kodiert — dieselbe
   Kodierung, mit der die Datei später ausgeliefert wird. */
async function gppSha256(textOrBytes) {
  const buf = typeof textOrBytes === "string" ? new TextEncoder().encode(textOrBytes) : textOrBytes;
  const d = await crypto.subtle.digest("SHA-256", buf);
  return Array.from(new Uint8Array(d)).map(b => b.toString(16).padStart(2, "0")).join("");
}

/* Ein "Set" ist ein zusammengehöriger Arbeitsstand (Profil + SSP + AP/AR + POA&M …).
   Alle Tools arbeiten immer auf dem AKTIVEN Set; index.html verwaltet die Sets
   (anlegen, wechseln, hoch-/herunterladen). Alt-Datensätze ohne set-Feld
   gehören zum Set "standard". */
const GPP_DEFAULT_SET = "standard";
function gppSetOf(rec) { return (rec && rec.set) || GPP_DEFAULT_SET; }

/* Von diesen Sorten trägt ein Set genau EIN Exemplar: ein Arbeitsstand hat
   einen SSP, eine Prüfung und eine Maßnahmenliste. Wird ein neues abgelegt,
   ersetzt es das vorherige — sonst wüsste kein Werkzeug, welches gilt.
   Kataloge, Profile und Berichte dürfen dagegen mehrfach vorkommen. */
const GPP_SINGLETON_KINDS = new Set(["ssp", "ap", "ar", "poam"]);

const gppArtefacts = {
  activeSet() {
    return (localStorage.getItem(GPP_CFG_PREFIX + "artefacts:set") || GPP_DEFAULT_SET).trim() || GPP_DEFAULT_SET;
  },
  setActiveSet(name) {
    const n = String(name || GPP_DEFAULT_SET).trim() || GPP_DEFAULT_SET;
    localStorage.setItem(GPP_CFG_PREFIX + "artefacts:set", n);
    window.dispatchEvent(new CustomEvent("gpp:artefacts-changed", { detail: { setChanged: n } }));
    try { localStorage.setItem(GPP_CFG_PREFIX + "artefacts:touch", new Date().toISOString()); } catch (e) { /* Quota egal */ }
    try { gppRemote.onSetChanged(n); } catch (e) { /* Sync bricht Lokales nie */ }
    return n;
  },
  /* Legt ein Artefakt ab. `data` ist das fertige OSCAL-Objekt (oder ein
     beliebiges JSON-fähiges Objekt bei kind "workspace"/"analysis").
     Gleiche id ⇒ Update statt Dublette; ohne id wird über set+tool+filename
     zusammengeführt, damit wiederholte Exporte nicht den Speicher fluten. */
  async save({ id, stage, kind, title, filename, tool, data, meta, set }) {
    /* Dieselbe Serialisierung wie beim Export (index.html: stringify(…, null, 2)) —
       sonst passen sha256/size im Manifest nicht zu den ausgelieferten Dateien.
       Gezählt und gehasht wird über die UTF-8-Bytes, nicht über JS-Zeichen:
       jedes ä, ö, ü und — zählt sonst als eins statt als zwei bzw. drei Bytes,
       und die Größe im Manifest passt nicht zur Datei auf der Platte. */
    const json = JSON.stringify(data, null, 2);
    const bytes = new TextEncoder().encode(json);
    const now = new Date().toISOString();
    const st = (set || this.activeSet()).trim() || GPP_DEFAULT_SET;
    let key = id || `${st}:${tool}:${filename}`;
    let existing = await this.get(key);
    if (!existing && !id) {
      // Datensätze aus der Zeit vor den Sets tragen die id tool:filename
      const legacy = await this.get(`${tool}:${filename}`);
      if (legacy && gppSetOf(legacy) === st) { key = legacy.id; existing = legacy; }
    }
    const normalizedData = json !== undefined ? JSON.parse(json) : data;
    const rec = {
      id: key,
      set: st,
      stage: stage || "model",
      kind: kind || "ssp",
      title: title || filename || key,
      filename: filename || `${key}.json`,
      tool: tool || "unknown",
      createdAt: existing ? existing.createdAt : now,
      updatedAt: now,
      size: bytes.length,
      sha256: await gppSha256(bytes),
      meta: meta || {},
      data: normalizedData,
    };
    /* Inhaltlich unverändert → echtes No-op: kein Schreiben, kein DB-Push und
       keine Sperre nötig. Spart bei großen Dokumenten (SSP-Workspace ~400 kB)
       das wiederholte Ablegen desselben Blobs bei jedem Autosave und lässt einen
       Leser einen unveränderten „Speichervorgang" auslösen, ohne dass es wirft.
       Verglichen wird der Inhalt (sha256) samt der beschreibenden Felder — eine
       reine Titel-/Meta-Änderung geht weiterhin durch. */
    if (existing && existing.sha256 === rec.sha256 && existing.title === rec.title &&
        existing.stage === rec.stage && existing.kind === rec.kind &&
        existing.filename === rec.filename &&
        JSON.stringify(existing.meta || {}) === JSON.stringify(rec.meta || {})) {
      return existing;
    }
    /* Ab hier ändert sich wirklich etwas: In der Zusammenarbeit ist die Sperre
       Schreibvoraussetzung — wirft, wenn sie fehlt. Ohne DB/Anmeldung und bei
       Netzausfall kein Eingriff. */
    if (typeof gppRemote !== "undefined") await gppRemote.requireLock(st);
    await gppTx("readwrite", store => store.put(rec));
    /* Einzelstück-Sorten: ältere Exemplare derselben Sorte im Set weichen. */
    if (GPP_SINGLETON_KINDS.has(rec.kind)) {
      const stale = (await this.all(st)).filter(r => r.kind === rec.kind && r.id !== rec.id);
      for (const r of stale) await gppTx("readwrite", store => store.delete(r.id));
    }
    window.dispatchEvent(new CustomEvent("gpp:artefacts-changed", { detail: { id: rec.id, set: st } }));
    try { localStorage.setItem(GPP_CFG_PREFIX + "artefacts:touch", now); } catch (e) { /* Quota egal */ }
    /* DB-Push NACH dem lokalen Erfolg anstoßen, nie davor (Leitprinzip:
       IndexedDB ist die Wahrheit, die Datenbank ein Ziel, kein Nadelöhr).
       existing.sha256 ist der Stand, den der Server zuletzt gesehen haben
       kann — er dient drüben als Konfliktprüfung. */
    try { gppRemote.onLocalSave(rec, existing ? existing.sha256 : null); } catch (e) { /* Sync bricht Lokales nie */ }
    return rec;
  },
  async get(id) {
    return (await gppTx("readonly", store => store.get(id))) || null;
  },
  /* Liste ohne die schweren data-Felder — für Dashboards.
     Ohne Argument: nur das aktive Set; "*" = alle Sets. */
  async list(set) {
    const want = set === undefined ? this.activeSet() : set;
    const all = (await gppTx("readonly", store => store.getAll())) || [];
    return all
      .filter(r => want === "*" || gppSetOf(r) === want)
      .map(({ data, ...rest }) => ({ ...rest, set: gppSetOf(rest) }))
      .sort((a, b) => (b.updatedAt || "").localeCompare(a.updatedAt || ""));
  },
  async all(set) {
    const want = set === undefined ? this.activeSet() : set;
    const all = (await gppTx("readonly", store => store.getAll())) || [];
    return all.filter(r => want === "*" || gppSetOf(r) === want);
  },
  /* Neuestes Artefakt einer Sorte im aktiven Set — für die Tool-Übergabe
     (Generator erzeugt SSP, der Editor bietet ihn automatisch an).
     `tool` grenzt zusätzlich auf den Erzeuger ein: kind "workspace" schreiben
     MEHRERE Werkzeuge — wer nur nach der Sorte fragt, bekommt sonst beim
     Hin- und Herspringen den Arbeitsstand des jeweils anderen Werkzeugs
     (und verwirft dann fälschlich den eigenen). */
  async latest(kind, set, tool) {
    const rows = await this.list(set);
    const hit = rows.find(r => r.kind === kind && (!tool || r.tool === tool));
    return hit ? await this.get(hit.id) : null;
  },
  /* Übersicht aller Sets mit Bestand */
  async sets() {
    const all = (await gppTx("readonly", store => store.getAll())) || [];
    const by = new Map();
    for (const r of all) {
      const s = gppSetOf(r);
      const e = by.get(s) || { name: s, count: 0, bytes: 0, updatedAt: "" };
      e.count++; e.bytes += r.size || 0;
      if ((r.updatedAt || "") > e.updatedAt) e.updatedAt = r.updatedAt;
      by.set(s, e);
    }
    return [...by.values()].sort((a, b) => a.name.localeCompare(b.name));
  },
  async remove(id) {
    const rec = await this.get(id);
    if (rec && typeof gppRemote !== "undefined") await gppRemote.requireLock(gppSetOf(rec));
    await gppTx("readwrite", store => store.delete(id));
    window.dispatchEvent(new CustomEvent("gpp:artefacts-changed", { detail: { id, removed: true } }));
    try { gppRemote.onLocalRemove(id, rec ? rec.sha256 : null, rec ? rec.title : ""); } catch (e) { /* Sync bricht Lokales nie */ }
  },
  async removeSet(name) {
    if (typeof gppRemote !== "undefined") await gppRemote.requireSetDeletion(name);
    const doomed = (await this.all("*")).filter(r => gppSetOf(r) === name);
    for (const r of doomed) await gppTx("readwrite", store => store.delete(r.id));
    window.dispatchEvent(new CustomEvent("gpp:artefacts-changed", { detail: { setRemoved: name } }));
    try { localStorage.setItem(GPP_CFG_PREFIX + "artefacts:touch", new Date().toISOString()); } catch (e) { /* Quota egal */ }
    try { gppRemote.onLocalRemoveSet(name); } catch (e) { /* Sync bricht Lokales nie */ }
    return doomed.length;
  },
  async clear() {
    await gppTx("readwrite", store => store.clear());
    window.dispatchEvent(new CustomEvent("gpp:artefacts-changed", { detail: { cleared: true } }));
  },
};

/* ---------- Gemeinsame Datenbank: gppRemote (Phase 2 des DB-Plans) ----------
   Optionale Synchronisierung mit einer PostgREST+GoTrue-Instanz (Supabase-Stack,
   self-hosted oder gehostet — derselbe Code). Ohne gesetzte db:url ist dieses
   Modul vollständig inert; die Sammlung verhält sich wie bisher.

   Leitprinzip: IndexedDB bleibt die Wahrheit für den laufenden Vorgang, die
   Datenbank ist ein Ziel, kein Nadelöhr. save() liefert lokal zurück, der Push
   hängt daran; scheitert er, wandert er in die Outbox (IndexedDB gpp-remote)
   und wird bei nächster Gelegenheit erneut versucht.

   SERVER-KONTRAKT (gegen die Testinstanz vom 2026-08-09 verifiziert):
     POST {url}/auth/v1/token?grant_type=password       {email, password}
     POST {url}/auth/v1/token?grant_type=refresh_token  {refresh_token}
     POST {url}/auth/v1/logout
     GET  {url}/auth/v1/authorize?provider=…&redirect_to=…   (Pfad B, OIDC)
       → Token-Claims: sub, email, exp (≤ 1 h); org und gpp_role als eigene
         Claims ODER in app_metadata — user() liest beide Stellen.
     Tabelle {url}/rest/v1/artefacts — Spalten: id (PK), set_name, stage,
       kind, title, filename, tool, created_at, updated_at, size, sha256,
       meta, data; org und updated_by setzt der Server aus dem JWT.
       RBAC macht die RLS-Policy, nicht der Client.
       Schreiben ist Compare-and-Swap über den Zeilenfilter:
         PATCH ?id=eq.…&sha256=eq.{prev}  + Prefer: return=representation
           → []  heißt: Zeile fehlt ODER trägt einen anderen sha256.
         Dann GET ?id=eq.…: Zeile da → Konflikt (fremde Änderung);
         Zeile fehlt → POST (neue Zeile); 409/23505 dabei = Einfüge-Rennen,
         wird beim nächsten flush als Konflikt gemeldet.
       Einzelstück-Sorten (GPP_SINGLETON_KINDS) räumt der Client nach
       erfolgreichem Push per DELETE …&kind=eq.…&id=neq.… nach — eine
       serverseitige artefact_save()-Funktion, die Schreiben und Räumen in
       einer Transaktion erledigt, bleibt das Phase-1-Soll; sobald sie
       existiert, wandert _push() dorthin.
     POST {url}/rest/v1/rpc/acquire_set_lock {p_set_name, p_holder_name}
       → [Zeile] | [] (leer: jemand anderes hält die Sperre);
       erneuter Aufruf = Heartbeat.
     DELETE {url}/rest/v1/set_locks?set_name=eq.…   (Freigabe; RLS: nur
       Halter oder admin)
     POST {url}/rest/v1/rpc/whoami {} → {user_id, email, org, gpp_role,
       set_roles} — wirksame Rechte aus der DB (memberships/set_permissions),
       NICHT aus den Token-Claims: Admin-Änderungen greifen sofort, Claims
       hängen bis zu 1 h nach. Die UI richtet sich danach; durchgesetzt wird
       ohnehin serverseitig (RLS).
     Benutzerverwaltung (nur Rolle admin, config.html):
       POST rpc/admin_list_users {} · rpc/admin_create_user {p_email,
       p_password, p_gpp_role} · rpc/admin_delete_user {p_user_id} ·
       rpc/admin_set_role {p_user_id, p_gpp_role} · rpc/admin_set_set_role
       {p_user_id, p_set_name, p_gpp_role} · rpc/admin_clear_set_role
       {p_user_id, p_set_name}
   Alle REST-Aufrufe mit apikey: {anon-key} und Authorization: Bearer {jwt}.

   NICHT synchronisiert: gpp:cfg:* — insbesondere ai:key:* und gh:token
   verlassen den Browser nicht. Vom Sitzungszustand liegt nur das Refresh-Token
   im localStorage; das kurzlebige Access-Token lebt im Speicher des Tabs. */
const GPP_REMOTE_DB = "gpp-remote";
const GPP_REMOTE_STORE = "outbox";
/* Papierkorb für spiegel-gelöschte Artefakte: Wenn der Abgleich eine fremde
   Löschung nachvollzieht, kann er den LETZTEN existierenden Stand eines
   Dokuments treffen — der Browser, der ihn hält, wurde nie gefragt. Deshalb
   wird nicht vernichtet, sondern verschoben; gppRemoteTrash.list()/restore()
   holen es zurück. Der eigene, bewusste Löschvorgang (removeSet mit
   Rückfrage) läuft NICHT über den Papierkorb. */
const GPP_REMOTE_TRASH = "trash";

function gppRemoteDbOpen() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(GPP_REMOTE_DB, 2);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains(GPP_REMOTE_STORE)) {
        req.result.createObjectStore(GPP_REMOTE_STORE, { keyPath: "key" });
      }
      if (!req.result.objectStoreNames.contains(GPP_REMOTE_TRASH)) {
        req.result.createObjectStore(GPP_REMOTE_TRASH, { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}
/* Gleiches Muster wie gppTx: eine Operation je Transaktion, kein await darin. */
async function gppRemoteTx(mode, fn, storeName = GPP_REMOTE_STORE) {
  const db = await gppRemoteDbOpen();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, mode);
    let result;
    let req;
    try { req = fn(tx.objectStore(storeName)); } catch (e) { db.close(); reject(e); return; }
    if (req && typeof req === "object" && "onsuccess" in req) {
      req.onsuccess = () => { result = req.result; };
    }
    tx.oncomplete = () => { db.close(); resolve(result); };
    tx.onerror = () => { db.close(); reject(tx.error); };
    tx.onabort = () => { db.close(); reject(tx.error); };
  });
}

/* Zugriff auf den Papierkorb — bewusst klein: auflisten, wiederherstellen
   (zurück in den Artefaktbestand UND als Push in die Datenbank, sofern
   angemeldet), leeren. */
const gppRemoteTrash = {
  async list() { return (await gppRemoteTx("readonly", s => s.getAll(), GPP_REMOTE_TRASH)) || []; },
  async restore(id) {
    const entry = await gppRemoteTx("readonly", s => s.get(id), GPP_REMOTE_TRASH);
    if (!entry) return null;
    const { trashedAt, ...rec } = entry;
    await gppTx("readwrite", store => store.put(rec));
    await gppRemoteTx("readwrite", s => s.delete(id), GPP_REMOTE_TRASH);
    window.dispatchEvent(new CustomEvent("gpp:artefacts-changed", { detail: { id: rec.id, restored: true } }));
    try { gppRemote.onLocalSave(rec, null); } catch (e) { /* Push folgt beim nächsten Anlass */ }
    return rec;
  },
  async clear() { await gppRemoteTx("readwrite", s => s.clear(), GPP_REMOTE_TRASH); },
};

const gppRemote = {
  _access: null,          // Access-Token: nur im Speicher dieses Tabs
  _exp: 0,
  _flushing: false,
  _debounceTimer: null,
  _lastSync: "",
  _lastError: "",
  _refreshKey: GPP_CFG_PREFIX + "db:refresh",

  url() { return (gppCfg.get("db:url") || "").trim().replace(/\/+$/, ""); },
  anonKey() { return (gppCfg.get("db:anonkey") || "").trim(); },
  enabled() { return !!this.url(); },
  refreshToken() { return localStorage.getItem(this._refreshKey) || ""; },
  loggedIn() { return !!this._access || !!this.refreshToken(); },

  claims() {
    if (!this._access) return null;
    try {
      const b64 = this._access.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
      return JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(b64), c => c.charCodeAt(0))));
    } catch (e) { return null; }
  },
  /* org und gpp_role stehen bei Pfad B als eigene Claims im Token, bei
     GoTrue-Konten (Pfad A) je nach Hook-Konfiguration in app_metadata —
     beide Stellen lesen, damit der Rest des Codes es nie wissen muss. */
  user() {
    const c = this.claims();
    if (!c) return null;
    const app = c.app_metadata || {};
    return { email: c.email || "", org: c.org || app.org || "", role: c.gpp_role || app.gpp_role || "", exp: c.exp || 0 };
  },

  _setSession(json) {
    this._access = json.access_token || null;
    const c = this.claims();
    this._exp = c && c.exp ? c.exp * 1000 : Date.now() + (json.expires_in || 3600) * 1000;
    if (json.refresh_token) {
      try { localStorage.setItem(this._refreshKey, json.refresh_token); } catch (e) { /* Quota */ }
    }
    this._emit();
  },
  _clearSession() {
    this._access = null;
    this._exp = 0;
    localStorage.removeItem(this._refreshKey);
    this._emit();
  },

  async _auth(pathAndQuery, body) {
    const r = await fetch(this.url() + "/auth/v1/" + pathAndQuery, {
      method: "POST",
      headers: { "Content-Type": "application/json", apikey: this.anonKey() },
      body: JSON.stringify(body),
    });
    const json = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(json.error_description || json.msg || json.message || "HTTP " + r.status);
    return json;
  },
  async login(email, password) {
    const json = await this._auth("token?grant_type=password", { email, password });
    this._setSession(json);
    gppCfg.set("db:email", email);
    this.flushSoon(500);
    /* Frisch angemeldet: alle zugänglichen Sets holen, damit geteilte Stände
       sofort auftauchen und nicht erst nach manuellem Setwechsel. */
    this.pullAll().catch(() => {});
    return this.user();
  },
  async refresh() {
    /* Immer frisch aus dem localStorage lesen: GoTrue ROTIERT Refresh-Tokens,
       und ein anderer Tab kann inzwischen rotiert haben. Gleichzeitige
       Refreshes zweier Tabs deckt die Reuse-Toleranz von GoTrue ab. */
    const rt = this.refreshToken();
    if (!rt) throw new Error("keine Sitzung");
    try {
      this._setSession(await this._auth("token?grant_type=refresh_token", { refresh_token: rt }));
    } catch (e) {
      /* Abgelehnter Refresh = Sitzung beendet (abgelaufen, widerrufen).
         Aufräumen statt endlos mit demselben Token wiederholen. */
      this._clearSession();
      throw e;
    }
  },
  async token() {
    if (this._access && Date.now() < this._exp - 60000) return this._access;
    await this.refresh();
    return this._access;
  },
  async logout() {
    try {
      if (this._access) {
        await fetch(this.url() + "/auth/v1/logout", {
          method: "POST",
          headers: { Authorization: "Bearer " + this._access, apikey: this.anonKey() },
        });
      }
    } catch (e) { /* lokal ist die Sitzung gleich ohnehin weg */ }
    this._clearSession();
  },
  /* Pfad B: GoTrue führt den OIDC-Tanz serverseitig; der Browser wird nur
     umgeleitet. Genau deshalb bauen wir Authorization Code + PKCE nicht selbst
     (fehleranfälligste Stelle des Vorhabens, siehe Plan Abschnitt 3). */
  oidcStart() {
    const provider = gppCfg.get("db:auth:provider") || "keycloak";
    const back = location.origin + location.pathname;
    location.href = this.url() + "/auth/v1/authorize?provider=" + encodeURIComponent(provider) +
      "&redirect_to=" + encodeURIComponent(back);
  },
  /* Rückkehr aus Pfad B: Tokens stehen im URL-Fragment. Das Fragment verlässt
     den Browser nie — aber es gehört auch nicht in Verlauf oder Lesezeichen,
     deshalb sofort aus der Adresszeile entfernen. */
  oidcComplete() {
    if (!location.hash.includes("access_token=")) return false;
    const p = new URLSearchParams(location.hash.slice(1));
    if (!p.get("access_token")) return false;
    this._setSession({
      access_token: p.get("access_token"),
      refresh_token: p.get("refresh_token") || "",
      expires_in: parseInt(p.get("expires_in") || "3600", 10),
    });
    history.replaceState(null, "", location.pathname + location.search);
    this.flushSoon(500);
    this.pullAll().catch(() => {});
    return true;
  },

  /* REST-Aufruf mit Auth, Timeout und einmaligem Retry nach 401 (Token kann
     zwischen Prüfung und Ankunft am Server ablaufen — die Claims sagen ≤ 1 h). */
  async api(path, { method = "GET", body, headers = {}, retried = false } = {}) {
    const tok = await this.token();
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 20000);
    let r;
    try {
      r = await fetch(this.url() + "/rest/v1/" + path, {
        method,
        headers: { apikey: this.anonKey(), Authorization: "Bearer " + tok, "Content-Type": "application/json", ...headers },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: ctrl.signal,
      });
    } finally { clearTimeout(timer); }
    if (r.status === 401 && !retried) {
      await this.refresh();
      return this.api(path, { method, body, headers, retried: true });
    }
    if (!r.ok) {
      const json = await r.json().catch(() => ({}));
      const err = new Error(json.message || json.hint || "HTTP " + r.status);
      err.status = r.status;   // 401/403 = Rechte (bleibt am Eintrag), sonst Transport
      throw err;
    }
    if (r.status === 204) return null;
    const text = await r.text();
    return text ? JSON.parse(text) : null;
  },

  /* ---- Outbox ---- */
  async _outboxAll() { return (await gppRemoteTx("readonly", s => s.getAll())) || []; },
  async _outboxGet(key) { return (await gppRemoteTx("readonly", s => s.get(key))) || null; },
  async _outboxPut(e) { await gppRemoteTx("readwrite", s => s.put(e)); },
  async _outboxDel(key) { await gppRemoteTx("readwrite", s => s.delete(key)); },

  /* ---- Einhängepunkte der vier Schreibfunktionen ---- */
  onLocalSave(rec, prevSha) {
    if (!this.enabled()) return;
    (async () => {
      const key = "save:" + rec.id;
      const alt = await this._outboxGet(key);
      /* Baseline bewahren: prevSha ist der letzte Stand, den der Server kennt.
         Hängt bereits ein unerledigter Push, hat der Server auch alle
         zwischenzeitlichen lokalen Stände nie gesehen — der ÄLTESTE prevSha
         bleibt der richtige Vergleichswert, sonst meldet der Server nie einen
         Konflikt, obwohl er längst etwas anderes trägt. */
      if (!alt) {
        await this._outboxPut({ key, op: "save", id: rec.id, set: rec.set, prevSha: prevSha || null,
          queuedAt: new Date().toISOString(), tries: 0 });
      }
      this._emit();
      /* Kein Push mehr pro Speichern: die Outbox ist lokal sicher; in die
         Datenbank geteilt wird beim Freigeben der Sperre, alle 5 min als
         Sicherheitsnetz und beim Verstecken des Tabs — das spart bei großen
         Arbeitsständen viel Netzwerk. */
    })().catch(() => { /* Outbox nicht schreibbar → nächster save versucht es erneut */ });
  },
  onLocalRemove(id, baseSha, title) {
    if (!this.enabled()) return;
    return (async () => {
      const pendingSave = await this._outboxGet("save:" + id);
      /* Baseline für CAS-Delete bestimmen: hing bereits ein ungesendeter Save in
         der Outbox, kennt der Server noch dessen prevSha (nicht das lokale sha256). */
      const effectiveBaseSha = (pendingSave && pendingSave.prevSha !== undefined)
        ? pendingSave.prevSha
        : (baseSha || null);
      await this._outboxDel("save:" + id);   // ein Push für Gelöschtes wäre Unsinn
      await this._outboxPut({
        key: "remove:" + id, op: "remove", id,
        baseSha: effectiveBaseSha,
        title: title || "",
        queuedAt: new Date().toISOString(), tries: 0,
      });
      this._emit();
    })().catch(() => {});
  },
  onLocalRemoveSet(name) {
    if (!this.enabled()) return;
    (async () => {
      for (const e of await this._outboxAll()) {
        if (e.set === name || (e.op === "remove" && String(e.id).startsWith(name + ":"))) await this._outboxDel(e.key);
      }
      await this._outboxPut({ key: "removeset:" + name, op: "removeset", set: name, queuedAt: new Date().toISOString(), tries: 0 });
      this._emit();
      /* Eine ganze-Set-Löschung ist selten und gewichtig → zeitnah spiegeln,
         nicht bis zum nächsten Sicherheitsnetz warten. */
      this.flushSoon(500);
    })().catch(() => {});
  },
  onSetChanged(name) {
    /* Beim Setwechsel den Serverstand nachziehen (Plan Phase 2) — verzögert,
       damit der Wechsel selbst nicht auf das Netz wartet. Danach den
       Sperrzustand des neuen Sets holen. */
    if (!this.enabled() || !this.loggedIn()) return;
    setTimeout(() => {
      this.pullSet(name).catch(() => {});
      this._refreshLock(name).catch(() => {});
    }, 300);
  },

  /* Sammel-Timer für die Outbox. Es gibt keinen Push mehr pro Speichern (das
     würde bei großen Arbeitsständen das Netz fluten); flushSoon dient den
     bewussten Anlässen: Login, Rückkehr der Verbindung, Freigabe der Sperre,
     Tab-Verstecken. */
  flushSoon(ms) {
    clearTimeout(this._debounceTimer);
    this._debounceTimer = setTimeout(() => this.flush(), ms || 0);
  },

  async flush() {
    if (this._flushing || !this.enabled() || !this.loggedIn()) return;
    this._flushing = true;
    try {
      const entries = (await this._outboxAll())
        .filter(e => !e.conflict)
        .sort((a, b) => (a.queuedAt || "").localeCompare(b.queuedAt || ""));
      for (const e of entries) {
        try {
          const pushedSha = await this._push(e);
          /* Kam während des Pushes ein neuer Speichervorgang für dasselbe
             Artefakt herein, hat onLocalSave den bestehenden Eintrag NICHT neu
             angelegt — der neue Stand stünde dann weder auf dem Server noch als
             eigener Eintrag. Den Eintrag mit dem gepushten sha als neuer
             Baseline behalten statt löschen, damit der nächste Lauf ihn nachholt. */
          if (e.op === "save" && pushedSha) {
            const now = await gppArtefacts.get(e.id);
            if (now && now.sha256 !== pushedSha) {
              e.prevSha = pushedSha; e.tries = 0; delete e.lastError;
              await this._outboxPut(e);
              this._lastError = "";
              continue;
            }
          }
          await this._outboxDel(e.key);
          if (e.op === "save") await this._markSeen(e.id);
          this._lastError = "";
        } catch (err) {
          if (err && err.conflict) {
            /* Fremde Änderung: niemand gewinnt automatisch (Plan Phase 2).
               Der Eintrag bleibt markiert liegen, bis jemand entscheidet. */
            e.conflict = err.conflict;
            await this._outboxPut(e);
            continue;
          }
          e.tries = (e.tries || 0) + 1;
          e.lastError = String((err && err.message) || err);
          await this._outboxPut(e);
          this._lastError = e.lastError;
          /* Rechteproblem (401/403) klebt am Eintrag — die übrigen können
             trotzdem durchgehen. Transportfehler heißt: Server gerade nicht
             erreichbar, der Rest scheitert genauso — abbrechen, Outbox hält. */
          if (err && err.status) continue;
          break;
        }
      }
      this._lastSync = new Date().toISOString();
    } finally {
      this._flushing = false;
      this._emit();
    }
  },
  async _push(e) {
    if (e.op === "save") {
      const rec = await gppArtefacts.get(e.id);
      if (!rec) return;   // inzwischen lokal gelöscht — der remove-Eintrag folgt
      /* Erst die Sitzung sicherstellen: direkt nach einem Seiten-Reload gibt es
         nur das Refresh-Token, und _toRow() läse leere Claims — updated_by
         wäre null, obwohl der Urheber bekannt ist. */
      await this.token();
      const row = this._toRow(rec);
      const id = encodeURIComponent(rec.id);
      let geschrieben = false;
      if (e.prevSha) {
        /* Compare-and-Swap: der Filter trifft nur, wenn der Server noch den
           Stand trägt, den dieser Client zuletzt gesehen hat. */
        const hits = await this.api("artefacts?id=eq." + id + "&sha256=eq." + encodeURIComponent(e.prevSha),
          { method: "PATCH", body: row, headers: { Prefer: "return=representation" } });
        geschrieben = !!(hits && hits.length);
      }
      if (!geschrieben) {
        const cur = await this.api("artefacts?id=eq." + id + "&select=sha256,updated_by,updated_at");
        if (cur && cur.length) {
          if (cur[0].sha256 === rec.sha256) return;   // identischer Inhalt liegt schon drüben (zweiter Tab)
          if (e.prevSha && cur[0].sha256 === e.prevSha) {
            /* Der Server trägt noch GENAU unseren Ausgangsstand — die CAS-PATCH
               hat also nicht wegen einer fremden Änderung 0 Zeilen getroffen,
               sondern weil die RLS-Policy (Rolle × kind) das Schreiben verwehrt.
               Kein Konflikt, sondern ein Rechteproblem: so melden (bleibt am
               Eintrag, keine Konfliktschleife, kein Datenverlust über „Übernehmen"). */
            const err = new Error(`keine Schreibberechtigung für Sorte „${rec.kind}" im Set „${rec.set}"`);
            err.status = 403;
            throw err;
          }
          const err = new Error("Konflikt");
          err.conflict = { serverSha: cur[0].sha256 || "", updatedBy: cur[0].updated_by || "", updatedAt: cur[0].updated_at || "" };
          throw err;
        }
        await this.api("artefacts", { method: "POST", body: row });
      }
      /* Einzelstück-Sorten serverseitig nachziehen: das lokale save() hat
         ältere Exemplare bereits ohne eigenen Push-Eintrag verdrängt. */
      if (GPP_SINGLETON_KINDS.has(rec.kind)) {
        await this.api("artefacts?set_name=eq." + encodeURIComponent(rec.set) +
          "&kind=eq." + encodeURIComponent(rec.kind) + "&id=neq." + id, { method: "DELETE" });
      }
      return rec.sha256;   // gepushter Stand — flush erkennt daran ein Resave während des Pushes
    } else if (e.op === "remove") {
      /* Compare-and-Swap per PostgREST-Filter: löscht nur, wenn der Server noch
         den Stand (baseSha) trägt, den dieser Client vor der lokalen Löschung
         gesehen hat. Bei 0 gelöschten Zeilen unterscheiden wir:
         1) Zeile existiert nicht mehr → idempotent ok
         2) Zeile existiert mit anderer sha256 → echter Löschkonflikt (nicht still löschen!)
         3) Zeile existiert mit identischer sha256 (oder ohne baseSha) → RLS-403 */
      const idEnc = encodeURIComponent(e.id);
      const casUrl = e.baseSha
        ? "artefacts?id=eq." + idEnc + "&sha256=eq." + encodeURIComponent(e.baseSha)
        : "artefacts?id=eq." + idEnc;
      const del = await this.api(casUrl,
        { method: "DELETE", headers: { Prefer: "return=representation" } });
      if (!(del && del.length)) {
        const still = await this.api("artefacts?id=eq." + idEnc + "&select=id,sha256,updated_by,updated_at");
        if (still && still.length) {
          const srv = still[0];
          if (e.baseSha && srv.sha256 && srv.sha256 !== e.baseSha) {
            const err = new Error("Löschkonflikt: Artefakt wurde auf dem Server inzwischen geändert");
            err.conflict = {
              op: "remove",
              serverSha: srv.sha256 || "",
              baseSha: e.baseSha,
              updatedBy: srv.updated_by || "",
              updatedAt: srv.updated_at || "",
            };
            throw err;
          }
          const err = new Error("keine Berechtigung, dieses Artefakt zu löschen");
          err.status = 403;
          throw err;
        }
      }
    } else if (e.op === "removeset") {
      /* Über die admin-RPC, nicht über Zeilen-DELETEs: sie räumt Artefakte,
         Sperre und Set-Rechte in einer Transaktion und prüft selbst auf
         admin. Andere Clients spiegeln die Löschung beim nächsten pullAll —
         in ihren Papierkorb, nicht ins Nichts. */
      await this.api("rpc/admin_delete_set", { method: "POST", body: { p_set_name: e.set } });
      this._held.delete(e.set);
    }
  },

  /* Serverstand eines Sets in die lokale IndexedDB ziehen. Upsert, kein
     Spiegel: lokale Artefakte, die der Server nicht kennt, bleiben stehen —
     "Lokal zuerst" heißt auch, dass ein Pull nie Arbeit löscht. Artefakte mit
     offenem Outbox-Eintrag werden übersprungen (die lokale, noch nicht
     gepushte Fassung gewinnt bis zur Klärung). Geschrieben wird direkt per
     gppTx, NICHT über save(): kein erneuter Push, keine Singleton-Räumung. */
  async pullSet(setName) {
    if (!this.enabled() || !this.loggedIn()) return { pulled: 0, total: 0 };
    const name = setName || gppArtefacts.activeSet();
    const outbox = await this._outboxAll();
    /* Eigene, noch nicht ausgeführte Set-Löschung: die Zeilen stehen serverseitig
       bis zum Push noch — nicht wieder einlesen, sonst kehrt das gerade gelöschte
       Set zurück und landet nach dem Push als Phantom im Papierkorb. Der
       removeset-Eintrag trägt keine id, greift also nicht über `pending`. */
    if (outbox.some(e => e.op === "removeset" && e.set === name)) return { pulled: 0, removed: 0, total: 0 };
    /* Delta-Abgleich: erst nur id+sha256 (wenige Bytes je Zeile), volle Zeilen
       — inklusive data, oft > 500 kB — nur für tatsächlich geänderte ids. Bei
       großen Sets entscheidet das über Sekunden je Seitenaufruf: der Boot-Pull
       jeder Werkzeugseite zog sonst den kompletten Bestand durchs Netz, obwohl
       fast immer alles schon lokal liegt. */
    const head = await this.api("artefacts?set_name=eq." + encodeURIComponent(name) + "&select=id,sha256") || [];
    const pending = new Set(outbox.map(e => e.id).filter(Boolean));
    const need = [];
    for (const row of head) {
      if (pending.has(row.id)) continue;
      const local = await gppArtefacts.get(row.id);
      if (local && local.sha256 === row.sha256) continue;
      need.push(row.id);
    }
    let pulled = 0;
    /* Gebündelt über in.(...) und die URL kurz gehalten; ids sind frei gewählte
       Texte, deshalb je Wert doppelt gequotet (PostgREST-Syntax). */
    for (let i = 0; i < need.length; i += 40) {
      const inList = need.slice(i, i + 40)
        .map(id => encodeURIComponent('"' + String(id).replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"')).join(",");
      const rows = await this.api("artefacts?set_name=eq." + encodeURIComponent(name) + "&id=in.(" + inList + ")" +
        "&select=id,set_name,stage,kind,title,filename,tool,created_at,updated_at,size,sha256,meta,data") || [];
      for (const row of rows) {
        await gppTx("readwrite", store => store.put(this._toLocal(row)));
        pulled++;
      }
    }
    /* Gelöschtes spiegeln: führt der Server das Set (Zeilen vorhanden oder als
       zugängliches Set bekannt), verschwinden lokale Zeilen, die er nicht mehr
       hat — außer eigener, noch nicht gepushter Arbeit (Outbox). Rein lokale
       Sets, die der Server nie kannte, bleiben vollständig unberührt. */
    let removed = 0;
    if (head.length > 0 || this.remoteSets().includes(name)) {
      const serverIds = new Set(head.map(r => r.id));
      for (const rec of await gppArtefacts.all(name)) {
        if (serverIds.has(rec.id) || pending.has(rec.id)) continue;
        if (!rec.remoteSeen) continue;   // nie synchronisiert → wartet auf Übertragung, keine fremde Löschung
        await this._trash(rec);
        removed++;
      }
    }
    if (pulled || removed) {
      window.dispatchEvent(new CustomEvent("gpp:artefacts-changed", { detail: { set: name, pulled, removed } }));
      try { localStorage.setItem(GPP_CFG_PREFIX + "artefacts:touch", new Date().toISOString()); } catch (e) { /* Quota */ }
    }
    this._lastSync = new Date().toISOString();
    this._emit();
    return { pulled, removed, total: head.length };
  },
  /* Alle für den Benutzer zugänglichen Sets vom Server holen — nicht nur das
     aktive. Ohne das entdeckt ein neu Hinzugekommener geteilte Sets nie: der
     Setwechsel-Pull greift erst, wenn man den Namen schon kennt. Zwei Quellen:
     Sets MIT Artefakten (RLS filtert auf die Org) und Sets, auf die eine
     ausdrückliche Berechtigung besteht (die dürfen leer sein — der Admin hat
     Zugang vergeben, bevor Inhalt existiert). Die Namen landen in
     localStorage, damit index.html auch leere berechtigte Sets anzeigen kann. */
  async pullAll() {
    if (!this.enabled() || !this.loggedIn()) return { sets: [], pulled: 0 };
    const vorher = this.remoteSets();   // VOR dem Überschreiben: für die Löscherkennung
    const rows = await this.api("artefacts?select=set_name") || [];
    const dataSets = [...new Set(rows.map(r => r.set_name))];
    let permSets = [];
    let permOk = true;
    try { permSets = [...new Set((await this.api("set_permissions?select=set_name") || []).map(r => r.set_name))]; }
    catch (e) { permOk = false; /* Recht auf die Sicht fehlt evtl. ODER transienter Fehler — „known" ist dann lückenhaft */ }
    const known = [...new Set([...dataSets, ...permSets])].sort();
    try { localStorage.setItem(GPP_CFG_PREFIX + "remote:sets", JSON.stringify(known)); } catch (e) { /* Quota */ }
    let pulled = 0;
    /* Über ALLE bekannten Sets, nicht nur die mit Serverdaten: ein per
       Berechtigung bekanntes, drüben geleertes Set muss auch lokal leeren —
       pullSet spiegelt Löschungen für server-bekannte Sets. */
    for (const s of known) { try { pulled += (await this.pullSet(s)).pulled; } catch (e) { /* nächstes Set */ } }
    /* Gelöschtes löschen — überall: ein Set, das der Server nachweislich
       KANNTE (stand im letzten pullAll) und jetzt nicht mehr führt, wurde
       drüben gelöscht und verschwindet auch hier. Rein lokale Sets, die nie
       auf dem Server waren, bleiben unberührt; eigene noch nicht gepushte
       Arbeit (Outbox) schützt den jeweiligen Datensatz. */
    let removedSets = 0;
    /* Löschungen nur spiegeln, wenn die Set-Liste vollständig ermittelt wurde:
       schlug die set_permissions-Abfrage fehl, ist „known" lückenhaft und darf
       kein Set als „drüben gelöscht" einstufen — sonst wischt eine einzige
       fehlgeschlagene Anfrage lokalen Bestand in den Papierkorb. */
    if (permOk) {
      const pending = new Set((await this._outboxAll()).map(e => e.set).filter(Boolean));
      for (const name of vorher) {
        if (known.includes(name) || pending.has(name)) continue;
        const doomed = (await gppArtefacts.all(name)).filter(r => r.remoteSeen);
        for (const r of doomed) await this._trash(r);
        if (doomed.length) {
          removedSets++;
          if (gppArtefacts.activeSet() === name && !(await gppArtefacts.all(name)).length) {
            gppArtefacts.setActiveSet(GPP_DEFAULT_SET);
          }
        }
      }
    }
    /* Auch ohne gezogene Zeilen neu rendern: die Set-Liste selbst hat sich
       geändert (neue leere Berechtigung, entferntes Set). */
    window.dispatchEvent(new CustomEvent("gpp:artefacts-changed", { detail: { knownSets: known, removedSets } }));
    this._lastSync = new Date().toISOString();
    this._emit();
    return { sets: known, dataSets, permSets, pulled, removedSets };
  },
  /* Server-Set-Namen aus dem letzten pullAll — für die Set-Auswahl der UI,
     auch für berechtigte, noch leere Sets. */
  remoteSets() {
    try { return JSON.parse(localStorage.getItem(GPP_CFG_PREFIX + "remote:sets") || "[]"); }
    catch (e) { return []; }
  },
  /* Spiegel-Löschung: in den Papierkorb verschieben statt vernichten — die
     fremde Löschung könnte den letzten existierenden Stand treffen. */
  async _trash(rec) {
    try { await gppRemoteTx("readwrite", s => s.put({ ...rec, trashedAt: new Date().toISOString() }), GPP_REMOTE_TRASH); }
    catch (e) { /* Papierkorb voll/kaputt: lieber behalten als vernichten */ return; }
    await gppTx("readwrite", store => store.delete(rec.id));
  },
  /* remoteSeen markiert Zeilen, die der Server nachweislich kennt (gepullt
     oder erfolgreich gepusht). Nur solche darf der Lösch-Spiegel anfassen —
     lokaler Altbestand, der NIE synchronisiert wurde, ist keine „drüben
     gelöschte" Zeile, sondern wartet auf die Übertragung (Phase 5). Ein
     lokaler Neu-Save baut den Datensatz ohne Marker; bis zum nächsten
     erfolgreichen Push schützt ohnehin die Outbox. */
  _toLocal(row) {
    return { id: row.id, set: row.set_name, stage: row.stage, kind: row.kind, title: row.title,
      filename: row.filename, tool: row.tool, createdAt: row.created_at, updatedAt: row.updated_at,
      size: row.size, sha256: row.sha256, meta: row.meta || {}, data: row.data, remoteSeen: true };
  },
  async _markSeen(id) {
    const rec = await gppArtefacts.get(id);
    if (rec && !rec.remoteSeen) {
      rec.remoteSeen = true;
      await gppTx("readwrite", store => store.put(rec));
    }
  },
  /* Zeitstempel und updated_by gehen mit: die Testinstanz (schema.sql) hat
     keinen Trigger dafür, und andere Browser sollen beim Pull echte Zeiten
     und den Urheber sehen — der speist die Konfliktmeldung. */
  _toRow(rec) {
    const c = this.claims() || {};
    return { id: rec.id, set_name: rec.set, stage: rec.stage, kind: rec.kind, title: rec.title,
      filename: rec.filename, tool: rec.tool, created_at: rec.createdAt, updated_at: rec.updatedAt,
      size: rec.size, sha256: rec.sha256, meta: rec.meta || {}, data: rec.data,
      updated_by: c.sub || null };
  },

  /* Konfliktklärung — bewusst schlicht (confirm), die Werkzeuge bekommen mit
     Phase 4 eine richtige Anzeige. Übernehmen = Serverstand ersetzt den
     eigenen; Erzwingen = eigener Stand überschreibt mit der Server-Baseline. */
  async resolveConflicts() {
    const entries = (await this._outboxAll()).filter(e => e.conflict);
    for (const e of entries) {
      const rec = await gppArtefacts.get(e.id);
      const wer = (e.conflict.updatedBy || "jemand anderes") +
        (e.conflict.updatedAt ? " (" + String(e.conflict.updatedAt).slice(0, 16).replace("T", " ") + ")" : "");
      const titel = (rec && rec.title) || e.title || e.id;
      if (e.op === "remove") {
        if (confirm(`Löschkonflikt bei „${titel}": Das Artefakt wurde offline zum Löschen vorgemerkt, aber in der Datenbank inzwischen von ${wer} geändert.\n\nOK — fremde Änderung behalten (Löschung verwerfen und Serverstand wiederherstellen)\nAbbrechen — weiter entscheiden`)) {
          const rows = await this.api("artefacts?id=eq." + encodeURIComponent(e.id) +
            "&select=id,set_name,stage,kind,title,filename,tool,created_at,updated_at,size,sha256,meta,data");
          if (rows && rows[0]) {
            await gppTx("readwrite", store => store.put(this._toLocal(rows[0])));
            window.dispatchEvent(new CustomEvent("gpp:artefacts-changed", { detail: { id: e.id, pulled: 1 } }));
          }
          await this._outboxDel(e.key);
        } else if (confirm(`„${titel}": stattdessen die Löschung ERZWINGEN und den neueren Serverstand endgültig entfernen?`)) {
          e.baseSha = e.conflict.serverSha || null;
          delete e.conflict;
          e.tries = 0;
          await this._outboxPut(e);
        }
        continue;
      }
      if (confirm(`„${titel}": in der Datenbank liegt eine fremde Änderung von ${wer}.\n\nOK — fremde Änderung übernehmen (der eigene Stand wird ersetzt)\nAbbrechen — weiter entscheiden`)) {
        const rows = await this.api("artefacts?id=eq." + encodeURIComponent(e.id) +
          "&select=id,set_name,stage,kind,title,filename,tool,created_at,updated_at,size,sha256,meta,data");
        if (rows && rows[0]) {
          await gppTx("readwrite", store => store.put(this._toLocal(rows[0])));
          window.dispatchEvent(new CustomEvent("gpp:artefacts-changed", { detail: { id: e.id, pulled: 1 } }));
        }
        await this._outboxDel(e.key);
      } else if (confirm(`„${titel}": stattdessen den EIGENEN Stand erzwingen und die fremde Änderung überschreiben?`)) {
        e.prevSha = e.conflict.serverSha || null;
        delete e.conflict;
        e.tries = 0;
        await this._outboxPut(e);
      }
      /* zweimal Abbrechen: Eintrag bleibt als Konflikt liegen */
    }
    this._emit();
    this.flushSoon(0);
  },

  /* ---- Sperren (Phase 4) ----
     Beratend, nicht erzwingend: gegen böswillige Umgehung schützt die
     RLS-Policy, nicht die Sperre. Erneutes Acquire = Heartbeat (60 s, solange
     der Tab sichtbar ist). BEWUSST keine automatische Freigabe beim Schließen
     des Tabs — die Sperre gehört dem Benutzer, nicht dem Tab, und ein zweites
     offenes Werkzeug arbeitet womöglich weiter; abgestürzte Sitzungen räumt
     die 5-Minuten-TTL des Servers ab. */
  _held: new Set(),        // Sets, deren Sperre dieser Benutzer hält (Tab-Sicht)
  _lockCache: null,        // letzter bekannter Sperrzustand des aktiven Sets

  async lockAcquire(setName) {
    const set = setName || gppArtefacts.activeSet();
    const u = this.user() || {};
    const rows = await this.api("rpc/acquire_set_lock", { method: "POST",
      body: { p_set_name: set, p_holder_name: u.email || "unbekannt" } });
    const lock = Array.isArray(rows) ? rows[0] : rows;
    if (lock && !this._held.has(set)) {
      /* Nur beim ERWERB den Serverstand ziehen (Plan Phase 2) — nicht bei
         jedem Heartbeat, sonst pullten wir minütlich. */
      this._held.add(set);
      this.pullSet(set).catch(() => {});
    }
    await this._refreshLock(set);
    return lock || null;
  },
  async lockRelease(setName) {
    const set = setName || gppArtefacts.activeSet();
    /* Erst alles Ausstehende teilen, DANN die Sperre lösen — nach dem Löschen
       verweigert die RLS (gpp_holds_lock) jeden weiteren Push für dieses Set.
       Scheitert der Flush (Netz), bleibt der Rest in der Outbox und geht beim
       nächsten Anlass raus. */
    try { await this.flush(); } catch (e) { /* Outbox hält */ }
    await this.api("set_locks?set_name=eq." + encodeURIComponent(set), { method: "DELETE" });
    this._held.delete(set);
    await this._refreshLock(set);
  },
  async lockStatus(setName) {
    const rows = await this.api("set_locks?set_name=eq." + encodeURIComponent(setName || gppArtefacts.activeSet()));
    return (rows && rows[0]) || null;
  },
  /* Fremde Sperre brechen: löschen + neu erwerben. Bei Nicht-Admins löscht
     das DELETE null Zeilen (RLS) und der Erwerb scheitert wie gehabt — die
     Rechteprüfung bleibt beim Server. Der Sperrbruch steht im audit-Log. */
  async lockTakeover(setName) {
    const set = setName || gppArtefacts.activeSet();
    await this.lockRelease(set).catch(() => {});
    return this.lockAcquire(set);
  },
  /* Sperrzustand des aktiven Sets nachladen und bei Änderung Bescheid geben.
     _held folgt dabei der Server-Wahrheit: Übernahme durch einen Admin oder
     TTL-Ablauf beendet den eigenen Heartbeat von selbst. */
  async _refreshLock(setName) {
    if (!this.enabled() || !this.loggedIn()) { this._lockCache = null; return null; }
    const set = setName || gppArtefacts.activeSet();
    try {
      let lock = await this.lockStatus(set);
      /* Abgelaufene Sperre (5 min ohne Heartbeat) zählt wie keine — genau wie
         serverseitig gpp_holds_lock/acquire_set_lock. Sonst hielte ein Halter
         nach TTL-Ablauf fälschlich weiter (der Push würde zum Scheinkonflikt),
         und eine fremde, abgestürzte Sitzung blockierte, obwohl der Server die
         Sperre sofort neu vergäbe. */
      if (lock && lock.heartbeat_at &&
          Date.now() - new Date(lock.heartbeat_at).getTime() >= 5 * 60000) lock = null;
      await this.token();
      const me = (this.claims() || {}).sub || null;
      const info = { set, lock, mine: !!(lock && me && lock.holder === me) };
      if (info.mine) this._held.add(set); else this._held.delete(set);
      /* Der Cache trägt die Anzeige (Chip, Übersicht) und meint das AKTIVE
         Set — eine Abfrage für ein anderes Set darf ihn nicht überschreiben. */
      if (set === gppArtefacts.activeSet()) {
        const changed = JSON.stringify(info) !== JSON.stringify(this._lockCache);
        this._lockCache = info;
        if (changed) this._emit();
      }
      return info;
    } catch (e) { return { set, transportError: true }; }
  },

  /* Schreib-Gate: In der Zusammenarbeit ist die Sperre Schreibvoraussetzung —
     ohne sie wird auch LOKAL nichts geändert, sonst liefe der lokale Stand
     vom Server weg und der Push scheiterte später an der RLS. Ohne DB oder
     ohne Anmeldung bleibt alles frei (Offline-Betrieb ist der Normalfall);
     bei Netzfehlern wird nicht blockiert — dann entscheidet der Server beim
     Push, das ist der Offline-Weg. */
  async requireLock(setName) {
    if (!this.enabled() || !this.loggedIn()) return;
    if (this._held.has(setName)) return;
    const info = await this._refreshLock(setName);
    /* Nur eine frische, GENAU dieses Set betreffende Antwort ohne eigene Sperre
       blockiert. Ein Netzfehler (info.transportError) oder ein aus dem Cache
       stammender Treffer für ein anderes Set blockiert NICHT — dann entscheidet
       der Server beim Push (Offline-Weg: „bei Netzfehlern wird nicht blockiert").
       Früher verschluckte _refreshLock den Netzfehler und lieferte den Cache, so
       dass der Zweig unerreichbar war und der Offline-Fall fälschlich blockierte. */
    if (info && !info.transportError && info.set === setName && !info.mine) {
      throw new Error(`Set „${setName}" ist nicht gesperrt — in der Übersicht „Bearbeiten (sperren)" wählen. Ohne Sperre wird in der Zusammenarbeit nichts geändert.`);
    }
  },

  /* Ein GANZES Set löschen ist Verwaltungssache: nur admin, und auch der nur
     mit gehaltener Sperre. Einzelne Artefakte entfernen bleibt normales
     Bearbeiten. Bei Netzfehlern kein Block — der Push landet dann an der
     admin_delete_set-RPC, die serverseitig ablehnt, und der nächste Abgleich
     stellt die lokale Kopie wieder her. */
  async requireSetDeletion(setName) {
    if (!this.enabled() || !this.loggedIn()) return;
    let rolle = "";
    try { rolle = ((await this.whoami()) || {}).gpp_role || ""; } catch (e) { return; }
    if (rolle !== "admin") {
      throw new Error("Ein geteiltes Set löscht nur die Rolle admin. Einzelne Artefakte lassen sich weiterhin entfernen (mit Sperre).");
    }
    await this.requireLock(setName);
  },

  /* Wirksame Rechte aus der Datenbank — für UI-Weichen wie die
     Benutzerverwaltung. user() liest dagegen nur die Token-Claims. */
  async whoami() {
    return this.api("rpc/whoami", { method: "POST", body: {} });
  },

  /* Phase 5: bestehenden LOKALEN Bestand eines Sets in die Datenbank bringen.
     Die Sync-Schicht kennt nur neue Speichervorgänge — was vor der Anmeldung
     entstand, hat keinen Outbox-Eintrag und würde nie gepusht. Hier bekommt
     jedes Artefakt des Sets einen, ohne Baseline: Kollisionen mit vorhandenen
     Server-Zeilen laufen als Konflikt auf und werden bewusst entschieden;
     identische Inhalte gehen still durch. Sperre vorausgesetzt. */
  async pushSet(setName) {
    if (!this.enabled() || !this.loggedIn()) throw new Error("nicht angemeldet");
    const name = setName || gppArtefacts.activeSet();
    await this.requireLock(name);
    const recs = await gppArtefacts.all(name);
    let queued = 0;
    for (const rec of recs) {
      const key = "save:" + rec.id;
      if (!(await this._outboxGet(key))) {
        await this._outboxPut({ key, op: "save", id: rec.id, set: name, prevSha: null,
          queuedAt: new Date().toISOString(), tries: 0 });
        queued++;
      }
    }
    this._emit();
    await this.flush();
    const rest = await this.status();
    return { queued, total: recs.length, pending: rest.pending, conflicts: rest.conflicts };
  },

  /* ---- Zustand für Anzeigen (config.html, Status-Chip) ---- */
  async status() {
    let entries = [];
    if (this.enabled()) { try { entries = await this._outboxAll(); } catch (e) { /* Anzeige bleibt leer */ } }
    return {
      enabled: this.enabled(),
      loggedIn: this.loggedIn(),
      user: this.user(),
      pending: entries.filter(e => !e.conflict).length,
      conflicts: entries.filter(e => e.conflict).length,
      lastSync: this._lastSync,
      lastError: this._lastError,
      lock: this._lockCache,   // Sperrzustand des aktiven Sets (letzter Stand)
    };
  },
  _emit() { window.dispatchEvent(new CustomEvent("gpp:remote-changed")); },
};

/* Status-Chip: das Phase-3-Gegenstück zu gppConfigBanner, aber selbst
   einhängend — kein Eingriff in die einzelnen Werkzeuge nötig. Erscheint nur,
   wenn eine Server-URL konfiguriert ist; config.html unterdrückt ihn über
   window.GPP_REMOTE_NO_CHIP und zeigt den Zustand selbst an. */
function gppRemoteChip() {
  if (window.GPP_REMOTE_NO_CHIP || !gppRemote.enabled()) return null;
  const old = document.getElementById("gpp-remote-chip");
  if (old) old.remove();
  const chip = document.createElement("button");
  chip.id = "gpp-remote-chip";
  chip.type = "button";
  chip.style.cssText = "position:fixed;right:14px;bottom:14px;z-index:119;cursor:pointer;" +
    "font:600 11px/1 ui-monospace,Consolas,monospace;letter-spacing:.04em;padding:7px 11px;" +
    "border-radius:999px;border:1px solid;background:rgba(15,23,42,.92);backdrop-filter:blur(10px)";
  let conflicts = 0;
  const render = async () => {
    const s = await gppRemote.status();
    conflicts = s.conflicts;
    let text, farbe, hint;
    const fremdeSperre = s.lock && s.lock.lock && !s.lock.mine;
    if (s.conflicts) {
      text = `DB · ${s.conflicts} Konflikt${s.conflicts > 1 ? "e" : ""}`;
      farbe = "#f87171";
      hint = "Fremde Änderungen in der Datenbank — klicken zum Klären.";
    } else if (fremdeSperre) {
      text = `DB · 🔒 ${s.lock.lock.holder_name || "gesperrt"}`;
      farbe = "#fbbf24";
      hint = `Set „${s.lock.set}" ist seit ${String(s.lock.lock.acquired_at || "").slice(11, 16)} von ${s.lock.lock.holder_name} gesperrt — eigene Änderungen riskieren Konflikte. Die Sperre ist beratend; verwaltet wird sie in der Übersicht.`;
    } else if (!s.loggedIn) {
      text = "DB · lokal";
      farbe = "#fbbf24";
      hint = "Nicht angemeldet — Änderungen bleiben in diesem Browser. Klicken für die Anmeldung.";
    } else if (s.pending) {
      text = `DB · ${s.pending} ausstehend`;
      farbe = "#fbbf24";
      hint = s.lastError ? "Letzter Fehler: " + s.lastError : "Wird übertragen, sobald der Server erreichbar ist.";
    } else if (s.lock && !s.lock.lock) {
      /* Angemeldet, Set frei, aber nicht gesperrt: Speichern würde am
         Schreib-Gate scheitern — das soll man sehen, BEVOR man tippt. */
      text = "DB · nur lesen";
      farbe = "#94a3b8";
      hint = `Set „${s.lock.set}" ist nicht gesperrt — zum Bearbeiten in der Übersicht „Bearbeiten (sperren)" wählen. Lesen und Export gehen immer.`;
    } else {
      const eigene = s.lock && s.lock.mine ? " ✏" : "";
      text = "DB · synchron" + eigene;
      farbe = "#34d399";
      hint = "Alle Änderungen sind in der gemeinsamen Datenbank." +
        (eigene ? ` Du hältst die Sperre für Set „${s.lock.set}".` : "") +
        (s.user && s.user.email ? " Angemeldet: " + s.user.email : "");
    }
    chip.textContent = text;
    chip.title = hint;
    chip.style.color = farbe;
    chip.style.borderColor = farbe;
  };
  chip.addEventListener("click", () => {
    if (conflicts) gppRemote.resolveConflicts();
    else window.open("config.html#sec-zusammenarbeit", "_blank", "noopener");
  });
  window.addEventListener("gpp:remote-changed", () => { render(); });
  render();
  document.body.appendChild(chip);
  /* Nicht auf die Konsolen-Steuerung legen: eine eingeklappte Log-Konsole ist
     nur noch eine schmale Leiste am unteren Rand — genau dort säße der Chip
     und verdeckte den Auf-/Zuklapp-Schalter. Bodennahe schmale Konsolen
     (.gpp-log-host, ≤ 96px hoch am unteren Rand) heben den Chip deshalb an;
     eine aufgeklappte, hohe Konsole lässt ihn unten (dort liegt er höchstens
     über Logzeilen, nie über Bedienelementen — die sitzen in der Kopfzeile). */
  const reposition = () => {
    let lift = 0;
    document.querySelectorAll(".gpp-log-host").forEach(el => {
      const r = el.getBoundingClientRect();
      if (!r.height || r.bottom < window.innerHeight - 40) return;
      if (window.innerHeight - r.top <= 96) lift = Math.max(lift, window.innerHeight - r.top + 10);
    });
    chip.style.bottom = (lift || 14) + "px";
  };
  window.addEventListener("gpp:log-resize", reposition);
  window.addEventListener("resize", reposition);
  reposition();
  setTimeout(reposition, 300);   // nach Layout/Schrift-Laden einmal nachmessen
  return chip;
}

/* Sperr-Pill: gut sichtbarer Hinweis OBEN in jedem Werkzeug, sobald das aktive
   Set in der Zusammenarbeit nicht von MIR gesperrt ist — also jedes Speichern
   verweigert würde. Der Status-Chip unten rechts ist leicht zu übersehen, und
   das rote Banner (gppWriteBlockedBanner) erscheint erst NACH dem ersten
   verweigerten Speichern; die Pill sagt es vorher und bietet das Sperren
   direkt an, ohne Umweg über die Übersicht. Ohne Datenbank oder ohne Anmeldung
   gibt es keine Pill (Offline-Betrieb ist der Normalfall). index.html
   unterdrückt sie (window.GPP_NO_LOCK_PILL): dort steht die Sperr-Verwaltung
   selbst, und die eingebetteten Werkzeuge bringen ihre eigene Pill mit —
   zwei Pills übereinander wären Lärm. */
function gppLockPill() {
  if (window.GPP_REMOTE_NO_CHIP || window.GPP_NO_LOCK_PILL || !gppRemote.enabled()) return null;
  const old = document.getElementById("gpp-lock-pill");
  if (old) old.remove();
  const pill = document.createElement("div");
  pill.id = "gpp-lock-pill";
  pill.style.cssText = "position:fixed;top:10px;left:50%;transform:translateX(-50%);z-index:150;display:none;" +
    "align-items:center;gap:9px;font:600 11.5px/1.35 ui-monospace,Consolas,monospace;letter-spacing:.03em;" +
    "padding:7px 13px;border-radius:999px;border:1px solid #fbbf24;color:#fbbf24;" +
    "background:rgba(15,23,42,.94);backdrop-filter:blur(10px);box-shadow:0 8px 24px rgba(0,0,0,.35);" +
    "max-width:min(92vw,760px)";
  const text = document.createElement("span");
  const btn = document.createElement("button");
  btn.type = "button";
  btn.textContent = "Jetzt sperren";
  btn.style.cssText = "border:1px solid #fbbf24;background:transparent;color:inherit;font:inherit;" +
    "padding:3px 10px;border-radius:999px;cursor:pointer;white-space:nowrap;flex:none";
  pill.append(text, btn);
  let busy = false;
  let fehler = "";   // letzte Fehlermeldung bleibt stehen, bis der Zustand sich wirklich ändert
  btn.addEventListener("click", async () => {
    if (busy) return;
    busy = true;
    btn.textContent = "sperre …";
    try {
      const lock = await gppRemote.lockAcquire();
      /* Erfolg meldet sich selbst: lockAcquire → _refreshLock → Event → render
         versteckt die Pill. Nur die Ablehnung braucht Worte. */
      if (!lock) fehler = "Sperre nicht bekommen — jemand anderes hält sie bereits.";
    } catch (e) {
      /* Serverantworten sind hier die Erklärung: „keine Berechtigung, dieses
         Set zu sperren" (leser) oder „Set existiert nicht — neue Sets legt
         der admin an" (bearbeiter auf rein lokalem Set). */
      fehler = "Sperren nicht möglich: " + ((e && e.message) || e);
    } finally {
      busy = false;
      btn.textContent = "Jetzt sperren";
      render();
    }
  });
  const render = async () => {
    const s = await gppRemote.status();
    const info = s.lock;
    const set = gppArtefacts.activeSet();
    let show = false;
    if (s.enabled && s.loggedIn && info && !info.transportError && info.set === set && !info.mine) {
      show = true;
      if (!info.lock) {
        text.textContent = `🔓 Set „${set}" ist nicht gesperrt — Änderungen werden NICHT gespeichert.` +
          (fehler ? " · " + fehler : "");
        btn.style.display = "";
      } else {
        /* Fremde Sperre: nur ansagen. Brechen darf sie der admin — bewusst in
           der Übersicht (mit Rückfrage und Audit), nicht per Ein-Klick hier. */
        text.textContent = `🔒 Set „${set}" ist von ${info.lock.holder_name || "jemand anderem"} gesperrt — nur lesen.`;
        btn.style.display = "none";
        fehler = "";
      }
    } else {
      fehler = "";
    }
    /* Nicht unter das rote Verweigerungs-Banner (z-index 200, oben) legen —
       wenn beides ansteht, rückt die Pill darunter. */
    pill.style.top = document.getElementById("gpp-writeblock") ? "56px" : "10px";
    pill.style.display = show ? "inline-flex" : "none";
  };
  window.addEventListener("gpp:remote-changed", () => { render(); });
  window.addEventListener("gpp:artefacts-changed", e => {
    if (e.detail && (e.detail.setChanged || e.detail.knownSets)) render();
  });
  render();
  document.body.appendChild(pill);
  return pill;
}

/* Anstöße für die Outbox: Rückkehr der Verbindung, Sichtbarwerden des Tabs,
   Sicherheitsnetz-Intervall, und einmal kurz nach dem Laden. */
if (typeof window !== "undefined") {
  window.addEventListener("online", () => gppRemote.flushSoon(1000));
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      /* Tab wird versteckt (oft der Vorbote des Schließens): den geteilten Stand
         noch rausschicken, solange die Seite lebt. Best effort — bei echtem
         Schließen evtl. abgebrochen, dann greifen Intervall und Freigabe. */
      if (gppRemote.enabled() && gppRemote.loggedIn()) gppRemote.flush();
      return;
    }
    gppRemote.flushSoon(1500);
    /* Zurück im Blick: gehaltene Sperren sofort bestätigen, bevor die TTL
       während einer langen Hintergrundphase abläuft. */
    if (gppRemote.enabled() && gppRemote.loggedIn()) {
      for (const s of gppRemote._held) gppRemote.lockAcquire(s).catch(() => {});
    }
  });
  /* Sicherheitsnetz: alle 5 min teilen, was noch in der Outbox liegt (lokal ist
     ohnehin alles sicher). Häufiger muss es nicht sein — geteilt wird sonst beim
     Freigeben der Sperre und beim Verstecken des Tabs. */
  setInterval(() => { if (gppRemote.enabled() && gppRemote.loggedIn()) gppRemote.flush(); }, 300000);
  /* Sperr-Takt: Heartbeat für gehaltene Sperren, Zustands-Abgleich fürs
     aktive Set (auch Nicht-Halter sollen eine fremde Sperre sehen). Nur im
     sichtbaren Tab — ein Dutzend Hintergrund-Tabs soll den Server nicht
     minütlich zwölffach befragen. */
  setInterval(() => {
    if (document.hidden || !gppRemote.enabled() || !gppRemote.loggedIn()) return;
    for (const s of gppRemote._held) {
      if (s !== gppArtefacts.activeSet()) gppRemote.lockAcquire(s).catch(() => {});
    }
    gppRemote._refreshLock().then(info => {
      if (info && info.mine) return gppRemote.lockAcquire(info.set);
    }).catch(() => {});
  }, 60000);
  const gppRemoteBoot = () => {
    if (gppRemote.enabled() && gppRemote.loggedIn()) {
      gppRemote.flushSoon(1500);
      /* Beim Laden jeder Seite die zugänglichen Sets nachziehen — so ist die
         Set-Liste überall aktuell, nicht nur direkt nach dem Anmelden. */
      setTimeout(() => gppRemote.pullAll().catch(() => {}), 1800);
      /* Sperrzustand des aktiven Sets: hält dieser Benutzer sie (aus einem
         früheren Seitenaufruf), übernimmt dieser Tab den Heartbeat. */
      setTimeout(() => gppRemote._refreshLock().catch(() => {}), 1200);
    }
    gppRemoteChip();
    gppLockPill();
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", gppRemoteBoot);
  else gppRemoteBoot();
}

/* ---------- ZIP-Writer (store, ohne Kompression) ----------
   Bewusst selbst gebaut: die Sammlung bindet keine externen Bibliotheken ein,
   und "store" reicht — OSCAL-JSON wandert ohnehin meist komprimiert über die
   Leitung. Erzeugt ein reguläres, von jedem Entpacker lesbares Archiv. */
const GPP_CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let k = 0; k < 8; k++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
    t[i] = c >>> 0;
  }
  return t;
})();
function gppCrc32(bytes) {
  let c = 0xFFFFFFFF;
  for (let i = 0; i < bytes.length; i++) c = GPP_CRC_TABLE[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8);
  return (c ^ 0xFFFFFFFF) >>> 0;
}
function gppDosDateTime(d) {
  const dt = d instanceof Date ? d : new Date(d || Date.now());
  const year = Math.max(1980, dt.getFullYear());
  return {
    time: (dt.getHours() << 11) | (dt.getMinutes() << 5) | (dt.getSeconds() >> 1),
    date: ((year - 1980) << 9) | ((dt.getMonth() + 1) << 5) | dt.getDate(),
  };
}
/* files: [{ name, text, date? }] → Blob (application/zip) */
function gppZip(files) {
  const enc = new TextEncoder();
  const chunks = [], central = [];
  let offset = 0;

  const u16 = v => [v & 0xFF, (v >>> 8) & 0xFF];
  const u32 = v => [v & 0xFF, (v >>> 8) & 0xFF, (v >>> 16) & 0xFF, (v >>> 24) & 0xFF];

  for (const f of files) {
    const nameBytes = enc.encode(f.name);
    const data = enc.encode(f.text);
    const crc = gppCrc32(data);
    const { time, date } = gppDosDateTime(f.date);
    // 0x0800 = Dateiname ist UTF-8 (Umlaute in Titeln überleben das)
    const local = [
      ...u32(0x04034b50), ...u16(20), ...u16(0x0800), ...u16(0), ...u16(time), ...u16(date),
      ...u32(crc), ...u32(data.length), ...u32(data.length), ...u16(nameBytes.length), ...u16(0),
    ];
    chunks.push(new Uint8Array(local), nameBytes, data);
    central.push({ nameBytes, crc, size: data.length, time, date, offset });
    offset += local.length + nameBytes.length + data.length;
  }

  const cdStart = offset;
  for (const e of central) {
    const rec = [
      ...u32(0x02014b50), ...u16(20), ...u16(20), ...u16(0x0800), ...u16(0), ...u16(e.time), ...u16(e.date),
      ...u32(e.crc), ...u32(e.size), ...u32(e.size), ...u16(e.nameBytes.length),
      ...u16(0), ...u16(0), ...u16(0), ...u16(0), ...u32(0), ...u32(e.offset),
    ];
    chunks.push(new Uint8Array(rec), e.nameBytes);
    offset += rec.length + e.nameBytes.length;
  }
  const eocd = [
    ...u32(0x06054b50), ...u16(0), ...u16(0), ...u16(central.length), ...u16(central.length),
    ...u32(offset - cdStart), ...u32(cdStart), ...u16(0),
  ];
  chunks.push(new Uint8Array(eocd));
  return new Blob(chunks, { type: "application/zip" });
}
/* ZIP-Reader fürs Hochladen von Sets: versteht "store" (eigene Exporte) und
   "deflate" (fremde Zipper) über DecompressionStream — keine externe Bibliothek.
   Liefert [{ name, text }] für alle Nicht-Verzeichnis-Einträge. */
async function gppUnzip(blobOrBuffer) {
  const buf = blobOrBuffer instanceof Blob
    ? new Uint8Array(await blobOrBuffer.arrayBuffer())
    : new Uint8Array(blobOrBuffer);
  const dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  let eocd = -1;
  for (let i = buf.length - 22; i >= Math.max(0, buf.length - 22 - 65535); i--) {
    if (dv.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
  }
  if (eocd < 0) throw new Error("Kein ZIP-Endverzeichnis gefunden — ist das ein ZIP?");
  const count = dv.getUint16(eocd + 10, true);
  let off = dv.getUint32(eocd + 16, true);
  const dec = new TextDecoder();
  const out = [];
  for (let n = 0; n < count; n++) {
    if (dv.getUint32(off, true) !== 0x02014b50) throw new Error("ZIP-Zentralverzeichnis beschädigt");
    const method = dv.getUint16(off + 10, true);
    const csize = dv.getUint32(off + 20, true);
    const nameLen = dv.getUint16(off + 28, true);
    const extraLen = dv.getUint16(off + 30, true);
    const commentLen = dv.getUint16(off + 32, true);
    const lho = dv.getUint32(off + 42, true);
    const name = dec.decode(buf.subarray(off + 46, off + 46 + nameLen));
    const lnl = dv.getUint16(lho + 26, true), lel = dv.getUint16(lho + 28, true);
    const dataStart = lho + 30 + lnl + lel;
    const raw = buf.slice(dataStart, dataStart + csize);
    let bytes;
    if (method === 0) bytes = raw;
    else if (method === 8) {
      const ds = new DecompressionStream("deflate-raw");
      bytes = new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(ds)).arrayBuffer());
    } else throw new Error(`Nicht unterstützte Kompressionsmethode ${method} in ${name}`);
    if (!name.endsWith("/")) out.push({ name, text: dec.decode(bytes) });
    off += 46 + nameLen + extraLen + commentLen;
  }
  return out;
}
function gppDownloadBlob(name, blob) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

/* ---------- Log-Konsole ein- und ausklappen ----------
   Jedes Werkzeug hat eine Log-Konsole; sie soll überall gleich bedienbar sein.
   Erwartet den Konsolen-Container und ein Element in dessen Kopfzeile, an das
   der Schalter gehängt wird. Der Zustand überlebt den Reload je Werkzeug. */
function gppCollapsibleLog({ consoleEl, headEl, toolId, label = "Log", defaultCollapsed = false }) {
  if (!consoleEl || !headEl) return null;
  /* Markierung für den Status-Chip: bodennahe Konsolen heben ihn an, damit er
     die Konsolen-Steuerung (diesen Schalter) nie überdeckt. */
  consoleEl.classList.add("gpp-log-host");
  const key = GPP_CFG_PREFIX + "log:collapsed:" + (toolId || "tool");
  /* Einige Werkzeuge reichen die komplette Kopfzeile ein, andere nur deren
     Aktionsbereich. Fuer das Ein-/Ausblenden brauchen wir immer das direkte
     Kind des Konsolen-Containers, der Schalter selbst bleibt aber bei den
     vorhandenen Aktionen. */
  const headerEl = [...consoleEl.children].find(el => el === headEl || el.contains(headEl)) || headEl;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "gpp-log-toggle";
  btn.title = `${label} ein-/ausklappen`;
  btn.style.cssText = "background:transparent;border:1px solid currentColor;border-radius:5px;" +
    "color:inherit;font:inherit;font-size:10px;line-height:1;padding:2px 7px;cursor:pointer;opacity:.75";
  /* Alles außer der Kopfzeile ausblenden — so braucht kein Werkzeug eigenes CSS.
     Die vorherigen Inline-Vorgaben werden gemerkt und beim Aufklappen
     zurückgesetzt. height/min-height MÜSSEN überschrieben werden: mehrere
     Konsolen tragen eine feste CSS-Höhe (height:var(--log-h)) — ohne Override
     blieben sie beim Einklappen gleich groß, nur eben leer, und der Schalter
     wirkte kaputt. */
  const prevFlex = consoleEl.style.flex;
  const prevHeight = consoleEl.style.height;
  const prevMinHeight = consoleEl.style.minHeight;
  const others = () => [...consoleEl.children].filter(el => el !== headerEl);
  const apply = (collapsed, persist = false) => {
    others().forEach(el => { el.style.display = collapsed ? "none" : ""; });
    consoleEl.style.flex = collapsed ? "0 0 auto" : prevFlex;
    consoleEl.style.height = collapsed ? "auto" : prevHeight;
    consoleEl.style.minHeight = collapsed ? "0" : prevMinHeight;
    consoleEl.classList.toggle("collapsed", collapsed);
    btn.textContent = collapsed ? "▲ " + label : "▼ " + label;
    btn.setAttribute("aria-expanded", String(!collapsed));
    if (persist) {
      try { localStorage.setItem(key, collapsed ? "1" : "0"); } catch (e) { /* Quota egal */ }
    }
    window.dispatchEvent(new CustomEvent("gpp:log-resize"));
  };
  const gespeichert = localStorage.getItem(key);
  apply(gespeichert === null ? Boolean(defaultCollapsed) : gespeichert === "1");
  btn.addEventListener("click", event => {
    event.stopPropagation();
    const next = !consoleEl.classList.contains("collapsed");
    apply(next, true);
  });
  /* persist=false für programmatisches Öffnen (etwa automatisch bei einer
     Warnung): Eine vom Werkzeug ausgelöste Anzeige darf nicht als bewusste
     Entscheidung des Nutzers gespeichert werden und dessen zugeklappten
     Zustand dauerhaft überschreiben. */
  btn.setCollapsed = (collapsed, persist = true) => apply(Boolean(collapsed), persist);
  btn.toggle = () => apply(!consoleEl.classList.contains("collapsed"), true);
  btn.isCollapsed = () => consoleEl.classList.contains("collapsed");
  headEl.appendChild(btn);
  return btn;
}

/* ---------- Sichtbare Warnung: Schreiben derzeit blockiert ----------
   In der Zusammenarbeit ist die Sperre Schreibvoraussetzung. Scheitert ein
   Live-Save daran, reicht eine Logzeile nicht: man arbeitet sonst minutenlang
   weiter und verliert alles beim Verlassen. Ein Banner oben am Fenster,
   aktualisiert statt gestapelt; verschwindet, sobald wieder gespeichert
   werden konnte (clear() aus dem Erfolgspfad). */
function gppWriteBlockedBanner(msg) {
  let b = document.getElementById("gpp-writeblock");
  if (!b) {
    b = document.createElement("div");
    b.id = "gpp-writeblock";
    b.style.cssText = "position:fixed;top:0;left:0;right:0;z-index:200;padding:10px 44px 10px 16px;" +
      "background:#7f1d1d;color:#fecaca;font:600 13px/1.4 system-ui,-apple-system,sans-serif;" +
      "box-shadow:0 4px 16px rgba(0,0,0,.4)";
    const text = document.createElement("span");
    const x = document.createElement("button");
    x.type = "button";
    x.textContent = "✕";
    x.title = "Warnung ausblenden";
    x.style.cssText = "position:absolute;right:10px;top:8px;background:transparent;border:0;color:inherit;font-size:14px;cursor:pointer";
    x.addEventListener("click", () => b.remove());
    b.append(text, x);
    document.body.appendChild(b);
  }
  b.firstChild.textContent = "⚠ " + msg;
}
gppWriteBlockedBanner.clear = () => { const b = document.getElementById("gpp-writeblock"); if (b) b.remove(); };

/* ---------- Filterleiste (in der linken Rail, sonst schwebend) ----------
   Einheitliche, stets erreichbare Filter je Werkzeug: existiert eine linke
   Seitenleiste (#sidebar) oder wird `container` übergeben, reiht sich der
   Block im normalen Flex-Fluss ein (keine Überdeckung der Navigation, folgt
   Rail-Breite, Scrollen und mobilem Einklappen); nur auf Seiten ohne Rail
   schwebt er am linken Rand. Farben kommen aus den Design-Tokens in
   gpp-core.css (Dunkel- und Hell-Schema). Zustand (eingeklappt) überlebt den
   Reload je Werkzeug. */
function gppFilterDock({ toolId = "tool", title = "Filter", fields = [], adopt = [], top = 84, width = 200, container = null, before = null, onChange = null, defaultCollapsed = false } = {}) {
  const old = document.getElementById(`gpp-filter-${toolId}`);
  if (old) old.remove();
  const key = GPP_CFG_PREFIX + "filter:collapsed:" + toolId;
  const explicitHost = typeof container === "string" ? document.querySelector(container) : container;
  const autoSidebar = !container ? document.getElementById("sidebar") : null;
  const host = explicitHost || autoSidebar || document.body;
  const inline = Boolean(host && host !== document.body);
  const dock = document.createElement(inline ? "div" : "aside");
  dock.id = `gpp-filter-${toolId}`;
  if (inline) dock.setAttribute("role", "region");
  dock.setAttribute("aria-label", title);
  dock.style.cssText = (inline
    ? "width:100%;box-sizing:border-box;flex-shrink:0;" +
      "background:var(--bg-elev-1);border:1px solid var(--border-2);border-radius:8px;overflow:hidden;"
    : `position:fixed;left:14px;top:${top}px;z-index:117;width:${width}px;` +
      "max-height:calc(100vh - " + (top + 90) + "px);" +
      "background:var(--bg-deep);border:1px solid var(--border-2);border-radius:9px;" +
      "box-shadow:0 12px 32px oklch(0 0 0 / .35);backdrop-filter:blur(12px);"
  ) + "display:flex;flex-direction:column;font:500 12px/1.35 'Inter',system-ui,-apple-system,sans-serif;color:var(--text-primary)";
  const head = document.createElement("button");
  head.type = "button";
  head.style.cssText = "display:flex;align-items:center;gap:7px;width:100%;padding:7px 10px;border:0;" +
    "background:transparent;color:var(--text-secondary);cursor:pointer;text-align:left;" +
    "font:600 10.5px/1 'JetBrains Mono',ui-monospace,Consolas,monospace;letter-spacing:.06em;text-transform:uppercase";
  const caret = document.createElement("span");
  const headLabel = document.createElement("span");
  headLabel.textContent = "⌕ " + title;
  const countEl = document.createElement("span");
  countEl.style.cssText = "margin-left:auto;font:600 10px/1 'JetBrains Mono',ui-monospace,Consolas,monospace;color:var(--text-quiet);text-transform:none";
  head.append(caret, headLabel, countEl);
  const body = document.createElement("div");
  body.style.cssText = "display:flex;flex-direction:column;gap:8px;padding:2px 10px 10px;overflow:auto;min-height:0";
  dock.append(head, body);

  const inputCss = "width:100%;box-sizing:border-box;padding:6px 8px;border-radius:7px;" +
    "border:1px solid var(--border-2);background:var(--bg-sunken);color:var(--text-primary);font:500 12px/1.3 inherit";
  const inputs = new Map();
  const emit = () => { if (onChange) onChange(api.values()); };
  fields.forEach(f => {
    const wrap = document.createElement("label");
    wrap.style.cssText = "display:flex;flex-direction:column;gap:3px";
    const cap = document.createElement("span");
    cap.textContent = f.label || f.id;
    cap.style.cssText = "font:600 9px/1 'JetBrains Mono',ui-monospace,Consolas,monospace;color:var(--text-quiet);letter-spacing:.08em;text-transform:uppercase";
    let inp;
    if (f.type === "select") {
      inp = document.createElement("select");
      (f.options || []).forEach(o => {
        const opt = document.createElement("option");
        opt.value = o.value; opt.textContent = o.label;
        inp.appendChild(opt);
      });
    } else {
      inp = document.createElement("input");
      inp.type = "search";
      inp.placeholder = f.placeholder || "";
    }
    inp.style.cssText = inputCss;
    if (f.value !== undefined) inp.value = f.value;
    inp.addEventListener(f.type === "select" ? "change" : "input", emit);
    inputs.set(f.id, inp);
    wrap.append(cap, inp);
    body.appendChild(wrap);
  });
  adopt.map(sel => typeof sel === "string" ? document.querySelector(sel) : sel)
    .filter(Boolean).forEach(el => body.appendChild(el));

  const apply = (collapsed, persist) => {
    body.style.display = collapsed ? "none" : "flex";
    countEl.style.display = (collapsed && !countEl.textContent) ? "none" : "";
    caret.textContent = collapsed ? "▸" : "▾";
    head.setAttribute("aria-expanded", String(!collapsed));
    if (persist) { try { localStorage.setItem(key, collapsed ? "1" : "0"); } catch (e) { /* Quota egal */ } }
  };
  head.addEventListener("click", () => apply(body.style.display !== "none", true));
  const gespeichert = localStorage.getItem(key);
  apply(gespeichert === null ? Boolean(defaultCollapsed) : gespeichert === "1");
  let refNode = typeof before === "string" ? host.querySelector(before) : before;
  if (!refNode && autoSidebar && !before) {
    const navBlock = autoSidebar.querySelector("#sb-nav, #sb-nav-sections, .rail-group");
    refNode = navBlock ? navBlock.nextSibling : autoSidebar.querySelector(".rail-foot");
  }
  if (refNode && refNode.parentNode === host) host.insertBefore(dock, refNode);
  else host.appendChild(dock);

  const api = {
    el: dock, body,
    values() {
      const v = {};
      inputs.forEach((inp, id) => { v[id] = inp.value; });
      return v;
    },
    set(id, value) { const inp = inputs.get(id); if (inp) { inp.value = value; } },
    input(id) { return inputs.get(id) || null; },
    setOptions(id, options, keep = true) {
      const inp = inputs.get(id);
      if (!inp || inp.tagName !== "SELECT") return;
      const prev = keep ? inp.value : "";
      inp.innerHTML = "";
      options.forEach(o => {
        const opt = document.createElement("option");
        opt.value = o.value; opt.textContent = o.label;
        inp.appendChild(opt);
      });
      if ([...inp.options].some(o => o.value === prev)) inp.value = prev;
    },
    setCount(text) {
      countEl.textContent = text == null ? "" : String(text);
      countEl.style.display = (body.style.display === "none" && !countEl.textContent) ? "none" : "";
    },
    setCollapsed(c) { apply(Boolean(c), false); },
  };
  return api;
}

/* ---------- Einheitliche, schwebende Speicheraktion ----------
   Die Original-Buttons bleiben an ihrem Platz und werden visuell ausgeblendet;
   das Menue arbeitet mit Proxies. Dadurch bleiben spaeter registrierte Listener
   sowie dynamische Disabled-/Hidden-Zustaende der Werkzeuge erhalten. */
function gppFloatingSave({ buttons = [], consoleEl = null, hideContainers = [], label = "Abspeichern", toolId = "tool" } = {}) {
  const entries = buttons.map(item => {
    const cfg = typeof item === "object" && !(item instanceof Element) ? item : { el: item };
    const el = typeof cfg.el === "string" ? document.querySelector(cfg.el) : cfg.el;
    return el ? { el, label: cfg.label || el.dataset.saveLabel || el.textContent.trim() } : null;
  }).filter(Boolean);
  if (!entries.length) return null;

  const alt = document.getElementById(`gpp-save-${toolId}`);
  if (alt) { if (typeof alt.gppDispose === "function") alt.gppDispose(); alt.remove(); }
  const dock = document.createElement("div");
  dock.id = `gpp-save-${toolId}`;
  dock.style.cssText = "position:fixed;left:14px;bottom:14px;z-index:120;font:600 12px/1.2 system-ui,-apple-system,sans-serif";

  const menu = document.createElement("div");
  menu.hidden = true;
  menu.setAttribute("role", "menu");
  menu.style.cssText = "position:absolute;left:0;bottom:calc(100% + 8px);min-width:220px;max-width:min(360px,calc(100vw - 28px));" +
    "padding:6px;background:rgba(15,23,42,.97);border:1px solid rgba(148,163,184,.35);border-radius:8px;" +
    "box-shadow:0 16px 40px rgba(0,0,0,.42);backdrop-filter:blur(16px)";

  const hiddenContainers = new Set(hideContainers.map(item => typeof item === "string" ? document.querySelector(item) : item).filter(Boolean));
  const actionButtons = [];
  const sourceAvailable = el => {
    if (el.disabled || el.hidden || getComputedStyle(el).display === "none") return false;
    for (let parent = el.parentElement; parent; parent = parent.parentElement) {
      if (hiddenContainers.has(parent)) continue;
      const style = getComputedStyle(parent);
      if (style.display === "none" || style.visibility === "hidden") return false;
    }
    return true;
  };

  entries.forEach(({ el, label: actionLabel }) => {
    el.dataset.saveLabel = actionLabel;
    el.style.setProperty("position", "fixed", "important");
    el.style.setProperty("left", "-10000px", "important");
    el.style.setProperty("top", "0", "important");
    el.style.setProperty("width", "1px", "important");
    el.style.setProperty("height", "1px", "important");
    el.style.setProperty("overflow", "hidden", "important");
    el.style.setProperty("clip-path", "inset(50%)", "important");
    el.style.setProperty("pointer-events", "none", "important");
    /* Optisch weg heisst nicht weg fuer die Tastatur: ohne diese beiden Zeilen
       laeuft der Tabulator in einen unsichtbaren 1px-Knopf, der Fokusrahmen
       verschwindet mitten auf der Seite und Enter loest den Export blind aus.
       pointer-events blockt nur die Maus. */
    el.setAttribute("tabindex", "-1");
    el.setAttribute("aria-hidden", "true");

    const action = document.createElement("button");
    action.type = "button";
    action.setAttribute("role", "menuitem");
    action.textContent = actionLabel;
    action.title = actionLabel;
    action.style.cssText = "display:block;width:100%;margin:0;padding:9px 10px;border:0;border-radius:5px;" +
      "background:transparent;color:#e2e8f0;text-align:left;cursor:pointer;font:600 12px/1.25 system-ui,-apple-system,sans-serif";
    const sync = () => {
      const disabled = !sourceAvailable(el);
      if (action.disabled !== disabled) action.disabled = disabled;
      const opacity = disabled ? ".42" : "1";
      const cursor = disabled ? "not-allowed" : "pointer";
      if (action.style.opacity !== opacity) action.style.opacity = opacity;
      if (action.style.cursor !== cursor) action.style.cursor = cursor;
    };
    sync();
    action.addEventListener("mouseenter", () => { if (!action.disabled) action.style.background = "rgba(148,163,184,.16)"; });
    action.addEventListener("mouseleave", () => { action.style.background = "transparent"; });
    action.addEventListener("click", () => {
      sync();
      if (!action.disabled) el.click();
      menu.hidden = true;
      trigger.setAttribute("aria-expanded", "false");
      trigger.focus();   // Fokus zurueck an den Ausloeser statt ins Leere
    });
    actionButtons.push({ action, sync });
    menu.appendChild(action);
  });

  const trigger = document.createElement("button");
  trigger.type = "button";
  trigger.textContent = label;
  trigger.setAttribute("aria-haspopup", "menu");
  trigger.setAttribute("aria-expanded", "false");
  trigger.style.cssText = "min-width:132px;padding:10px 15px;border:1px solid rgba(52,211,153,.6);border-radius:7px;" +
    "background:#059669;color:white;box-shadow:0 10px 28px rgba(0,0,0,.38);cursor:pointer;font:700 13px/1 system-ui,-apple-system,sans-serif";
  trigger.addEventListener("click", () => {
    syncAll();
    menu.hidden = !menu.hidden;
    trigger.setAttribute("aria-expanded", String(!menu.hidden));
  });
  menu.addEventListener("click", event => event.stopPropagation());
  dock.append(menu, trigger);
  document.body.appendChild(dock);

  const closeMenu = () => {
    if (menu.hidden) return;
    menu.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
  };

  /* Alle Eintraege pruefen und das Dock ganz ausblenden, wenn keine einzige
     Aktion erreichbar ist — ein dauerhaft ausgegrautes Menue (Viewer ohne
     KI-Schluessel, Uebersicht bei geschlossener Artefakt-Flaeche) ist nur ein
     Versprechen, das die Seite nicht halten kann. */
  const syncAll = () => {
    actionButtons.forEach(item => item.sync());
    const nutzbar = actionButtons.some(item => !item.action.disabled);
    /* NUR bei echter Änderung schreiben. Sonst löst dieser Schreibvorgang den
       document.body-MutationObserver (unten) aus, der syncAll erneut plant —
       eine Endlosschleife je Frame: 100 % CPU, kein Netz, RAM wächst. Sichtbar
       vor allem in großen DOMs (Prüfung, 87 Controls), wo sourceAvailable je
       Knopf die getComputedStyle-Kette hochläuft. Die Knopf-Syncs oben sind aus
       genau diesem Grund bereits abgesichert; hier fehlte es. */
    const disp = nutzbar ? "" : "none";
    if (dock.style.display !== disp) dock.style.display = disp;
    if (!nutzbar) closeMenu();
  };
  syncAll();

  hiddenContainers.forEach(el => { el.style.display = "none"; });
  const abbruch = new AbortController();
  const signal = abbruch.signal;
  if (typeof MutationObserver !== "undefined") {
    /* Der Beobachter haengt an document.body, feuert also bei jeder Attribut-
       aenderung der Seite — bei laufender KI-Analyse pro Fortschrittsschritt.
       Deshalb werden Schuebe auf einen Lauf je Frame zusammengefasst, statt
       je Mutation die getComputedStyle-Kette jedes Knopfes hochzulaufen. */
    let geplant = false;
    /* In einem verborgenen Tab liefert requestAnimationFrame keinen Takt — dort
       muss ein Timeout einspringen, sonst bleibt der Zustand des Docks stehen,
       bis der Tab wieder sichtbar wird. */
    const gleichNachher = fn => (typeof requestAnimationFrame === "function" && !document.hidden)
      ? requestAnimationFrame(fn) : setTimeout(fn, 50);
    const observer = new MutationObserver(() => {
      if (geplant) return;
      geplant = true;
      gleichNachher(() => { geplant = false; syncAll(); });
    });
    observer.observe(document.body, { subtree: true, attributes: true, attributeFilter: ["class", "style", "hidden", "disabled"] });
    signal.addEventListener("abort", () => observer.disconnect());
  }

  const placeAboveConsole = () => {
    let bottom = 14;
    if (consoleEl) {
      const rect = consoleEl.getBoundingClientRect();
      if (rect.height > 0 && rect.bottom >= window.innerHeight - 2) bottom = Math.ceil(window.innerHeight - rect.top + 12);
    }
    /* Nach oben begrenzen: bei starkem Zoom oder kurzem Fenster ist die Konsole
       hoeher als der Rest, und ein ungebremstes bottom schoebe Knopf UND Menue
       aus dem sichtbaren Bereich. */
    const maxBottom = Math.max(14, window.innerHeight - dock.offsetHeight - 8);
    /* Ebenfalls nur bei Änderung schreiben — sonst weckt jeder Aufruf (Resize,
       ResizeObserver der Konsole) den MutationObserver unnötig. */
    const val = `${Math.min(bottom, maxBottom)}px`;
    if (dock.style.bottom !== val) dock.style.bottom = val;
  };
  placeAboveConsole();
  window.addEventListener("resize", placeAboveConsole, { signal });
  window.addEventListener("gpp:log-resize", () => requestAnimationFrame(placeAboveConsole), { signal });
  if (consoleEl && typeof ResizeObserver !== "undefined") {
    const ro = new ResizeObserver(placeAboveConsole);
    ro.observe(consoleEl);
    signal.addEventListener("abort", () => ro.disconnect());
  }
  /* Schliessen beim Klick nach draussen: der Treffer wird am Ziel geprueft statt
     darauf zu bauen, dass jeder Klick bis document durchblubbert. Sonst haelt
     ein beliebiges stopPropagation auf der Seite — etwa am Log-Schalter — das
     Menue offen, waehrend das Dock unter dem Zeiger wegspringt. */
  document.addEventListener("click", event => { if (!dock.contains(event.target)) closeMenu(); }, { signal, capture: true });
  document.addEventListener("keydown", event => { if (event.key === "Escape") closeMenu(); }, { signal });

  /* Ein zweiter Aufruf fuer dasselbe Werkzeug raeumt den alten Stand ab —
     ohne das blieben Beobachter und Listener am entfernten Dock haengen. */
  dock.gppDispose = () => abbruch.abort();
  return { dock, trigger, menu, actions: actionButtons.map(item => item.action), placeAboveConsole, dispose: dock.gppDispose };
}

/* ---------- Hinweisbanner, wenn die Konfiguration fehlt ----------
   Die Tools halten keine eigenen AI-Felder mehr; fehlt der Key, muss der Weg
   zur config.html unmissverständlich sein. */
function gppConfigBanner(targetEl, opts = {}) {
  if (!targetEl) return null;
  const backend = gppCfg.get("ai:backend");
  const t = gppCfg.target(backend);
  const missing = [];
  if (!t.key) missing.push("API-Key");
  if (!t.model) missing.push("Modell");
  const el = document.createElement("div");
  el.id = "gpp-config-banner";
  el.style.cssText = "margin:10px 0;padding:10px 12px;border-radius:8px;font-size:12.5px;line-height:1.5;" +
    "border:1px solid rgba(255,180,80,.45);background:rgba(255,180,80,.10);color:inherit";
  if (missing.length) {
    el.innerHTML = `<b>AI-Konfiguration unvollständig</b> — es fehlt: ${missing.join(" und ")} für Backend „${backend}". ` +
      `Die Einstellungen liegen zentral in <a href="config.html" target="_blank" rel="noopener" style="color:inherit;font-weight:600">config.html</a>; ` +
      `deterministische Funktionen dieses Tools laufen auch ohne.`;
  } else if (opts.showWhenReady) {
    el.style.cssText = el.style.cssText.replace(/255,180,80/g, "120,220,160");
    el.innerHTML = `AI-Konfiguration aktiv: <b>${backend}</b> · <code>${t.model}</code> — ändern in ` +
      `<a href="config.html" target="_blank" rel="noopener" style="color:inherit;font-weight:600">config.html</a>.`;
  } else {
    return null;
  }
  const old = document.getElementById("gpp-config-banner");
  if (old) old.remove();
  targetEl.prepend(el);
  return el;
}
/* ---------- KI-Aufrufe, Chunking, Pool, Cache (v4) ----------
   Eine Backend-Weiche fuer alle Werkzeuge: Gemini nativ, OpenRouter und der
   eigene OpenAI-kompatible Endpoint aus config.html. Mit `schema` liefert
   gppAi.call() geparstes JSON (Structured Output), ohne Schema den
   Antworttext. Alles darueber — Prompts, Chunking, Pool, Cache — ist
   backend-agnostisch. Vor v4 trug jedes Werkzeug eine eigene Kopie dieser
   Schicht; der Nachweis-Abgleich im SSP-Editor (Issue #41) braucht dieselbe,
   also wandert sie hierher. Generator und Editor nutzen sie seit 4.1, die
   uebrigen Werkzeuge folgen.

   Bewusst KEINE Sampling-Parameter (temperature/top_p/top_k/candidate_count):
   auf Gemini 3.x abgekuendigt (HTTP 400), auf anderen Modellen wirkungslos —
   Determinismus kommt aus Prompt und Schema.

   Haken fuer die Werkzeuge:
     gppAi.log = (level, text) => …     Log-Konsole des Werkzeugs (info|ok|warn|err|debug)
     gppAi.onUsage = (usage, label, ms) Token-Statistik ({input, output, thoughts, cacheRead})
     gppAi.cancel.requested = true      stoppt Retry-Schleife und Pool vor dem naechsten Start
   Optionen von call(): schema, label, target {backend, key, model, baseUrl}
   (Vorgabe: gppCfg.target()), retries (Vorgabe run:retries), thinking
   (Vorgabe ai:thinking), title (X-Title bei OpenRouter), context:false
   unterdrueckt den Unternehmenskontext aus config.html. */
const GPP_AI_LABELS = { gemini: "Google Gemini", openrouter: "OpenRouter", openai: "OpenAI-kompatibel" };
const GPP_AI_THINKING = ["low", "medium", "high", "xhigh"];
/* Gemini kennt thinkingConfig.thinkingLevel (Gemini 4: low/medium/high, plus xhigh auf
   Hydrogen & Neon; "minimal" liefert auf Gemini 4 HTTP 400!), Chat-Completions reasoning.effort. */
const GPP_AI_EFFORT = { minimal: "low", low: "low", medium: "medium", high: "high", xhigh: "xhigh" };
const GPP_GEMINI_HOP_TIMEOUT_MS = 1200000; /* 20 min pro Hop fuer Long Decode laut Google-Doku */
const GPP_AI_CANCELLED = "Abgebrochen (Benutzerabbruch).";
const GPP_NUL = String.fromCharCode(0);

const gppAi = {
  log(level, text) {
    const f = level === "err" ? console.error : level === "warn" ? console.warn : console.log;
    f(`[gppAi ${level}] ${text}`);
  },
  onUsage: null,
  cancel: { requested: false },
  CANCELLED: GPP_AI_CANCELLED,

  label(backend) { return GPP_AI_LABELS[backend] || String(backend || "?"); },
  /* Ziel eines Aufrufs: ausdrueckliches target (Werkzeug mit eigenen Feldern)
     oder die zentrale Konfiguration. `provider` gilt als Alias fuer `backend`. */
  target(opts = {}) {
    const t = opts.target ? { ...opts.target } : gppCfg.target(opts.backend);
    if (!t.backend && t.provider) t.backend = t.provider;
    if (t.backend === "openai" && t.baseUrl == null) t.baseUrl = (gppCfg.get("ai:base:openai") || "").replace(/\/+$/, "");
    return t;
  },
  /* Konfigurationsfehler sind nicht retry-faehig — vor der Schleife pruefen. */
  check(t) {
    if (!t.backend || !GPP_AI_LABELS[t.backend]) throw new Error(`Unbekanntes KI-Backend "${t.backend || ""}".`);
    if (!t.key) throw new Error(`Kein API-Key für Backend ${this.label(t.backend)} — Einstellungen in config.html.`);
    if (!t.model) throw new Error(`Kein Modell gewählt für Backend ${this.label(t.backend)} — Einstellungen in config.html.`);
    if (t.backend === "openai" && !t.baseUrl) throw new Error("Keine Basis-URL für den OpenAI-kompatiblen Endpoint — Einstellungen in config.html.");
    return t;
  },
  thinking(opts = {}) {
    const raw = String(opts.thinking || gppCfg.get("ai:thinking") || "medium").toLowerCase();
    if (raw === "minimal" || raw === "off") return "low";
    if (raw === "max") return "xhigh";
    return GPP_AI_THINKING.includes(raw) ? raw : "medium";
  },
  /* Modell-sicheres Thinking-Level: xhigh existiert nur auf gemini-4-hydrogen
     und gemini-4-neon; auf Carbon und Gemini 3.x wird auf high geklemmt. */
  thinkingForModel(model, opts = {}) {
    const lvl = this.thinking(opts);
    const m = String(model || "").toLowerCase();
    if (lvl === "xhigh" && m !== "gemini-4-hydrogen" && m !== "gemini-4-neon") return "high";
    return lvl;
  },
  /* Kombiniertes Thinking+Output-Limit: Gemini 4 unterstuetzt bis 1048576 Tokens
     ueber Long Decode (continuationToken-Hops), Gemini 3.x maximal 65536.
     Auf gemini-4-carbon hat ein nicht-streamender REST-Einzelaufruf ein 32768-Cap
     und verlangt fuer >32768 den Long-Decode-Bereich (>65536). */
  maxOutputForModel(model, opts = {}) {
    const raw = opts.maxOutputTokens != null ? Number(opts.maxOutputTokens) : gppCfg.getNum("ai:maxoutput", 65536);
    const wanted = Number.isFinite(raw) ? Math.max(32768, Math.min(1048576, Math.round(raw))) : 65536;
    const m = String(model || "").toLowerCase();
    if (!m.startsWith("gemini-4-")) return Math.min(wanted, 65536);
    if (m.startsWith("gemini-4-carbon") && wanted > 32768 && wanted <= 65536) return 131072;
    return wanted;
  },
  retries(opts = {}) {
    const n = opts.retries != null ? Number(opts.retries) : gppCfg.getNum("run:retries", 2);
    return Number.isFinite(n) ? Math.max(0, Math.min(5, n)) : 2;
  },

  /* Rohe API-Fehlermeldungen koennen seitenlang sein — auf ~400 Zeichen kuerzen. */
  truncate(message) {
    const text = String(message ?? "").replace(/\s+/g, " ").trim();
    return text.length > 400 ? `${text.slice(0, 400)}…` : text;
  },
  /* Antwort kann bei CORS-/Proxy-Fehlern HTML statt JSON sein — dann den Text
     durchreichen statt am JSON-Parser zu scheitern. */
  async errorText(response) {
    try {
      const data = await response.clone().json();
      return this.truncate(data.error?.message || data.message || JSON.stringify(data));
    } catch (e) {
      try { return this.truncate(await response.text()); } catch (e2) { return `HTTP ${response.status}`; }
    }
  },
  /* JSON aus einer Modellantwort: Markdown-Zaeune abstreifen, notfalls das
     erste {…} herausschneiden. */
  parseJson(text) {
    const cleaned = String(text || "").trim().replace(/^```(?:json)?\s*/i, "").replace(/\s*```$/i, "");
    try {
      return JSON.parse(cleaned);
    } catch (firstError) {
      const start = cleaned.indexOf("{");
      const end = cleaned.lastIndexOf("}");
      if (start >= 0 && end > start) return JSON.parse(cleaned.slice(start, end + 1));
      throw firstError;
    }
  },
  /* HTTP-Referer ist bei OpenRouter optional; unter file:// ist der Origin
     "null" — dann weglassen statt Unsinn zu senden. */
  referer() {
    try {
      if (/^https?:$/.test(location.protocol) && location.origin && location.origin !== "null") return location.origin;
    } catch (e) { /* kein location */ }
    return "";
  },

  /* Ein Aufruf ohne Retry. */
  async callOnce(system, prompt, opts = {}) {
    const t = this.check(this.target(opts));
    const label = opts.label || "KI-Aufruf";
    const sys = opts.context === false ? String(system || "") : gppWithContext(system);
    this.log("info", `→ ${label} · Backend ${this.label(t.backend)} · Modell ${t.model} · ${(String(prompt).length / 1024).toFixed(1)} kB Prompt${opts.schema ? " · JSON-Schema" : ""}`);
    try {
      if (t.backend === "gemini") return await this._gemini(t, sys, String(prompt), opts, label);
      return await this._chat(t, sys, String(prompt), opts, label);
    } catch (e) {
      this.log("err", `${label} · ${this.label(t.backend)}/${t.model}: ${e.message}`);
      throw e;
    }
  },

  /* Retry mit exponentiellem Backoff (500 ms → 1 s → 2 s …), respektiert den Abbruch. */
  async call(system, prompt, opts = {}) {
    this.check(this.target(opts));
    const retries = this.retries(opts);
    const label = opts.label || "KI-Aufruf";
    let attempt = 0;
    while (true) {
      if (this.cancel.requested) throw new Error(GPP_AI_CANCELLED);
      const t0 = performance.now();
      try {
        const result = await this.callOnce(system, prompt, opts);
        this.log("ok", `${label} ← fertig in ${Math.round(performance.now() - t0)} ms`);
        return result;
      } catch (e) {
        attempt++;
        if (attempt > retries || this.cancel.requested) throw e;
        const wait = 500 * Math.pow(2, attempt - 1);
        this.log("warn", `${label}: Versuch ${attempt}/${retries} fehlgeschlagen — neuer Versuch in ${wait} ms`);
        await new Promise(r => setTimeout(r, wait));
      }
    }
  },

  _usage(usage, label, ms) {
    if (typeof this.onUsage === "function") { try { this.onUsage(usage, label, ms); } catch (e) { console.warn(e); } }
  },

  /* Gemeinsame Gemini-REST-Ausfuehrung inklusive Long-Decode-Schleife
     (Option 2 der offiziellen Google-Doku: solange finishReason === "CONTINUATION"
     und candidate.continuationToken gesetzt sind, wird exakt derselbe Request-Body
     zuzueglich top-level continuationToken erneut gesendet; leere Text-Hops waehrend
     reiner Thinking-Phasen sind normaler Fortschritt). */
  async _geminiRunHops(url, key, baseBody, retries, label) {
    const allParts = [];
    const sum = { input: 0, initialInput: 0, output: 0, thoughts: 0, cacheRead: 0, hops: 0 };
    let contToken = "";
    let lastCandidate = null;
    let lastData = null;
    const tStart = performance.now();

    while (true) {
      if (this.cancel.requested) throw new Error(GPP_AI_CANCELLED);
      const hopBody = contToken ? { ...baseBody, continuationToken: contToken } : baseBody;
      const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
      const timer = ctrl ? setTimeout(() => ctrl.abort(), GPP_GEMINI_HOP_TIMEOUT_MS) : null;
      let res;
      try {
        res = await this._fetchWithRetry(url, {
          method: "POST",
          headers: { "Content-Type": "application/json", "x-goog-api-key": key },
          body: JSON.stringify(hopBody),
          ...(ctrl ? { signal: ctrl.signal } : {}),
        }, retries, sum.hops ? `${label} Hop ${sum.hops + 1}` : label);
      } finally {
        if (timer) clearTimeout(timer);
      }
      if (!res.ok) return { ok: false, status: res.status, errorText: await this.errorText(res) };

      const data = await res.json();
      lastData = data;
      const um = data.usageMetadata || {};
      if (sum.hops === 0) sum.initialInput = um.promptTokenCount || 0;
      sum.hops++;
      sum.input += um.promptTokenCount || 0;
      sum.output += (um.candidatesTokenCount || 0) + (um.thoughtsTokenCount || 0);
      sum.thoughts += um.thoughtsTokenCount || 0;
      sum.cacheRead += um.cachedContentTokenCount || 0;

      const candidate = data.candidates?.[0];
      if (!candidate) {
        throw new Error(`Gemini hat keinen Antwortkandidaten geliefert (${data.promptFeedback?.blockReason || "keine Antwort"}).`);
      }
      lastCandidate = candidate;
      if (Array.isArray(candidate.content?.parts)) {
        allParts.push(...candidate.content.parts);
      }
      const nextToken = candidate.continuationToken || "";
      if (candidate.finishReason === "CONTINUATION" && nextToken) {
        contToken = nextToken;
        this.log("info", `${label}: Long-Decode Hop ${sum.hops} abgeschlossen (${sum.output} Tokens bisher) · setze fort …`);
        continue;
      }
      if (candidate.finishReason === "CONTINUATION" && !nextToken) {
        this.log("warn", `${label}: finishReason=CONTINUATION ohne continuationToken erhalten.`);
      }
      break;
    }

    return {
      ok: true,
      parts: allParts,
      candidate: lastCandidate,
      data: lastData,
      usage: sum,
      ms: performance.now() - tStart,
    };
  },

  /* Gemini nativ inkl. Long Decode bis 1M Tokens und Thought-Filterung (!p.thought). */
  async _gemini(t, system, prompt, opts, label) {
    const lvl = this.thinkingForModel(t.model, opts);
    const maxOut = this.maxOutputForModel(t.model, opts);
    const thinking = { thinkingConfig: { thinkingLevel: lvl } };
    const attempts = opts.schema
      ? [{ maxOutputTokens: maxOut, ...thinking, responseMimeType: "application/json", responseJsonSchema: opts.schema },
         { maxOutputTokens: maxOut, ...thinking, responseMimeType: "application/json", responseSchema: opts.schema }]
      : [{ maxOutputTokens: maxOut, ...thinking }, { maxOutputTokens: Math.min(maxOut, 65536) }];
    const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(t.model)}:generateContent`;
    let lastError = "";
    for (let i = 0; i < attempts.length; i++) {
      const body = { contents: [{ role: "user", parts: [{ text: prompt }] }] };
      if (system) body.system_instruction = { parts: [{ text: system }] };
      if (attempts[i]) body.generationConfig = attempts[i];
      const hopRes = await this._geminiRunHops(url, t.key, body, 0, label);
      if (hopRes.ok) {
        this._usage(hopRes.usage, label, hopRes.ms);
        if (hopRes.candidate.finishReason === "MAX_TOKENS") {
          throw new Error(`Gemini-Ausgabe wurde am Token-Limit (${maxOut}) abgeschnitten — in config.html unter Max. Output-Tokens erhöhen.`);
        }
        const text = hopRes.parts.filter(p => p && !p.thought && p.text).map(p => p.text).join("");
        return opts.schema ? this.parseJson(text) : text;
      }
      lastError = hopRes.errorText;
      if (hopRes.status !== 400 || i === attempts.length - 1) throw new Error(`Gemini API (${hopRes.status}): ${lastError}`);
      this.log("warn", `${label}: Anfrage-Variante ${i + 1} abgelehnt (400) — versuche Variante ${i + 2}`);
    }
    throw new Error(`Gemini API: ${lastError || "unbekannter Fehler"}`);
  },

  /* Chat-Completions-Form: OpenRouter und der eigene OpenAI-kompatible
     Endpoint. Mit Schema wird response_format json_schema (strict) verlangt;
     OpenRouter soll dann nur Provider ansteuern, die das einhalten. Lehnt ein
     eigener Endpoint response_format mit 400 ab, folgt ein Versuch ohne — das
     JSON kommt dann aus dem Text. */
  async _chat(t, system, prompt, opts, label) {
    const url = t.backend === "openrouter" ? "https://openrouter.ai/api/v1/chat/completions" : `${t.baseUrl}/chat/completions`;
    const messages = [];
    if (system) messages.push({ role: "system", content: system });
    messages.push({ role: "user", content: prompt });
    const headers = { "Content-Type": "application/json", "Authorization": `Bearer ${t.key}` };
    if (t.backend === "openrouter") {
      headers["X-Title"] = opts.title || (typeof document !== "undefined" && document.title) || "GS++ OSCAL Tools";
      const ref = this.referer();
      if (ref) headers["HTTP-Referer"] = ref;
    }
    const variants = opts.schema && t.backend === "openai" ? [true, false] : [true];
    let lastError = "";
    for (let i = 0; i < variants.length; i++) {
      const withSchema = Boolean(opts.schema) && variants[i];
      const body = { model: t.model, messages };
      if (withSchema) {
        body.response_format = { type: "json_schema", json_schema: { name: "gpp_result", strict: true, schema: opts.schema } };
        if (t.backend === "openrouter") body.provider = { require_parameters: true };
      }
      if (t.backend === "openrouter") body.reasoning = { effort: GPP_AI_EFFORT[this.thinking(opts)] };
      const t0 = performance.now();
      const response = await fetch(url, { method: "POST", headers, body: JSON.stringify(body) });
      if (!response.ok) {
        lastError = await this.errorText(response);
        if (withSchema && response.status === 400 && i < variants.length - 1) {
          this.log("warn", `${label}: response_format abgelehnt (400) — Versuch ohne Schema, JSON aus dem Text`);
          continue;
        }
        throw new Error(`${this.label(t.backend)} API (${response.status}): ${lastError}`);
      }
      const data = await response.json();
      // Provider-Fehler kommen bei OpenRouter auch mit HTTP 200 im Body.
      if (data.error) throw new Error(`${this.label(t.backend)} API: ${this.truncate(data.error.message || JSON.stringify(data.error))}`);
      const usage = data.usage || {};
      this._usage({
        input: usage.prompt_tokens || 0,
        output: usage.completion_tokens || 0,
        thoughts: usage.completion_tokens_details?.reasoning_tokens || 0,
        cacheRead: usage.prompt_tokens_details?.cached_tokens || 0,
      }, label, performance.now() - t0);
      const choice = data.choices?.[0];
      if (!choice) throw new Error(`${this.label(t.backend)} hat keinen Antwortkandidaten geliefert.`);
      if (choice.finish_reason === "length") throw new Error(`${this.label(t.backend)}-Ausgabe wurde wegen des Token-Limits abgeschnitten.`);
      const text = String(choice.message?.content ?? "");
      if (!opts.schema) return text;
      if (!text.trim()) throw new Error(`${this.label(t.backend)} hat keine auswertbare Antwort geliefert.`);
      return this.parseJson(text);
    }
    throw new Error(`${this.label(t.backend)} API: ${lastError || "unbekannter Fehler"}`);
  },

  /* Mehrrunden-Chat mit Werkzeugaufrufen (Browser-MCP fuer gpp-agent.js).
     Unterstuetzt:
       1. Gemini nativ: tools[{functionDeclarations}] + Erhalt aller model-parts
          inkl. thoughtSignature ueber Runden hinweg; KEIN Google-Search-Grounding
          (bricht functionDeclarations mit HTTP 400 und unterlaeuft Katalog-Pins).
       2. OpenRouter & eigener OpenAI-Endpoint: tools[{type:"function"}] + role:"tool".
       3. Automatischer JSON-ReAct-Fallback, falls ein lokaler OpenAI-Endpoint
          das tools-Feld mit HTTP 400 ablehnt.
     Transiente Fehler (429, 5xx, Netzwerk) werden bis run:retries (max. 5) mit
     Backoff wiederholt; permanente Fehler (401/403/404) werfen sofort. */
  _isTransientStatus(status) {
    return status === 408 || status === 429 || (status >= 500 && status <= 599);
  },
  async _fetchWithRetry(url, init, retries, label) {
    const f = this._fetch || fetch;
    let attempt = 0;
    while (true) {
      if (this.cancel.requested) throw new Error(GPP_AI_CANCELLED);
      let response;
      try {
        response = await f(url, init);
      } catch (netErr) {
        if (this.cancel.requested) throw new Error(GPP_AI_CANCELLED);
        attempt++;
        if (attempt > retries) throw new Error(`Netzwerkfehler (${label}): ${this.truncate(netErr && netErr.message || netErr)}`);
        const wait = 500 * Math.pow(2, attempt - 1);
        this.log("warn", `${label}: Netzwerkfehler (${attempt}/${retries}) · neuer Versuch in ${wait} ms`);
        await new Promise(r => setTimeout(r, wait));
        continue;
      }
      if (!this._isTransientStatus(response.status) || attempt >= retries) return response;
      attempt++;
      const wait = 500 * Math.pow(2, attempt - 1);
      this.log("warn", `${label}: HTTP ${response.status} (${attempt}/${retries}) · neuer Versuch in ${wait} ms`);
      await new Promise(r => setTimeout(r, wait));
    }
  },
  async _runToolBatch(calls, toolMap, ctx, onToolCall, round) {
    const out = new Array(calls.length);
    const execOne = async (call, idx) => {
      const def = toolMap.get(call.name);
      const t0 = performance.now();
      if (onToolCall) {
        try { onToolCall({ phase: "start", round, index: idx, name: call.name, mode: def ? def.mode : "unknown", args: call.args }); } catch (e) {}
      }
      let result;
      if (!def) {
        result = { ok: false, error: `Unbekanntes Werkzeug "${call.name}". Verfügbar: ${[...toolMap.keys()].join(", ")}` };
      } else {
        try {
          result = await def.execute(call.args || {}, ctx);
        } catch (e) {
          this.log("warn", `Tool ${call.name} fehlgeschlagen: ${e && e.message || e}`);
          result = { ok: false, error: String((e && e.message) || e) };
        }
      }
      const ms = Math.round(performance.now() - t0);
      if (onToolCall) {
        try { onToolCall({ phase: "done", round, index: idx, name: call.name, mode: def ? def.mode : "unknown", args: call.args, result, ms }); } catch (e) {}
      }
      out[idx] = { id: call.id, name: call.name, output: (result && typeof result === "object") ? result : { result } };
    };
    /* Lese- und Vorschlags-Tools laufen parallel; UI-Steuerung (Navigation vor
       Filter) laeuft strikt in Aufrufreihenfolge. */
    const nonUi = [], ui = [];
    calls.forEach((c, i) => {
      const def = toolMap.get(c.name);
      if (def && def.mode === "ui") ui.push([c, i]);
      else nonUi.push([c, i]);
    });
    if (nonUi.length) await Promise.all(nonUi.map(([c, i]) => execOne(c, i)));
    for (const [c, i] of ui) await execOne(c, i);
    return out;
  },
  async chatWithTools(system, history, tools = [], opts = {}) {
    const t = this.check(this.target(opts));
    const retries = this.retries(opts);
    const maxRounds = Math.max(1, Math.min(Number(opts.maxRounds) || 6, 10));
    const label = opts.label || "Assistent";
    const sys = opts.context === false ? String(system || "") : gppWithContext(system);
    const toolMap = new Map((tools || []).map(tl => [tl.name, tl]));
    const totals = { calls: 0, input: 0, output: 0, thoughts: 0, cacheRead: 0, ms: 0, toolCalls: 0, mode: t.backend };
    const addUsage = (u, dt) => {
      totals.calls++;
      totals.input += u.input || 0;
      totals.output += u.output || 0;
      totals.thoughts += u.thoughts || 0;
      totals.cacheRead += u.cacheRead || 0;
      totals.ms += Math.round(dt || 0);
      this._usage(u, label, dt);
    };
    const normHistory = (history || []).map(m => ({
      role: m.role === "assistant" ? "assistant" : "user",
      content: String(m.content ?? ""),
    }));

    if (t.backend === "gemini") {
      const contents = normHistory.map(m => ({
        role: m.role === "assistant" ? "model" : "user",
        parts: [{ text: m.content }],
      }));
      const gemDecls = tools.map(tl => ({
        name: tl.name,
        description: tl.description,
        parameters: tl.parameters,
      }));
      let allowThinking = true;
      const maxOut = this.maxOutputForModel(t.model, opts);
      const lvl = this.thinkingForModel(t.model, opts);
      const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(t.model)}:generateContent`;
      for (let round = 0; round <= maxRounds; round++) {
        if (this.cancel.requested) throw new Error(GPP_AI_CANCELLED);
        const forceFinal = round === maxRounds || !gemDecls.length;
        let reqContents = contents;
        if (forceFinal && round === maxRounds && contents.length) {
          const finalInstruction = { text: "Fasse die Antwort jetzt abschließend auf Basis der vorliegenden Werkzeugdaten zusammen, ohne weitere Werkzeuge aufzurufen." };
          const last = contents[contents.length - 1];
          /* Rollen-Alternierung wahren: endet contents bereits auf role:"user"
             (durch functionResponse), wird der Text-Part an denselben Turn gehaengt
             statt zwei aufeinanderfolgende user-Turns zu senden (HTTP 400). */
          reqContents = last && last.role === "user"
            ? contents.slice(0, -1).concat([{ role: "user", parts: (last.parts || []).concat([finalInstruction]) }])
            : contents.concat([{ role: "user", parts: [finalInstruction] }]);
        }
        let hopRes = null;
        for (let variant = 0; variant < (allowThinking ? 2 : 1); variant++) {
          const useThink = allowThinking && variant === 0;
          const body = {
            contents: reqContents,
            generationConfig: useThink
              ? { maxOutputTokens: maxOut, thinkingConfig: { thinkingLevel: lvl } }
              : { maxOutputTokens: Math.min(maxOut, 65536) },
          };
          if (sys) body.system_instruction = { parts: [{ text: sys }] };
          /* WICHTIG fuer implizites Prefix-Caching & Protokolltreue: tools bleiben
             auch auf forceFinal im Body, und mode:"NONE" unterbindet weitere Calls. */
          if (gemDecls.length) {
            body.tools = [{ functionDeclarations: gemDecls }];
            if (forceFinal) body.toolConfig = { functionCallingConfig: { mode: "NONE" } };
          }
          hopRes = await this._geminiRunHops(url, t.key, body, retries, `${label} R${round + 1}`);
          if (hopRes.ok) break;
          if (hopRes.status === 400 && useThink) {
            allowThinking = false;
            this.log("warn", `${label}: thinkingConfig abgelehnt (400) · wiederhole ohne thinkingConfig`);
            continue;
          }
          throw new Error(`Gemini API (${hopRes.status}): ${hopRes.errorText}`);
        }
        addUsage(hopRes.usage, hopRes.ms);
        if (hopRes.candidate.finishReason === "MAX_TOKENS") {
          throw new Error(`Gemini-Ausgabe wurde am Token-Limit (${maxOut}) abgeschnitten — in config.html unter Max. Output-Tokens erhöhen.`);
        }
        const parts = hopRes.parts;
        const fCalls = !forceFinal ? parts.filter(p => p && p.functionCall) : [];
        if (!fCalls.length) {
          const text = parts.filter(p => p && !p.thought && p.text).map(p => p.text).join("");
          return { text, usage: totals };
        }
        if (this.cancel.requested) throw new Error(GPP_AI_CANCELLED);
        totals.toolCalls += fCalls.length;
        /* Alle Original-Parts (inkl. thoughtSignature bei Gemini 3/4) im model-Turn bewahren! */
        contents.push({ role: "model", parts });
        const batch = fCalls.map((p, idx) => ({
          id: `gem-${round}-${idx}`,
          name: p.functionCall.name,
          args: p.functionCall.args || {},
        }));
        const results = await this._runToolBatch(batch, toolMap, opts.toolContext || {}, opts.onToolCall, round + 1);
        contents.push({
          role: "user",
          parts: results.map(r => ({ functionResponse: { name: r.name, response: r.output } })),
        });
      }
      throw new Error(`${label}: Maximale Werkzeugrunden (${maxRounds}) überschritten.`);
    }

    /* OpenRouter & eigener OpenAI-kompatibler Endpoint */
    const url = t.backend === "openrouter" ? "https://openrouter.ai/api/v1/chat/completions" : `${t.baseUrl}/chat/completions`;
    const headers = { "Content-Type": "application/json", "Authorization": `Bearer ${t.key}` };
    if (t.backend === "openrouter") {
      headers["X-Title"] = opts.title || (typeof document !== "undefined" && document.title) || "GS++ OSCAL Tools";
      const ref = this.referer();
      if (ref) headers["HTTP-Referer"] = ref;
    }
    const oaiTools = tools.map(tl => ({
      type: "function",
      function: { name: tl.name, description: tl.description, parameters: tl.parameters },
    }));
    const messages = [];
    if (sys) messages.push({ role: "system", content: sys });
    normHistory.forEach(m => messages.push({ role: m.role, content: m.content }));

    for (let round = 0; round <= maxRounds; round++) {
      if (this.cancel.requested) throw new Error(GPP_AI_CANCELLED);
      const forceFinal = round === maxRounds || !oaiTools.length;
      const reqMsgs = forceFinal && round === maxRounds
        ? messages.concat([{ role: "user", content: "Fasse die Antwort jetzt abschließend auf Basis der vorliegenden Werkzeugdaten zusammen." }])
        : messages;
      const body = { model: t.model, messages: reqMsgs };
      /* Enthielt der Verlauf bereits tool_calls / role:"tool", verlangen OpenAI und
         OpenRouter weiterhin body.tools im Request (sonst HTTP 400). tool_choice:"none"
         unterbindet auf der Abschlussrunde weitere Tool-Aufrufe. */
      if (oaiTools.length && (!forceFinal || round > 0)) {
        body.tools = oaiTools;
        body.tool_choice = forceFinal ? "none" : "auto";
      }
      if (t.backend === "openrouter") body.reasoning = { effort: GPP_AI_EFFORT[this.thinking(opts)] };
      const t0 = performance.now();
      const res = await this._fetchWithRetry(url, { method: "POST", headers, body: JSON.stringify(body) }, retries, `${label} R${round + 1}`);
      const dt = performance.now() - t0;
      if (!res.ok) {
        const errMsg = await this.errorText(res);
        if (res.status === 400 && !forceFinal && t.backend === "openai" && round === 0) {
          this.log("warn", `${label}: Endpoint lehnt native tools ab (400) · Wechsel auf JSON-ReAct-Fallback`);
          totals.mode = "openai-react";
          return await this._chatReActFallback(t, sys, normHistory, tools, toolMap, opts, label, totals, addUsage);
        }
        throw new Error(`${this.label(t.backend)} API (${res.status}): ${errMsg}`);
      }
      const data = await res.json();
      if (data.error) throw new Error(`${this.label(t.backend)} API: ${this.truncate(data.error.message || JSON.stringify(data.error))}`);
      const usage = data.usage || {};
      addUsage({
        input: usage.prompt_tokens || 0,
        output: usage.completion_tokens || 0,
        thoughts: usage.completion_tokens_details?.reasoning_tokens || 0,
        cacheRead: usage.prompt_tokens_details?.cached_tokens || 0,
      }, dt);
      const choice = data.choices?.[0];
      if (!choice) throw new Error(`${this.label(t.backend)} hat keinen Antwortkandidaten geliefert.`);
      if (choice.finish_reason === "length") throw new Error(`${this.label(t.backend)}-Ausgabe wurde wegen des Token-Limits abgeschnitten.`);
      const msg = choice.message || {};
      const tCalls = !forceFinal && Array.isArray(msg.tool_calls) ? msg.tool_calls : [];
      if (!tCalls.length) {
        return { text: String(msg.content ?? ""), usage: totals };
      }
      if (this.cancel.requested) throw new Error(GPP_AI_CANCELLED);
      totals.toolCalls += tCalls.length;
      const assistantTurn = { role: "assistant", content: msg.content ?? null, tool_calls: tCalls };
      if (msg.reasoning_details) assistantTurn.reasoning_details = msg.reasoning_details;
      messages.push(assistantTurn);
      const batch = tCalls.map((tc, idx) => {
        let parsedArgs = {};
        try { parsedArgs = tc.function?.arguments ? JSON.parse(tc.function.arguments) : {}; }
        catch (e) { parsedArgs = { _raw: tc.function?.arguments || "" }; }
        return { id: tc.id || `tc-${round}-${idx}`, name: tc.function?.name || "", args: parsedArgs };
      });
      const results = await this._runToolBatch(batch, toolMap, opts.toolContext || {}, opts.onToolCall, round + 1);
      results.forEach(r => {
        messages.push({ role: "tool", tool_call_id: r.id, content: JSON.stringify(r.output) });
      });
    }
    throw new Error(`${label}: Maximale Werkzeugrunden (${maxRounds}) überschritten.`);
  },
  async _chatReActFallback(t, sys, normHistory, tools, toolMap, opts, label, totals, addUsage) {
    const reactSchema = {
      type: "object",
      properties: {
        action: { type: "string", enum: ["call_tool", "final_answer"] },
        tool_name: { type: "string" },
        tool_args_json: { type: "string" },
        answer_markdown: { type: "string" },
      },
      required: ["action", "tool_name", "tool_args_json", "answer_markdown"],
      additionalProperties: false,
    };
    const cat = tools.map(tl => `- ${tl.name}: ${tl.description} | Schema: ${JSON.stringify(tl.parameters)}`).join("\n");
    const reactSys = `${sys}\n\nAntworte strikt als JSON {action, tool_name, tool_args_json, answer_markdown}. Fuer einen Werkzeugaufruf setze action="call_tool", tool_name und tool_args_json (JSON-Objekt als String). Fuer die Endantwort setze action="final_answer" und answer_markdown.\nVerfuegbare Werkzeuge:\n${cat}`;
    let transcript = normHistory.map(m => `[${m.role.toUpperCase()}]\n${m.content}`).join("\n\n");
    const maxRounds = Math.max(1, Math.min(Number(opts.maxRounds) || 6, 10));
    const retries = this.retries(opts);
    const url = `${t.baseUrl}/chat/completions`;
    const headers = { "Content-Type": "application/json", "Authorization": `Bearer ${t.key}` };

    for (let round = 0; round <= maxRounds; round++) {
      if (this.cancel.requested) throw new Error(GPP_AI_CANCELLED);
      const promptText = round === maxRounds
        ? `${transcript}\n\n[SYSTEM]\nKeine weiteren Werkzeugaufrufe: setze jetzt zwingend action="final_answer" und schreibe die Antwort in answer_markdown.`
        : transcript;
      let step = null;
      const variants = [true, false];
      for (let v = 0; v < variants.length; v++) {
        const body = { model: t.model, messages: [{ role: "system", content: reactSys }, { role: "user", content: promptText }] };
        if (variants[v]) body.response_format = { type: "json_schema", json_schema: { name: "gpp_result", strict: true, schema: reactSchema } };
        const t0 = performance.now();
        const res = await this._fetchWithRetry(url, { method: "POST", headers, body: JSON.stringify(body) }, retries, `${label} ReAct R${round + 1}`);
        const dt = performance.now() - t0;
        if (!res.ok) {
          const errMsg = await this.errorText(res);
          if (variants[v] && res.status === 400 && v < variants.length - 1) continue;
          throw new Error(`${this.label(t.backend)} API (${res.status}): ${errMsg}`);
        }
        const data = await res.json();
        if (data.error) throw new Error(`${this.label(t.backend)} API: ${this.truncate(data.error.message || JSON.stringify(data.error))}`);
        const usage = data.usage || {};
        if (addUsage) {
          addUsage({
            input: usage.prompt_tokens || 0,
            output: usage.completion_tokens || 0,
            thoughts: usage.completion_tokens_details?.reasoning_tokens || 0,
            cacheRead: usage.prompt_tokens_details?.cached_tokens || 0,
          }, dt);
        }
        const rawText = String(data.choices?.[0]?.message?.content ?? "");
        step = this.parseJson(rawText);
        break;
      }
      if (!step || step.action === "final_answer" || round === maxRounds) {
        return { text: String((step && step.answer_markdown) || ""), usage: totals };
      }
      if (this.cancel.requested) throw new Error(GPP_AI_CANCELLED);
      let args = {};
      try { args = step.tool_args_json ? JSON.parse(step.tool_args_json) : {}; } catch (e) {}
      totals.toolCalls++;
      const res = await this._runToolBatch([{ id: `react-${round}`, name: step.tool_name, args }], toolMap, opts.toolContext || {}, opts.onToolCall, round + 1);
      transcript += `\n\n[TOOL_CALL ${step.tool_name}]\n${JSON.stringify(args)}\n[TOOL_RESULT ${step.tool_name}]\n${JSON.stringify(res[0].output)}`;
    }
    return { text: "", usage: totals };
  },

  /* Text nach Zeichen zerlegen, moeglichst an Absatz- oder Zeilengrenzen
     (nicht vor 65 % der Zielgroesse). Vorgabe: run:chunkchars. */
  chunk(text, maxChars) {
    const max = Math.max(500, Number(maxChars) || gppCfg.getNum("run:chunkchars", 28000));
    const s = String(text || "");
    const chunks = [];
    let offset = 0;
    while (offset < s.length) {
      let end = Math.min(offset + max, s.length);
      if (end < s.length) {
        const candidate = Math.max(s.lastIndexOf("\n\n", end), s.lastIndexOf("\n", end));
        if (candidate > offset + Math.floor(max * 0.65)) end = candidate;
      }
      const piece = s.slice(offset, end).trim();
      if (piece) chunks.push(piece);
      offset = end;
    }
    return chunks;
  },

  /* Cache-Schluessel aus beliebigen Teilen (Backend, Modell, Prompt, Text …). */
  async cacheKey(parts) {
    const payload = (parts || []).map(p => String(p ?? "")).join(GPP_NUL);
    try { return await gppSha256(payload); } catch (e) { /* kein WebCrypto */ }
    let hash = 5381;
    for (let i = 0; i < payload.length; i++) hash = ((hash << 5) + hash + payload.charCodeAt(i)) >>> 0;
    return `djb2-${hash.toString(16)}-${payload.length}`;
  },

  /* Fuehrt tasks (Array von () => Promise) mit hoechstens limit gleichzeitig
     aus. Warm-then-Fan-out fuer implizites Prefix-Caching (Gemini 4: 95 % Rabatt
     ab 4.096 Tokens): bei >1 Task und >1 Worker laeuft Element 0 zuerst allein
     durch und waermt den KV-Prefix-Cache, bevor der parallele Pool oeffnet. */
  async pool(tasks, limit, onProgress, opts = {}) {
    if (!tasks.length) return [];
    const results = new Array(tasks.length);
    let done = 0, next = 0;
    const workerCount = Math.max(1, Math.min(Number(limit) || 1, tasks.length));
    const runItem = async (index) => {
      if (this.cancel.requested) {
        results[index] = { cancelled: true };
      } else {
        try { results[index] = await tasks[index](); }
        catch (e) { results[index] = { error: e }; }
      }
      done++;
      if (onProgress) onProgress(done, tasks.length);
    };
    if (tasks.length > 1 && workerCount > 1 && opts.warmFirst !== false) {
      next = 1;
      await runItem(0);
    }
    const workers = Array.from({ length: Math.min(workerCount, tasks.length - next) }, async () => {
      while (next < tasks.length) {
        const index = next++;
        await runItem(index);
      }
    });
    await Promise.all(workers);
    for (let i = 0; i < results.length; i++) if (results[i] === undefined) results[i] = { cancelled: true };
    return results;
  },
  /* Fehler- und Abbruchmeldungen eines Pool-Laufs als lesbare Zeilen. */
  problems(results, describe) {
    const out = [];
    (results || []).forEach((r, i) => {
      if (r && r.error) out.push(`${describe(i)}: ${r.error.message}`);
      else if (r && r.cancelled) out.push(`${describe(i)}: abgebrochen`);
    });
    return out;
  },

  /* Ergebnis-Cache in IndexedDB (gpp-ai-cache/results): Schluessel aus
     cacheKey(), Wert beliebiges JSON. Wiederholungslaeufe nach Abbruch oder
     Prompt-Feinschliff kosten so nur die fehlenden Aufrufe. Fehler im Cache
     brechen nie einen Lauf ab — dann wird eben neu gerechnet. */
  cache: {
    open() {
      return new Promise((resolve, reject) => {
        if (typeof indexedDB === "undefined") return reject(new Error("IndexedDB nicht verfügbar."));
        const req = indexedDB.open("gpp-ai-cache", 1);
        req.onupgradeneeded = () => { if (!req.result.objectStoreNames.contains("results")) req.result.createObjectStore("results", { keyPath: "id" }); };
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => reject(req.error || new Error("KI-Cache konnte nicht geöffnet werden."));
      });
    },
    async run(mode, fn) {
      const db = await this.open();
      try {
        return await new Promise((resolve, reject) => {
          const tx = db.transaction("results", mode);
          const r = fn(tx.objectStore("results"));
          r.onsuccess = () => resolve(r.result);
          r.onerror = () => reject(r.error || new Error("KI-Cache: Operation fehlgeschlagen."));
        });
      } finally { db.close(); }
    },
    async get(id) { try { const rec = await this.run("readonly", s => s.get(id)); return rec ? rec.value : undefined; } catch (e) { console.warn(e); return undefined; } },
    async put(id, value, meta = {}) { try { await this.run("readwrite", s => s.put({ id, value, ...meta, cachedAt: new Date().toISOString() })); } catch (e) { console.warn(e); } },
    async clear() { try { await this.run("readwrite", s => s.clear()); } catch (e) { console.warn(e); } },
  },
};

/* ---------- Text aus Dateien (v4) ----------
   PDF (pdf.js), DOCX (mammoth), Text, Markdown, CSV, JSON, XML, HTML. Die
   beiden Bibliotheken kommen erst bei Bedarf vom CDN — die Seiten tragen keine
   Script-Tags mehr dafuer, und wer nie ein PDF laedt, laedt auch pdf.js nie.
   Unter file:// funktioniert das Nachladen wie ein normales Script-Tag.
   pageMarkers:true setzt vor jede PDF-Seite "[Seite n]", damit ein Modell
   Fundstellen nennen kann (Nachweis-Abgleich im Editor); der Generator laesst
   es aus, sonst aenderten sich seine Chunk-Cache-Schluessel. */
const _GPP_OSCAL_VALIDATE_LIB = {
  ready: () => typeof window !== "undefined" && !!window.gppOscalValidate,
  src: () => _GPP_CORE_BASE_URL + "gpp-oscal-validate.js?v=" + GPP_CORE_VERSION,
  local: true,
};
/* Externe CDN-Bibliotheken (jede MUSS integrity + SHA-384 fuer SRI tragen, Test #2). */
const GPP_LIBS = {
  pdfjs: {
    ready: () => typeof window !== "undefined" && !!window.pdfjsLib,
    src: "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js",
    integrity: "sha384-/1qUCSGwTur9vjf/z9lmu/eCUYbpOTgSjmpbMQZ1/CtX2v/WcAIKqRv+U1DUCG6e",
    after: () => { window.pdfjsLib.GlobalWorkerOptions.workerSrc = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js"; },
  },
  mammoth: {
    ready: () => typeof window !== "undefined" && !!window.mammoth,
    src: "https://cdnjs.cloudflare.com/ajax/libs/mammoth/1.8.0/mammoth.browser.min.js",
    integrity: "sha384-/cXAMbzovUIKbBERjPmR3SnPTh8siWr5lsvFYj1Uq4XP0yaJUZJmsh0YXyGv5P0y",
  },
};
/* Lokale Lazy-Load-Module im selben App-Ordner (ohne crossOrigin="anonymous", damit file:// funktioniert). */
const GPP_LOCAL_LIBS = {
  oscalValidate: _GPP_OSCAL_VALIDATE_LIB,
  "gpp-oscal-validate.js": _GPP_OSCAL_VALIDATE_LIB,
};
const _gppLibPending = new Map();
function gppLoadLib(name) {
  const lib = Object.prototype.hasOwnProperty.call(GPP_LOCAL_LIBS, name)
    ? GPP_LOCAL_LIBS[name]
    : (Object.prototype.hasOwnProperty.call(GPP_LIBS, name) ? GPP_LIBS[name] : null);
  if (!lib) return Promise.reject(new Error(`Unbekannte Bibliothek: ${name}`));
  if (lib.ready()) {
    if (!lib.done && lib.after) { lib.after(); lib.done = true; }
    return Promise.resolve();
  }
  const key = lib === _GPP_OSCAL_VALIDATE_LIB ? "oscalValidate" : name;
  if (_gppLibPending.has(key)) return _gppLibPending.get(key);
  const srcUrl = typeof lib.src === "function" ? lib.src() : lib.src;
  const p = new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = srcUrl; s.async = true;
    /* Lokale Skripte im App-Ordner OHNE crossOrigin="anonymous" laden, damit
       file:// (opaker "null"-Origin) nicht an CORS scheitert (F1). */
    if (lib.integrity && !lib.local) { s.integrity = lib.integrity; s.crossOrigin = "anonymous"; }
    s.onload = () => { try { if (lib.after) lib.after(); lib.done = true; resolve(); } catch (e) { reject(e); } };
    s.onerror = () => {
      _gppLibPending.delete(key);
      reject(new Error(lib.local
        ? `${name} konnte nicht geladen werden (${srcUrl}) — bitte prüfen, ob die Datei im App-Ordner liegt.`
        : `${name} konnte nicht vom CDN geladen werden (${srcUrl}) — Netzwerk oder Adblocker prüfen.`));
    };
    document.head.appendChild(s);
  });
  _gppLibPending.set(key, p);
  return p;
}

async function gppDocText(file, opts = {}) {
  const ext = (String(file.name || "").split(".").pop() || "").toLowerCase();
  const type = String(file.type || "");
  let text;
  if (ext === "pdf" || type === "application/pdf") {
    await gppLoadLib("pdfjs");
    const pdf = await window.pdfjsLib.getDocument({ data: await file.arrayBuffer() }).promise;
    const pages = [];
    for (let n = 1; n <= pdf.numPages; n++) {
      const page = await pdf.getPage(n);
      const content = await page.getTextContent();
      const body = content.items.map(item => item.str).join(" ");
      pages.push(opts.pageMarkers ? `[Seite ${n}]\n${body}` : body);
    }
    text = pages.join("\n\n");
  } else if (ext === "docx" || type === "application/vnd.openxmlformats-officedocument.wordprocessingml.document") {
    await gppLoadLib("mammoth");
    text = (await window.mammoth.extractRawText({ arrayBuffer: await file.arrayBuffer() })).value;
  } else {
    const raw = await file.text();
    const noBom = raw.charCodeAt(0) === 0xFEFF ? raw.slice(1) : raw;
    if (ext === "json") {
      try { text = JSON.stringify(JSON.parse(noBom), null, 2); } catch (e) { text = raw; }
    } else if (["html", "htm", "xml"].includes(ext)) {
      const parsed = new DOMParser().parseFromString(noBom, ext === "xml" ? "application/xml" : "text/html");
      text = parsed.documentElement?.textContent || raw;
    } else {
      text = raw;
    }
  }
  return String(text || "").split(GPP_NUL).join("").trim();
}
/* ---------- gppMappings: zentrale Multi-Standard-Mapping-Anzeige (v4.3) ----------
   EIN Ort für das Laden und Darstellen aller Mappings GS++-Control → Fremdstandard.
   Vorher trugen Viewer, Prüfung AP/AR, SSP ausfüllen und SSP-Generator je eine
   eigene Kopie von buildEd23MapFromOscal / buildBsiItgsMapFromOscal / loadED23Map /
   renderED23Table / showED23. Jetzt rufen alle vier nur noch
     gppMappings.renderControlBar(controlId, options)
   und bekommen eine kompakte Pill-Leiste [ED23] [ISO 27001/2] [C5:2026] [ENISA NIS2]
   mit Treffer-Badges und umschaltbarer Tabelle direkt unter dem Control.

   Datenquellen (alle über gppSource, also Release-Manifest bzw. Experten-Override):
     ed23        ed23-anforderungen (Quelle „Tool") + itgs-gspp-mapping (Quelle „BSI",
                 amtliches ITGS→GS++-Mapping, für die Anzeige invertiert)
     iso27001    iso27001-mapping  — ausschließlich die eigene Hilfsdatei
     c5          c5-mapping        (+ c5-katalog für den Originaltext, erst bei Klick)
     enisa-nis2  enisa-nis2-mapping (+ enisa-nis2-katalog für Originaltext & Guidance)

   Regeln:
   - Lazy: geladen wird beim ersten Öffnen oder über prefetch() (nicht blockierend).
     Fehlt eine Datei (404, noch nicht generiert, offline), zeigt die Registerkarte
     „Mapping-Datei noch nicht geladen / nicht vorhanden" — kein Wurf, kein Startabbruch.
   - XSS: JEDE Zeichenkette aus JSON (IDs, Labels, Relation, Begründung, Katalogtexte)
     läuft durch gppEsc bzw. wird per textContent gesetzt. Kein rohes innerHTML mit Daten.
   - relationship beschreibt immer die GS++-Maßnahme relativ zum Ziel. */
const gppEsc = gppEscapeHtml;

const GPP_MAPPING_REL_HINT = {
  "equal-to": "identisch",
  "equivalent-to": "inhaltlich gleichwertig",
  "subset-of": "GS++-Maßnahme ist Teilmenge — das Ziel fordert mehr",
  "superset-of": "GS++-Maßnahme geht über das Ziel hinaus",
  "intersects-with": "überschneidet sich teilweise",
};
const GPP_MAPPING_TOOLS_REPO = "NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools";
/* Für die Pin-Übersicht in config.html; default-URL = Tools-Commit des ersten Manifests. */
const GPP_MAPPING_SOURCES = [
  { id: "ed23-anforderungen", label: "G++/ED23 Anforderungen (Hilfsdatei)", path: "hilfsdateien/gpp_ed23_anforderungen.json" },
  { id: "iso27001-mapping", label: "G++ → ISO/IEC 27001/27002:2022 Mapping (Hilfsdatei)", path: "hilfsdateien/gpp_iso27001_2022_mapping.json" },
  { id: "c5-mapping", label: "G++ → BSI C5:2026 Mapping (Hilfsdatei)", path: "hilfsdateien/gpp_c5_2026_mapping.json" },
  { id: "enisa-nis2-mapping", label: "G++ → ENISA NIS2 Mapping (Hilfsdatei)", path: "hilfsdateien/gpp_enisa_nis2_mapping.json" },
  { id: "c5-katalog", label: "BSI C5:2026 Katalog", path: "kataloge/c5-2026-oscal-catalog.json" },
  { id: "enisa-nis2-katalog", label: "ENISA NIS2 Katalog (DVO (EU) 2024/2690 + ENISA Guidance)", path: "kataloge/enisa-nis2-2024-2690-oscal-catalog.json" },
];
const GPP_MAPPING_MISSING_TEXT = "Mapping-Datei noch nicht geladen / nicht vorhanden";

const GPP_MAPPING_STANDARDS = [
  { id: "ed23", pill: "ED23", name: "BSI IT-Grundschutz Edition 2023",
    title: "BSI IT-Grundschutz Edition 2023 – passende Anforderungen",
    target: "ED23-Anforderung", empty: "Keine passenden BSI ED23-Anforderungen hinterlegt." },
  { id: "iso27001", pill: "ISO 27001/2", name: "ISO/IEC 27001/27002:2022",
    title: "ISO/IEC 27001:2022 (Klauseln 4–10) und Annex A / ISO/IEC 27002:2022",
    target: "ISO-Klausel bzw. zum Annex-A-Control", source: "iso27001-mapping" },
  { id: "c5", pill: "C5:2026", name: "BSI C5:2026",
    title: "BSI C5:2026 – passende Kriterien",
    target: "C5-Kriterium", source: "c5-mapping", catalog: "c5-katalog" },
  { id: "enisa-nis2", pill: "ENISA NIS2", name: "ENISA NIS2 (DVO (EU) 2024/2690)",
    title: "ENISA NIS2 – Durchführungsverordnung (EU) 2024/2690, Anhang",
    target: "DVO-Punkt", source: "enisa-nis2-mapping", catalog: "enisa-nis2-katalog" },
];

const gppMappings = {
  MISSING_TEXT: GPP_MAPPING_MISSING_TEXT,
  /* Optionaler Logger der einbindenden App: (level, text) mit level ok|warn|debug. */
  onLog: null,
  _state: {},
  _catalogs: {},
  _listeners: [],
  _index: null,

  /* ----- Stammdaten ----- */
  standards() { return GPP_MAPPING_STANDARDS.map(s => ({ id: s.id, pill: s.pill, name: s.name, title: s.title })); },
  _def(stdId) { return GPP_MAPPING_STANDARDS.find(s => s.id === stdId) || null; },
  _st(stdId) {
    if (!this._def(stdId)) return null;
    return this._state[stdId] || (this._state[stdId] = { status: "idle", byControl: {}, promise: null, error: "", notes: [], meta: null });
  },
  _log(level, text) {
    try { if (typeof this.onLog === "function") this.onLog(level, text); } catch (e) { /* Logger darf nie stören */ }
  },
  _defaultUrl(path) {
    return `https://raw.githubusercontent.com/${GPP_MAPPING_TOOLS_REPO}/${GPP_RELEASE_MANIFESTS[0].toolsCommit}/${path}`;
  },
  /* Quellen-Definitionen im Format von gppRegisterSources. */
  sources() {
    return GPP_MAPPING_SOURCES.map(s => ({ id: s.id, label: s.label, repo: GPP_MAPPING_TOOLS_REPO, path: s.path, default: this._defaultUrl(s.path) }));
  },
  /* Meldet die Mapping-Quellen zusammen mit den eigenen Quellen des Tools an
     (eigene Einträge gewinnen bei gleicher ID). Gibt die vereinte Liste zurück. */
  registerSources(toolId, ownSources = []) {
    const own = ownSources || [];
    const ids = new Set(own.map(s => s.id));
    const all = own.concat(this.sources().filter(s => !ids.has(s.id)));
    gppRegisterSources(toolId, all);
    return all;
  },
  _sourceUrl(sourceId) {
    const def = GPP_MAPPING_SOURCES.find(s => s.id === sourceId);
    return gppSource(sourceId, def ? this._defaultUrl(def.path) : "");
  },
  async _fetchJson(url) {
    if (!url) throw new Error("keine URL hinterlegt");
    const res = await fetch(url);
    if (!res.ok) throw new Error("HTTP " + res.status);
    return res.json();
  },

  /* ----- Parser ----- */
  _prop(obj, ...names) {
    const p = ((obj && obj.props) || []).find(x => x && names.includes(x.name));
    return p && p.value != null ? String(p.value) : "";
  },
  /* OSCAL 1.2.2 mapping-collection (Quelle = GS++-Control) → { controlId: [Eintrag] } */
  _parseCollection(doc) {
    const out = {}, mc = doc && doc["mapping-collection"];
    if (!mc) return out;
    (mc.mappings || []).forEach(mp => ((mp && mp.maps) || []).forEach(m => {
      if (!m) return;
      const richtung = this._prop(m, "matching-direction");
      (m.sources || []).forEach(s => {
        const cid = s && s["id-ref"];
        if (!cid) return;
        (m.targets || []).forEach(t => {
          if (!t || !t["id-ref"]) return;
          (out[cid] = out[cid] || []).push({
            id: String(t["id-ref"]),
            label: this._prop(t, "label", "title"),
            section: this._prop(t, "target-section"),
            sentence: this._prop(t, "statement-sentence"),
            relationship: String(m.relationship || ""),
            direction: richtung,
            remarks: String(m.remarks || ""),
          });
        });
      });
    }));
    return out;
  },
  _collectionMeta(doc) {
    const mc = doc && doc["mapping-collection"];
    if (!mc) return null;
    return { version: String((mc.metadata && mc.metadata.version) || ""), status: String((mc.provenance && mc.provenance.status) || "") };
  },
  /* ED23-Hilfsdatei: mapping-collection oder das alte Eigenformat gpp_ed23_anforderungen_map. */
  _parseEd23Tool(doc) {
    const out = {};
    if (doc && doc.gpp_ed23_anforderungen_map) {
      Object.entries(doc.gpp_ed23_anforderungen_map).forEach(([cid, list]) => {
        out[cid] = (list || []).map(a => ({
          id: String(a.id || ""), label: String(a.name || ""), section: "", sentence: "",
          relationship: String(a.relationship || ""), direction: "", remarks: String(a.begruendung || ""), quelle: "Tool",
        }));
      });
      return out;
    }
    const parsed = this._parseCollection(doc);
    Object.keys(parsed).forEach(cid => { out[cid] = parsed[cid].map(e => ({ ...e, quelle: "Tool" })); });
    return out;
  },
  /* Amtliches BSI-GSMap-Mapping (ED23-Unteranforderung → GS++-Maßnahme): je GS++-Control
     invertiert; subset-of/superset-of gespiegelt, damit die Relation GS++ → ED23 liest. */
  _parseEd23Bsi(doc) {
    const mirror = { "subset-of": "superset-of", "superset-of": "subset-of" };
    const out = {}, mc = doc && doc["mapping-collection"];
    if (!mc) return out;
    (mc.mappings || []).forEach(mp => ((mp && mp.maps) || []).forEach(m => {
      if (!m) return;
      const gef = (m.props || []).filter(p => p && p.name === "elementare_gefaehrdung").map(p => String(p.value || ""));
      const kurz = gef.map(v => (v.split(":")[0] || "").trim()).filter(Boolean).join(", ");
      (m.targets || []).forEach(t => {
        const cid = t && t["id-ref"];
        if (!cid) return;
        (m.sources || []).forEach(s => {
          if (!s || !s["id-ref"]) return;
          (out[cid] = out[cid] || []).push({
            id: String(s["id-ref"]), label: "", section: "", sentence: "",
            relationship: mirror[m.relationship] || String(m.relationship || ""), direction: "",
            remarks: kurz ? "Elementare Gefährdungen: " + kurz : "", quelle: "BSI",
          });
        });
      });
    }));
    return out;
  },

  /* ----- Laden ----- */
  async _loadInto(stdId, st) {
    const def = this._def(stdId);
    if (stdId === "ed23") {
      const manifest = gppReleaseManifest.active();
      const teile = [
        { name: "ED23-Mapping (Tool)", url: () => this._sourceUrl("ed23-anforderungen"), parse: d => this._parseEd23Tool(d) },
        { name: "BSI-GSMap (ITGS→GS++)", url: () => gppSource("itgs-gspp-mapping", manifest && manifest.bsiItgsMap ? manifest.bsiItgsMap.url : ""), parse: d => this._parseEd23Bsi(d) },
      ];
      const ergebnisse = await Promise.all(teile.map(async teil => {
        try { return { teil, map: teil.parse(await this._fetchJson(teil.url())) }; }
        catch (e) { return { teil, fehler: String((e && e.message) || e) }; }
      }));
      const ok = ergebnisse.filter(r => r.map);
      if (!ok.length) throw new Error(ergebnisse.map(r => `${r.teil.name}: ${r.fehler}`).join(" · "));
      const merged = {};
      ok.forEach(r => Object.keys(r.map).forEach(cid => { merged[cid] = (merged[cid] || []).concat(r.map[cid]); }));
      st.byControl = merged;
      st.notes = ergebnisse.filter(r => r.fehler).map(r => `${r.teil.name} nicht geladen (${r.fehler}) — die Tabelle zeigt nur die übrige Quelle.`);
      return;
    }
    const doc = await this._fetchJson(this._sourceUrl(def.source));
    if (!doc || !doc["mapping-collection"]) throw new Error("keine OSCAL mapping-collection");
    st.byControl = this._parseCollection(doc);
    st.meta = this._collectionMeta(doc);
  },
  /* Lädt ein Mapping genau einmal; wirft nie. Ergebnis: der Zustand mit
     status "ok" | "missing". */
  load(stdId) {
    const st = this._st(stdId);
    if (!st) return Promise.resolve(null);
    if (st.promise) return st.promise;
    st.status = "loading";
    const t0 = (typeof performance !== "undefined" && performance.now) ? performance.now() : 0;
    st.promise = (async () => {
      try {
        st.byControl = {}; st.notes = []; st.error = ""; st.meta = null;
        await this._loadInto(stdId, st);
        st.status = "ok";
        const controls = Object.keys(st.byControl).length;
        const refs = Object.values(st.byControl).reduce((s, v) => s + v.length, 0);
        const ms = t0 ? ` (${Math.round(performance.now() - t0)}ms)` : "";
        this._log("ok", `${this._def(stdId).pill}-Mapping geladen: ${controls} Controls, ${refs} Zuordnungen${ms}`);
        st.notes.forEach(n => this._log("warn", n));
      } catch (e) {
        st.status = "missing";
        st.byControl = {};
        st.error = String((e && e.message) || e);
        console.warn(`gppMappings: ${stdId} nicht geladen:`, e);
        this._log("warn", `${this._def(stdId).pill}-Mapping: ${GPP_MAPPING_MISSING_TEXT} (${st.error})`);
      }
      this._index = null;
      try { this._refreshBars(stdId); } catch (e) { console.warn(e); }
      this._listeners.slice().forEach(fn => { try { fn(stdId, st); } catch (e) { console.warn(e); } });
      return st;
    })();
    return st.promise;
  },
  /* Verwirft den Ladezustand (z. B. nach „Erneut versuchen") und lädt neu. */
  reload(stdId) {
    const st = this._st(stdId);
    if (!st) return Promise.resolve(null);
    st.promise = null;
    return this.load(stdId);
  },
  /* Einmaliger, nicht blockierender Vorab-Abruf; Rückgabe-Promise wirft nie. */
  prefetch(stdIds) {
    const ids = (stdIds && stdIds.length ? stdIds : GPP_MAPPING_STANDARDS.map(s => s.id)).filter(id => this._def(id));
    return Promise.all(ids.map(id => this.load(id)));
  },
  /* fn(stdId, zustand) nach jedem abgeschlossenen Ladeversuch. */
  onChange(fn) { if (typeof fn === "function") this._listeners.push(fn); },

  /* ----- Abfragen ----- */
  status(stdId) { const st = this._st(stdId); return st ? st.status : "unknown"; },
  /* Mapping-Dateien referenzieren Controls je nach Stand per id ("_<uuid>") oder
     Label ("GC.1.1"). Mit useCatalog(katalog) wird beides gegen den geladenen
     Katalog aufgelöst (id zuerst, dann Label). */
  _catIndex: null,
  useCatalog(catalogOrIndex) {
    this._catIndex = catalogOrIndex && typeof catalogOrIndex.resolveId === "function" ? catalogOrIndex : (catalogOrIndex ? gppControlIndex(catalogOrIndex) : null);
    this._index = null;
  },
  _lookup(st, controlId) {
    if (!st || !controlId) return undefined;
    if (st.byControl[controlId]) return st.byControl[controlId];
    const idx = this._catIndex;
    if (!idx) return undefined;
    const id = idx.resolveId(controlId);
    if (id && st.byControl[id]) return st.byControl[id];
    const label = id ? gppControlLabel(idx.byId.get(id)) : "";
    return label ? st.byControl[label] : undefined;
  },
  entries(stdId, controlId) {
    const st = this._st(stdId);
    return (st && st.status === "ok" && this._lookup(st, controlId)) || [];
  },
  /* Trefferzahl, oder null solange (noch) nichts geladen ist. */
  count(stdId, controlId) {
    const st = this._st(stdId);
    return st && st.status === "ok" ? (this._lookup(st, controlId) || []).length : null;
  },
  has(stdId, controlId) { return this.entries(stdId, controlId).length > 0; },
  /* Anzeige-ID: C5 groß (OIS-01-01B), NIS2 ohne Präfix (2.1.2). */
  displayId(stdId, id) {
    const s = String(id == null ? "" : id);
    if (stdId === "c5") return s.toUpperCase();
    if (stdId === "enisa-nis2") return s.replace(/^nis2-/i, "");
    return s;
  },
  _targetIds(controlId) {
    if (!this._index) {
      const idx = new Map();
      GPP_MAPPING_STANDARDS.forEach(def => {
        const st = this._state[def.id];
        if (!st || st.status !== "ok") return;
        Object.keys(st.byControl).forEach(cid => {
          let set = idx.get(cid);
          if (!set) idx.set(cid, set = new Set());
          st.byControl[cid].forEach(e => {
            set.add(e.id.toLowerCase());
            set.add(this.displayId(def.id, e.id).toLowerCase());
          });
        });
      });
      this._index = new Map([...idx].map(([cid, set]) => [cid, [...set]]));
    }
    const direkt = this._index.get(controlId);
    if (direkt || !this._catIndex) return direkt || [];
    const id = this._catIndex.resolveId(controlId);
    return this._index.get(id) || this._index.get(id ? gppControlLabel(this._catIndex.byId.get(id)) : "") || [];
  },
  /* Rückwärtssuche: trifft die Eingabe eine gemappte Ziel-ID des Controls?
     Verglichen wird segmentweise ab dem Anfang der ID — „A.8.2" findet A.8.2, aber
     nicht A.8.20; „OIS-01" findet OIS-01-01B; „2.1" findet die DVO-Punkte 2.1 und 2.1.x. */
  matchesTarget(controlId, query) {
    const q = String(query || "").trim().toLowerCase();
    if (!q) return false;
    const endetAufTrenner = /[.\-]$/.test(q);
    return this._targetIds(controlId).some(id =>
      id === q || (id.startsWith(q) && (endetAufTrenner || /[.\-]/.test(id.charAt(q.length)))));
  },

  /* ----- Darstellung ----- */
  _ensureStyle() {
    if (typeof document === "undefined" || document.getElementById("gpp-map-style")) return;
    const el = document.createElement("style");
    el.id = "gpp-map-style";
    el.textContent = `
.gpp-map-bar { margin: 8px 0; font-size: 12px; line-height: 1.45; text-align: left; }
.gpp-map-pills { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.gpp-map-cap { font-size: 10px; letter-spacing: .1em; text-transform: uppercase; color: var(--text-quiet, #8b8b99); margin-right: 2px; }
.gpp-map-pill { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; cursor: pointer;
  background: var(--bg-elev-1, transparent); border: 1px solid var(--border-2, #555); color: var(--text-secondary, #bbb);
  font: inherit; font-size: 11px; font-weight: 600; white-space: nowrap; }
.gpp-map-pill:hover { border-color: var(--accent, #a78bfa); color: var(--text-primary, #eee); }
.gpp-map-pill.is-active { background: var(--accent-soft, rgba(167,139,250,.15)); border-color: var(--accent, #a78bfa); color: var(--text-primary, #eee); }
.gpp-map-pill.is-missing { border-style: dashed; opacity: .7; }
.gpp-map-badge { display: inline-block; min-width: 16px; padding: 0 5px; border-radius: 999px; text-align: center;
  background: var(--accent, #a78bfa); color: var(--bg-deep, #111); font-size: 10px; font-weight: 700; }
.gpp-map-badge:empty { display: none; }
.gpp-map-pill.is-empty .gpp-map-badge, .gpp-map-pill.is-missing .gpp-map-badge { background: var(--bg-elev-3, rgba(128,128,128,.25)); color: var(--text-tertiary, #999); }
.gpp-map-panel { margin-top: 8px; padding: 10px 12px; max-height: 26rem; overflow: auto; border-radius: 8px;
  background: var(--bg-elev-1, rgba(128,128,128,.06)); border: 1px solid var(--border-1, #444); border-left: 2px solid var(--accent, #a78bfa); }
.gpp-map-panel[hidden] { display: none; }
.gpp-map-head { font-size: 10px; letter-spacing: .1em; text-transform: uppercase; font-weight: 700; color: var(--accent, #a78bfa); margin-bottom: 4px; }
.gpp-map-sub, .gpp-map-note, .gpp-map-empty, .gpp-map-missing { color: var(--text-tertiary, #999); font-size: 11px; margin: 0 0 6px; }
.gpp-map-empty { font-style: italic; }
.gpp-map-note { color: var(--amber, #d97706); }
.gpp-map-missing strong { display: block; color: var(--amber, #d97706); font-size: 12px; margin-bottom: 2px; }
.gpp-map-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.gpp-map-table th { text-align: left; padding: 4px 8px; font-size: 10px; letter-spacing: .08em; text-transform: uppercase; color: var(--text-quiet, #8b8b99); font-weight: 600; }
.gpp-map-table td { padding: 5px 8px; vertical-align: top; border-top: 1px solid var(--border-1, #444); color: var(--text-secondary, #bbb); }
.gpp-map-id { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-weight: 700; white-space: nowrap; color: var(--text-primary, #eee); }
.gpp-map-rel { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11px; white-space: nowrap; cursor: help; }
.gpp-map-why { color: var(--text-tertiary, #999); }
.gpp-map-tag { display: inline-block; padding: 0 6px; margin: 0 4px 2px 0; border-radius: 4px; font-size: 10px; font-weight: 700; white-space: nowrap;
  border: 1px solid var(--border-2, #555); color: var(--text-secondary, #bbb); }
.gpp-map-tag.t-a { border-color: var(--blue, #60a5fa); color: var(--blue, #60a5fa); }
.gpp-map-tag.t-b { border-color: var(--green, #4ade80); color: var(--green, #4ade80); }
.gpp-map-tag.t-c { border-color: var(--amber, #d97706); color: var(--amber, #d97706); }
.gpp-map-more, .gpp-map-retry { display: block; margin-top: 3px; padding: 0; background: none; border: none; cursor: pointer;
  color: var(--accent, #a78bfa); font: inherit; font-size: 10px; font-weight: 600; white-space: nowrap; }
.gpp-map-more:hover, .gpp-map-retry:hover { text-decoration: underline; }
.gpp-map-detail > td { background: var(--bg-sunken, rgba(0,0,0,.2)); }
.gpp-map-detail h5 { margin: 6px 0 2px; font-size: 10px; letter-spacing: .08em; text-transform: uppercase; color: var(--text-quiet, #8b8b99); font-weight: 700; }
.gpp-map-detail p { margin: 0 0 6px; white-space: pre-wrap; color: var(--text-secondary, #bbb); }
.gpp-map-detail .gpp-map-dtitle { font-weight: 700; color: var(--text-primary, #eee); }
`;
    document.head.appendChild(el);
  },
  _badge(stdId, controlId) {
    const st = this._st(stdId);
    if (!st || st.status === "idle") return { text: "", cls: "", title: "noch nicht geladen — wird beim Öffnen geladen" };
    if (st.status === "loading") return { text: "…", cls: "is-empty", title: "wird geladen" };
    if (st.status === "missing") return { text: "–", cls: "is-missing", title: GPP_MAPPING_MISSING_TEXT };
    const n = (this._lookup(st, controlId) || []).length;
    return { text: String(n), cls: n ? "has-hits" : "is-empty", title: n === 1 ? "1 Zuordnung" : n + " Zuordnungen" };
  },
  _pillHtml(def, controlId) {
    const b = this._badge(def.id, controlId);
    return `<button type="button" class="gpp-map-pill ${b.cls}" data-gpp-map-std="${gppEsc(def.id)}" title="${gppEsc(def.name + " — " + b.title)}" onclick="gppMappings._onPill(event, this)">${gppEsc(def.pill)}<span class="gpp-map-badge">${gppEsc(b.text)}</span></button>`;
  },
  /* Pill-Leiste für ein Control. Liefert einen HTML-String (alle Daten escaped) für
     Template-Strings; mit options.mount wird stattdessen in dieses Element gerendert
     und das Element zurückgegeben.
       options.standards  Teilmenge/Reihenfolge der Standards (Default: alle vier)
       options.label      Beschriftung vor den Pills (Default "Mappings", false = keine)
       options.className  zusätzliche CSS-Klasse(n) am Wurzelelement
       options.mount      Ziel-Element (optional) */
  renderControlBar(controlId, options = {}) {
    this._ensureStyle();
    const cid = String(controlId == null ? "" : controlId);
    const defs = (options.standards && options.standards.length
      ? options.standards.map(id => this._def(id)).filter(Boolean)
      : GPP_MAPPING_STANDARDS);
    const label = options.label === false ? "" : (options.label || "Mappings");
    const cls = String(options.className || "").replace(/[^A-Za-z0-9_\- ]/g, "");
    const html = `<div class="gpp-map-bar${cls ? " " + cls : ""}" data-gpp-map-control="${gppEsc(cid)}" onclick="event.stopPropagation()">`
      + `<div class="gpp-map-pills">${label ? `<span class="gpp-map-cap">${gppEsc(label)}</span>` : ""}${defs.map(d => this._pillHtml(d, cid)).join("")}</div>`
      + `<div class="gpp-map-panel" hidden></div></div>`;
    if (options.mount && options.mount.nodeType === 1) {
      options.mount.innerHTML = html;
      return options.mount;
    }
    return html;
  },
  /* Badges aller sichtbaren Leisten nach einem Ladeversuch nachziehen. */
  _refreshBars(stdId) {
    if (typeof document === "undefined") return;
    const def = this._def(stdId);
    document.querySelectorAll(".gpp-map-pill").forEach(btn => {
      if (btn.dataset.gppMapStd !== stdId) return;
      const bar = btn.closest(".gpp-map-bar");
      if (!bar) return;
      const b = this._badge(stdId, bar.dataset.gppMapControl || "");
      btn.classList.remove("has-hits", "is-empty", "is-missing");
      if (b.cls) btn.classList.add(b.cls);
      btn.title = def.name + " — " + b.title;
      const badge = btn.querySelector(".gpp-map-badge");
      if (badge) badge.textContent = b.text;
    });
  },
  _onPill(ev, btn) {
    if (ev) ev.stopPropagation();
    const bar = btn.closest(".gpp-map-bar");
    if (!bar) return;
    this.toggle(bar, btn.dataset.gppMapStd);
  },
  /* Öffnet/schließt eine Registerkarte einer Leiste (auch programmatisch nutzbar). */
  async toggle(bar, stdId) {
    const panel = bar.querySelector(".gpp-map-panel");
    const def = this._def(stdId);
    if (!panel || !def) return;
    const pills = bar.querySelectorAll(".gpp-map-pill");
    if (bar.dataset.gppMapOpen === stdId) {
      delete bar.dataset.gppMapOpen;
      panel.hidden = true;
      panel.textContent = "";
      pills.forEach(p => p.classList.remove("is-active"));
      return;
    }
    bar.dataset.gppMapOpen = stdId;
    pills.forEach(p => p.classList.toggle("is-active", p.dataset.gppMapStd === stdId));
    panel.hidden = false;
    if (this.status(stdId) !== "ok") {
      panel.innerHTML = `<div class="gpp-map-head">${gppEsc(def.title)}</div><p class="gpp-map-empty">Mapping wird geladen …</p>`;
    }
    await this.load(stdId);
    if (bar.dataset.gppMapOpen !== stdId) return;   // inzwischen umgeschaltet oder geschlossen
    panel.innerHTML = this.renderTable(stdId, bar.dataset.gppMapControl || "");
  },
  _onRetry(ev, btn) {
    if (ev) ev.stopPropagation();
    const bar = btn.closest(".gpp-map-bar");
    const stdId = bar && bar.dataset.gppMapOpen;
    if (!stdId) return;
    const panel = bar.querySelector(".gpp-map-panel");
    panel.innerHTML = `<p class="gpp-map-empty">Mapping wird geladen …</p>`;
    this.reload(stdId).then(() => {
      if (bar.dataset.gppMapOpen === stdId) panel.innerHTML = this.renderTable(stdId, bar.dataset.gppMapControl || "");
    });
  },
  _relCell(def, e) {
    const hint = GPP_MAPPING_REL_HINT[e.relationship];
    const tip = `OSCAL-Relation: GS++-Maßnahme relativ zum ${def.target}`
      + (hint ? ` — ${e.relationship}: ${hint}` : "")
      + (e.direction ? ` · Matching-Richtung: ${e.direction}` : "");
    return `<td class="gpp-map-rel" title="${gppEsc(tip)}">${gppEsc(e.relationship)}</td>`;
  },
  _natCmp(a, b) { return String(a).localeCompare(String(b), "de", { numeric: true, sensitivity: "base" }); },
  _c5Parts(e) {
    const anzeige = this.displayId("c5", e.id);
    let titel = e.label || "";
    const m = titel.match(/\s*\[([^\]]*)\]\s*$/);
    const ausLabel = m ? m[1] : "";
    if (m) titel = titel.slice(0, m.index);
    if (titel.toLowerCase().startsWith(e.id.toLowerCase())) titel = titel.slice(e.id.length).replace(/^\s*[—–\-:]\s*/, "");
    const sektion = (e.section || ausLabel || "").toLowerCase();
    const typ = sektion === "basic" ? { text: "Basic", cls: "t-b" }
      : sektion === "additional-sharpen" ? { text: "Additional · Verschärfung", cls: "t-c" }
      : sektion === "additional-complement" ? { text: "Additional · Ergänzung", cls: "t-c" }
      : sektion.startsWith("additional") ? { text: "Additional", cls: "t-c" }
      : { text: e.section || ausLabel || "", cls: "" };
    return { anzeige, titel: titel.trim(), bereich: anzeige.split("-")[0], typ };
  },
  _moreBtn(stdId, id, text) {
    return `<button type="button" class="gpp-map-more" data-gpp-map-std="${gppEsc(stdId)}" data-gpp-map-target="${gppEsc(id)}" onclick="gppMappings._onDetail(event, this)">${gppEsc(text)}</button>`;
  },
  /* Tabelle (oder Fallback-Hinweis) einer Registerkarte als HTML-String, alles escaped. */
  renderTable(stdId, controlId) {
    const def = this._def(stdId), st = this._st(stdId);
    if (!def) return "";
    const head = `<div class="gpp-map-head">${gppEsc(def.title)}</div>`;
    if (st.status !== "ok") {
      return head + `<div class="gpp-map-missing"><strong>${gppEsc(GPP_MAPPING_MISSING_TEXT)}</strong>`
        + (st.status === "missing"
          ? `${gppEsc(def.pill)}: ${gppEsc(st.error || "unbekannter Fehler")}<button type="button" class="gpp-map-retry" onclick="gppMappings._onRetry(event, this)">↻ Erneut versuchen</button>`
          : "")
        + `</div>`;
    }
    const notes = st.notes.map(n => `<p class="gpp-map-note">${gppEsc(n)}</p>`).join("");
    const list = (this._lookup(st, controlId) || []).slice();
    if (!list.length) {
      return head + notes + `<p class="gpp-map-empty">${gppEsc(def.empty || `Kein Mapping zu ${def.name} für dieses Control hinterlegt.`)}</p>`;
    }
    let sub = "", cols, rows;
    if (stdId === "ed23") {
      const quelleTitle = q => q === "BSI"
        ? "Amtliches BSI-GSMap-Mapping (ITGS→GS++), für die Anzeige invertiert; subset/superset auf die Leserichtung GS++→ED23 gespiegelt"
        : "Mapping der Werkzeugsammlung (Gpp-ai-tool, Maker-Checker, Status draft)";
      cols = ["Quelle", "ID", "Name der Anforderung", "Sätze", "Relation", "Begründung"];
      rows = list.map(e => `<tr>`
        + `<td title="${gppEsc(quelleTitle(e.quelle))}"><span class="gpp-map-tag ${e.quelle === "BSI" ? "t-c" : "t-a"}">${gppEsc(e.quelle || "Tool")}</span></td>`
        + `<td class="gpp-map-id">${gppEsc(e.id)}</td>`
        + `<td>${gppEsc(e.label)}</td>`
        + `<td class="gpp-map-rel" title="Nummer des tragenden Satzes (Teilanforderung) der ED23-Anforderung">${gppEsc(e.sentence)}</td>`
        + this._relCell(def, e)
        + `<td class="gpp-map-why">${gppEsc(e.remarks)}</td></tr>`);
    } else {
      list.sort((a, b) => this._natCmp(this.displayId(stdId, a.id), this.displayId(stdId, b.id)));
      const m = st.meta || {};
      sub = `<p class="gpp-map-sub">${gppEsc("Mapping der Werkzeugsammlung (Gpp-ai-tool, Maker-Checker)"
        + (m.status ? ` · Status ${m.status}` : "") + (m.version ? ` · Stand ${m.version}` : "")
        + " · Entwurf, fachlich zu prüfen")}</p>`;
      if (stdId === "iso27001") {
        cols = ["Klausel / Control", "Thema", "OSCAL-Relation", "Begründung"];
        rows = list.map(e => {
          const annex = e.section ? e.section.toLowerCase() === "annex-a" : /^A\./i.test(e.id);
          return `<tr><td><span class="gpp-map-id">${gppEsc(e.id)}</span> <span class="gpp-map-tag ${annex ? "t-b" : "t-a"}">${annex ? "Annex A" : "Klausel"}</span></td>`
            + `<td>${gppEsc(e.label)}</td>` + this._relCell(def, e)
            + `<td class="gpp-map-why">${gppEsc(e.remarks)}</td></tr>`;
        });
      } else if (stdId === "c5") {
        cols = ["C5-Kriterium", "Bereich & Typ", "OSCAL-Relation", "Begründung"];
        rows = list.map(e => {
          const p = this._c5Parts(e);
          return `<tr><td><span class="gpp-map-id">${gppEsc(p.anzeige)}</span>${this._moreBtn(stdId, e.id, "▸ Originaltext")}</td>`
            + `<td><span class="gpp-map-tag t-a">${gppEsc(p.bereich)}</span>${p.typ.text ? `<span class="gpp-map-tag ${p.typ.cls}">${gppEsc(p.typ.text)}</span>` : ""}<div>${gppEsc(p.titel)}</div></td>`
            + this._relCell(def, e)
            + `<td class="gpp-map-why">${gppEsc(e.remarks)}</td></tr>`;
        });
      } else {
        cols = ["DVO-Punkt", "Anforderung", "OSCAL-Relation", "Begründung"];
        rows = list.map(e => `<tr><td><span class="gpp-map-id">${gppEsc(this.displayId(stdId, e.id))}</span>${this._moreBtn(stdId, e.id, "▸ Originaltext & Guidance")}</td>`
          + `<td>${gppEsc(e.label)}</td>` + this._relCell(def, e)
          + `<td class="gpp-map-why">${gppEsc(e.remarks)}</td></tr>`);
      }
    }
    return head + sub + notes
      + `<table class="gpp-map-table" data-gpp-map-table="${gppEsc(stdId)}"><thead><tr>${cols.map(c => `<th>${gppEsc(c)}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table>`;
  },

  /* ----- Originaltext aus dem Zielkatalog (C5, ENISA NIS2) — erst bei Klick ----- */
  /* Promise<Map id → { control, pfad[] }> oder null, wenn der Katalog fehlt. Wirft nie. */
  _catalog(stdId) {
    const def = this._def(stdId);
    if (!def || !def.catalog) return Promise.resolve(null);
    if (this._catalogs[stdId]) return this._catalogs[stdId];
    const p = (async () => {
      try {
        const doc = await this._fetchJson(this._sourceUrl(def.catalog));
        const idx = new Map();
        /* tolerant gegenüber der Schachtelungstiefe: Gruppen in Gruppen, Controls in Controls */
        const walk = (node, pfad) => {
          if (!node || typeof node !== "object") return;
          (node.groups || []).forEach(g => walk(g, g && g.title ? pfad.concat(String(g.title)) : pfad));
          (node.controls || []).forEach(c => {
            if (!c) return;
            if (c.id != null && !idx.has(String(c.id))) idx.set(String(c.id), { control: c, pfad });
            walk(c, c.title ? pfad.concat(String(c.title)) : pfad);
          });
        };
        walk(doc && doc.catalog, []);
        if (!idx.size) throw new Error("Katalog enthält keine Controls");
        return idx;
      } catch (e) {
        console.warn(`gppMappings: Katalog ${def.catalog} nicht geladen:`, e);
        this._log("warn", `${def.pill}-Katalog nicht geladen (${String((e && e.message) || e)}) — Originaltexte nicht verfügbar.`);
        delete this._catalogs[stdId];   // nächster Klick versucht es erneut
        return null;
      }
    })();
    this._catalogs[stdId] = p;
    return p;
  },
  _partText(part) {
    const out = [];
    const walk = (q, tiefe) => {
      if (!q) return;
      const lab = tiefe ? this._prop(q, "label") : "";
      const zeile = [lab, q.prose ? String(q.prose) : ""].filter(Boolean).join(" ");
      if (zeile) out.push(zeile);
      (q.parts || []).forEach(c => walk(c, tiefe + 1));
    };
    walk(part, 0);
    return out.join("\n");
  },
  async _onDetail(ev, btn) {
    if (ev) ev.stopPropagation();
    const row = btn.closest("tr");
    if (!row) return;
    const next = row.nextElementSibling;
    if (next && next.classList.contains("gpp-map-detail")) { next.remove(); return; }
    const stdId = btn.dataset.gppMapStd, id = btn.dataset.gppMapTarget || "";
    const def = this._def(stdId);
    const detail = document.createElement("tr");
    detail.className = "gpp-map-detail";
    const td = document.createElement("td");
    td.colSpan = row.children.length;
    td.textContent = "Originaltext wird geladen …";
    detail.appendChild(td);
    row.after(detail);
    const idx = await this._catalog(stdId);
    if (!detail.isConnected) return;
    td.textContent = "";
    /* ab hier ausschließlich textContent — Katalogtexte sind fremde Daten */
    const add = (tag, text, cls) => {
      const el = document.createElement(tag);
      if (cls) el.className = cls;
      el.textContent = text;
      td.appendChild(el);
    };
    if (!idx) { add("p", `Katalog (${def ? def.name : stdId}) noch nicht geladen / nicht vorhanden — Originaltext nicht verfügbar.`, "gpp-map-empty"); return; }
    const hit = idx.get(id) || idx.get(id.toLowerCase());
    if (!hit) { add("p", `${this.displayId(stdId, id)} ist im geladenen Katalog nicht enthalten.`, "gpp-map-empty"); return; }
    const c = hit.control;
    add("p", [this.displayId(stdId, id), ...hit.pfad.slice(-2), c.title ? String(c.title) : ""].filter(Boolean).join(" · "), "gpp-map-dtitle");
    const parts = c.parts || [];
    const stmts = parts.filter(p => p && p.name === "statement").map(p => this._partText(p)).filter(Boolean);
    const guid = parts.filter(p => p && p.name === "guidance").map(p => this._partText(p)).filter(Boolean);
    add("h5", stdId === "c5" ? "Kriterium (Originaltext)" : "Anforderung (Originaltext)");
    if (stmts.length) stmts.forEach(t => add("p", t));
    else add("p", "Kein Originaltext im Katalog hinterlegt.", "gpp-map-empty");
    if (guid.length) {
      add("h5", stdId === "enisa-nis2" ? "ENISA-Guidance" : "Ergänzende Hinweise (Guidance)");
      guid.forEach(t => add("p", t));
    }
  },
};

/* ---------- gppAgentHost: postMessage-RPC fuer den Katalogarbeit-Agenten ----------
   Unter file:// vergibt der Browser jedem Dokument einen opaken Origin "null",
   und Top-Level-const/let der Werkzeuge haengen nicht an window. Deshalb meldet
   jedes Werkzeug einen schlanken Host-Adapter an; index.html spricht mit dem
   eingebetteten #app-frame (name="gpp-embedded-frame") ausschliesslich per
   postMessage und zufaelligem 128-Bit-Sitzungstoken, im Standalone-Betrieb direkt
   im selben Prozess. */
const gppAgentHost = (() => {
  const ALLOWED_METHODS = new Set(["getSnapshot", "filter", "navigate", "applyProposal"]);
  const isEmbedded = typeof window !== "undefined" && window.parent && window.parent !== window && window.name === "gpp-embedded-frame";
  let localAdapter = null;
  let frameEl = null;
  let parentToken = "";
  let childAcceptedToken = "";
  let childStorageVerified = false;
  let childReadyToolId = "";
  let frameNavigating = false;
  const pending = new Map();
  const readyWaiters = [];
  let seq = 0;

  function makeToken() {
    try {
      const existing = sessionStorage.getItem(GPP_CFG_PREFIX + "agent:rpc");
      if (existing && /^[0-9a-f]{32,}$/i.test(existing)) return existing;
    } catch (e) {}
    const bytes = new Uint8Array(16);
    if (typeof crypto !== "undefined" && crypto.getRandomValues) crypto.getRandomValues(bytes);
    else for (let i = 0; i < 16; i++) bytes[i] = (Math.random() * 256) | 0;
    const tok = Array.from(bytes).map(b => b.toString(16).padStart(2, "0")).join("");
    try { sessionStorage.setItem(GPP_CFG_PREFIX + "agent:rpc", tok); } catch (e) {}
    return tok;
  }
  function writeLocalProof(tok) {
    try {
      localStorage.setItem(GPP_CFG_PREFIX + "agent:rpc-proof", JSON.stringify({ token: tok, ts: Date.now() }));
    } catch (e) {}
  }
  function verifyTokenSharedStorage(candidateToken) {
    if (!candidateToken || typeof candidateToken !== "string" || candidateToken.length < 32) return false;
    try {
      if (sessionStorage.getItem(GPP_CFG_PREFIX + "agent:rpc") === candidateToken) return true;
    } catch (e) {}
    try {
      const raw = localStorage.getItem(GPP_CFG_PREFIX + "agent:rpc-proof");
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && parsed.token === candidateToken && Math.abs(Date.now() - Number(parsed.ts || 0)) < 120000) return true;
      }
    } catch (e) {}
    return false;
  }
  function targetOrigin() {
    if (typeof location === "undefined") return "*";
    return (location.protocol === "http:" || location.protocol === "https:") && location.origin && location.origin !== "null"
      ? location.origin
      : "*";
  }
  function sameOriginOk(ev) {
    if (typeof location === "undefined") return true;
    if (location.protocol === "http:" || location.protocol === "https:") return ev.origin === location.origin;
    if (location.protocol === "file:") return ev.origin === "null";
    return false;
  }
  function sendHello() {
    if (!frameEl || !frameEl.contentWindow) return;
    if (!parentToken) parentToken = makeToken();
    writeLocalProof(parentToken);
    try {
      frameEl.contentWindow.postMessage({ _gppAgent: "hello", token: parentToken }, targetOrigin());
    } catch (e) {}
  }
  function emitChildReady() {
    if (!isEmbedded || !childAcceptedToken || !localAdapter) return;
    Promise.resolve(localAdapter.ready).catch(() => {}).then(() => {
      try {
        window.parent.postMessage({ _gppAgent: "ready", token: childAcceptedToken, toolId: localAdapter.toolId || "" }, targetOrigin());
      } catch (e) {}
    });
  }

  if (typeof window !== "undefined") {
    window.addEventListener("message", async ev => {
      const d = ev && ev.data;
      if (!d || typeof d !== "object" || !d._gppAgent) return;
      if (!sameOriginOk(ev)) return;

      if (isEmbedded) {
        if (ev.source !== window.parent) return;
        if (d._gppAgent === "hello" && typeof d.token === "string" && d.token.length >= 32) {
          const sharedOk = verifyTokenSharedStorage(d.token);
          /* Unter http(s): ist sharedOk immer true (gleiche Tab-sessionStorage);
             unter file:// erlaubt nur ein nachgewiesener gemeinsamer Storage Schreiboperationen. */
          if ((location.protocol === "http:" || location.protocol === "https:") && !sharedOk) return;
          childAcceptedToken = d.token;
          childStorageVerified = sharedOk;
          emitChildReady();
          return;
        }
        if (d._gppAgent === "req") {
          if (!childAcceptedToken || d.token !== childAcceptedToken) return;
          const reply = payload => {
            try { window.parent.postMessage({ _gppAgent: "res", token: childAcceptedToken, reqId: d.reqId, ...payload }, targetOrigin()); } catch (e) {}
          };
          if (!ALLOWED_METHODS.has(d.method) || !localAdapter || !Object.prototype.hasOwnProperty.call(localAdapter, d.method) || typeof localAdapter[d.method] !== "function") {
            reply({ ok: false, error: `Methode "${d.method}" wird von ${localAdapter ? localAdapter.toolId : "dieser Ansicht"} nicht angeboten.` });
            return;
          }
          if (d.method === "applyProposal" && !childStorageVerified) {
            /* Falls Browser (z. B. strikte file://-Partitionierung) keinen gemeinsamen
               Storage zwischen Eltern- und Kind-Frame belegen kann, uebernimmt der
               Offline-Pfad im Elternfenster (nach dessen clickEvent.isTrusted-Pruefung). */
            reply({ ok: true, result: { handled: false } });
            return;
          }
          try {
            if (localAdapter.ready) await localAdapter.ready;
            const result = await localAdapter[d.method](d.args || {});
            reply({ ok: true, result });
          } catch (e) {
            reply({ ok: false, error: String((e && e.message) || e) });
          }
        }
        return;
      }

      /* Elternfenster (index.html) */
      if (!frameEl || ev.source !== frameEl.contentWindow) return;
      if (d._gppAgent === "boot") {
        sendHello();
        return;
      }
      if (!parentToken || d.token !== parentToken) return;
      if (d._gppAgent === "ready") {
        childReadyToolId = String(d.toolId || "");
        frameNavigating = false;
        const waiters = readyWaiters.splice(0, readyWaiters.length);
        waiters.forEach(w => w.resolve(childReadyToolId));
      } else if (d._gppAgent === "res" && pending.has(d.reqId)) {
        const entry = pending.get(d.reqId);
        pending.delete(d.reqId);
        clearTimeout(entry.timer);
        if (d.ok) entry.resolve(d.result);
        else entry.reject(new Error(d.error || "Unbekannter Werkzeugfehler"));
      }
    });
  }

  const api = {
    isEmbedded,
    register(adapter) {
      localAdapter = adapter || null;
      if (isEmbedded && localAdapter) {
        if (childAcceptedToken) emitChildReady();
        else {
          try { window.parent.postMessage({ _gppAgent: "boot", toolId: localAdapter.toolId || "" }, targetOrigin()); } catch (e) {}
        }
      }
      return localAdapter;
    },
    local() { return localAdapter; },
    notifyNavigating() {
      childReadyToolId = "";
      frameNavigating = true;
    },
    isNavigating() { return frameNavigating; },
    attachFrame(iframe) {
      frameEl = iframe;
      if (!parentToken) parentToken = makeToken();
      if (frameEl) {
        frameEl.addEventListener("load", () => {
          sendHello();
        });
        sendHello();
      }
    },
    activeToolId() {
      if (frameEl) return childReadyToolId;
      return localAdapter ? (localAdapter.toolId || "") : "";
    },
    async resolveActiveToolId(timeoutMs = 3500) {
      if (!frameEl) return localAdapter ? (localAdapter.toolId || "") : "";
      if (childReadyToolId && !frameNavigating) return childReadyToolId;
      return await this.waitFrameReady(timeoutMs);
    },
    waitFrameReady(timeoutMs = 4500) {
      if (!frameEl) return Promise.resolve(localAdapter ? (localAdapter.toolId || "") : "");
      sendHello();
      if (childReadyToolId && !frameNavigating) return Promise.resolve(childReadyToolId);
      return new Promise(resolve => {
        const timer = setTimeout(() => { frameNavigating = false; resolve(childReadyToolId || ""); }, timeoutMs);
        readyWaiters.push({ resolve: id => { clearTimeout(timer); resolve(id); } });
      });
    },
    async call(method, args = {}, timeoutMs = 6000) {
      if (!frameEl) {
        if (!localAdapter || typeof localAdapter[method] !== "function") {
          throw new Error(`Kein aktives Werkzeug mit Methode "${method}".`);
        }
        if (localAdapter.ready) await localAdapter.ready;
        return await localAdapter[method](args);
      }
      await this.waitFrameReady(3500);
      if (!frameEl.contentWindow) throw new Error("Eingebettetes Werkzeug ist nicht geladen.");
      const reqId = ++seq;
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
          pending.delete(reqId);
          reject(new Error(`Zeitüberschreitung bei Werkzeugaufruf "${method}".`));
        }, timeoutMs);
        pending.set(reqId, { resolve, reject, timer });
        sendHello();
        frameEl.contentWindow.postMessage({ _gppAgent: "req", token: parentToken, reqId, method, args }, targetOrigin());
      });
    },
  };
  if (typeof window !== "undefined") window.gppAgentHost = api;
  return api;
})();

/* Katalogarbeit-Agent in Hauptfenstern nachladen (index.html und Standalone-Tools).
   Im eingebetteten #app-frame bleibt die Seitenleiste stumm, damit keine zweite
   Schublade innerhalb des iframes erscheint. */
if (typeof document !== "undefined" && typeof window !== "undefined" && !gppAgentHost.isEmbedded && !window.GPP_NO_AGENT) {
  const _bootAgentScript = () => {
    if (document.getElementById("gpp-agent-script") || window.gppAgent) return;
    const s = document.createElement("script");
    s.id = "gpp-agent-script";
    s.src = `${_GPP_CORE_BASE_URL}gpp-agent.js?v=${GPP_AGENT_SCRIPT_VERSION}`;
    s.defer = true;
    s.onerror = () => console.warn("gpp-agent.js konnte nicht geladen werden — Katalogarbeit-Assistent deaktiviert.");
    document.head.appendChild(s);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", _bootAgentScript);
  else _bootAgentScript();
}
/* ==GPP-CORE-END== */
