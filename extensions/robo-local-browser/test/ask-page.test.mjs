import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const manifest = JSON.parse(readFileSync(new URL("../openclaw.plugin.json", import.meta.url)));
const { default: ui } = await import(new URL(`../${manifest.controlUi.entry}`, import.meta.url));

test("the packaged entry leaves browser-only clients alone", () => {
  const window = {};
  window.top = window;
  const previous = globalThis.window;
  globalThis.window = window;
  try {
    assert.equal(ui.id, manifest.id);
    assert.equal(ui.activate(), undefined);
  } finally {
    globalThis.window = previous;
  }
});

test("the installed entry mounts and removes the desktop toolbar contribution", () => {
  function element(tag) {
    return {
      tag, isConnected: true, attributes: new Map(), children: [],
      setAttribute(name, value) { this.attributes.set(name, value); },
      getAttribute(name) { return this.attributes.get(name); },
      removeAttribute(name) { this.attributes.delete(name); },
      append(...children) { this.children.push(...children); },
      replaceChildren(...children) { this.children = children; },
      remove() { this.isConnected = false; },
      closest() { return toolbar; },
    };
  }

  const toolbar = element("toolbar");
  const controls = [];
  toolbar.querySelector = () => controls.find(control => control.isConnected);
  let installed;
  const address = { before(control) { installed = control; controls.push(control); }, closest: () => toolbar };
  const panel = Object.assign(element("openclaw-browser-panel"), {
    sessionKey: "agent:main:main",
    activeHostedTabId: "local-tab",
    browserPanelIsOpen: () => true,
    querySelector: selector => selector === ".bp-toolbar-location" ? address : null,
  });
  panel.setAttribute("data-native-browser-scope", "local-test");
  let stopped = false;
  let sync;
  const tab = { id: panel.activeHostedTabId, url: "http://127.0.0.1/", loading: false };
  const window = {
    addEventListener(type, listener) { if (type === "openclaw:native-browser-state") sync = listener; },
    removeEventListener() {},
    __OPENCLAW_NATIVE_BROWSER__: { tabs: [tab] },
    __OPENCLAW_ASK_PAGE__: {
      version: 1,
      observe(callback) {
        callback({ type: "present", visible: true, scope: "local-test",
          rect: { x: 0, y: 0, width: 400, height: 300 } }, { ok: true });
        return () => { stopped = true; };
      },
    },
  };
  window.top = window;
  const previous = { window: globalThis.window, document: globalThis.document };
  Object.assign(globalThis, { window, document: {
    createElement: element, createElementNS: (_, tag) => element(tag), elementFromPoint: () => panel,
  } });
  try {
    const dispose = ui.activate();
    assert.equal(installed.children[1].textContent, "Ask Agent");
    assert.ok(toolbar.attributes.has("data-oc-ask-toolbar"));
    assert.equal(installed.disabled, false);
    tab.loading = true;
    sync();
    assert.equal(installed.disabled, true);
    const first = installed;
    const disposeNext = ui.activate();
    dispose();
    assert.ok(stopped);
    assert.equal(first.isConnected, false);
    assert.equal(installed.isConnected, true);
    assert.equal(toolbar.attributes.has("data-oc-ask-toolbar"), true);
    disposeNext();
    assert.equal(installed.isConnected, false);
    assert.equal(toolbar.attributes.has("data-oc-ask-toolbar"), false);
  } finally {
    Object.assign(globalThis, previous);
  }
});
