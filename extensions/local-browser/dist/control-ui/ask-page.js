const fields = [
  ["text", "Text", "text"],
  ["color", "Text color", "color"],
  ["background", "Background color", "color"],
  ["fontSize", "Font size", "number", 6, 120],
  ["padding", "Padding", "number", 0, 128],
  ["margin", "Margin", "number", 0, 128],
];

function describeEdits(marker) {
  return fields.flatMap(([key, label, type]) => {
    if (!Object.hasOwn(marker.edits ?? {}, key)) return [];
    const value = marker.edits[key];
    return [`${label}: ${type === "number" ? `${value} px` : value}`];
  });
}

function markerLabel(marker) {
  return marker.name || (marker.target ? "Selected element" : "Page area");
}

export function annotationAction(url, failed = false) {
  if (failed) return "Annotate";
  let page;
  try {
    page = new URL(url);
  } catch {
    return "Annotate";
  }
  if (!["http:", "https:"].includes(page.protocol)) return "Annotate";
  const host = page.hostname.replace(/\.$/, "");
  const localPreview = host === "localhost" || host.endsWith(".localhost") ||
    /^127(?:\.\d{1,3}){3}$/.test(host) ||
    host === "[::1]" || host === "0.0.0.0";
  return localPreview ? "Ask for changes" : "Ask Agent";
}

export function badgePosition(rect, width, height, used) {
  const step = 25;
  const clamp = (value, size) => Math.max(1, Math.min(value, size - step));
  const anchorX = clamp((rect.x + rect.width) * width - 14, width);
  const anchorY = clamp(rect.y * height - 8, height);
  for (let radius = 0; radius <= used.length; radius++) {
    for (let dx = -radius; dx <= radius; dx++) {
      const dy = radius - Math.abs(dx);
      const left = clamp(anchorX + dx * step, width);
      for (const y of dy ? [anchorY - dy * step, anchorY + dy * step] : [anchorY]) {
        const top = clamp(y, height);
        if (used.every(badge => Math.abs(badge.x - left) >= step || Math.abs(badge.y - top) >= step)) {
          return { x: left, y: top };
        }
      }
    }
  }
  return { x: anchorX, y: anchorY };
}

export function annotationMessage(markers) {
  const lines = [
    markers.length === 1 ? "1 marked area on the attached page." : `${markers.length} marked areas on the attached page.`,
  ];
  for (const marker of markers) {
    const note = marker.note.trim();
    const edits = describeEdits(marker);
    const changes = edits.length ? `Proposed edits: ${edits.join(", ")}` : "";
    if (note || changes) lines.push(`Marker ${marker.number} · ${[note, changes].filter(Boolean).join(" · ")}`);
  }
  return lines.join("\n");
}

function activate({ request, observe }) {
  const panels = new Map();
  const limit = 6;
  let active;
  let recentToolbar;
  let hint;
  let hintOwner;
  const toolbarId = crypto.randomUUID();
  let toolbarCount = 0;

  function element(tag, className, label) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (label !== undefined) node.textContent = label;
    return node;
  }

  function button(label, action, className = "") {
    const control = element("button", className, label);
    control.type = "button";
    control.onclick = action;
    return control;
  }

  function labelToolbar(control) {
    const name = element("span", "oc-ask-button-label");
    const description = element("span");
    description.hidden = true;
    description.id = `oc-ask-hint-${toolbarId}-${++toolbarCount}`;
    const namespace = "http://www.w3.org/2000/svg";
    const icon = document.createElementNS(namespace, "svg");
    icon.setAttribute("viewBox", "0 0 20 20");
    icon.setAttribute("aria-hidden", "true");
    const outline = document.createElementNS(namespace, "path");
    outline.setAttribute("d", "M7 3H4a1 1 0 0 0-1 1v3m10-4h3a1 1 0 0 1 1 1v3M3 13v3a1 1 0 0 0 1 1h3");
    const pointer = document.createElementNS(namespace, "path");
    pointer.setAttribute("d", "m9 8 8 4-4 1-1 4Z");
    icon.append(outline, pointer);
    control.replaceChildren(icon, name, description);
    control.setAttribute("aria-describedby", description.id);
    return { name, description };
  }

  function toolbarInstruction(action) {
    if (action === "Ask for changes") return "Point at an item to suggest a change";
    if (action === "Ask Agent") return "Point at an item to ask about it";
    return "Point at an item or mark an area";
  }

  function hideToolbarHint(control) {
    if (hintOwner !== control) return;
    hint.hidden = true;
    hintOwner = undefined;
  }

  function showToolbarHint(control) {
    if (control.disabled) return;
    if (!hint) {
      hint = element("div", "oc-ask-hint");
      hint.setAttribute("role", "tooltip");
      hint.setAttribute("aria-hidden", "true");
      document.body.append(hint);
    }
    hintOwner = control;
    const instruction = toolbarInstruction(control.getAttribute("aria-label"));
    hint.replaceChildren(element("span", "", instruction), element("kbd", "", "Ctrl+Shift+."));
    hint.hidden = false;
    const rect = control.getBoundingClientRect();
    hint.style.left = `${Math.max(8, Math.min(rect.left, window.innerWidth - hint.offsetWidth - 8))}px`;
    hint.style.top = `${rect.bottom + 6}px`;
  }

  function selectionPointer() {
    const pointer = element("span", "oc-ask-pointer");
    const namespace = "http://www.w3.org/2000/svg";
    const icon = document.createElementNS(namespace, "svg");
    icon.setAttribute("viewBox", "0 0 24 24");
    const tip = document.createElementNS(namespace, "path");
    tip.setAttribute("d", "M3 20.5 4.4 9.2a8.1 8.1 0 1 1 7.8 9.2L3 20.5Z");
    const center = document.createElementNS(namespace, "circle");
    center.setAttribute("cx", "12.4");
    center.setAttribute("cy", "10.3");
    center.setAttribute("r", "2.2");
    icon.append(tip, center);
    pointer.append(icon);
    pointer.hidden = true;
    pointer.setAttribute("aria-hidden", "true");
    return pointer;
  }

  function tabFor(panel) {
    return window.__OPENCLAW_NATIVE_BROWSER__?.tabs?.find(tab => tab.id === panel.activeHostedTabId);
  }

  function descendantsAt(x, y) {
    let node = document.elementFromPoint(x, y);
    while (node?.shadowRoot) {
      const next = node.shadowRoot.elementFromPoint(x, y);
      if (!next || next === node) break;
      node = next;
    }
    return node;
  }

  function parent(node) {
    return node.parentElement ?? node.getRootNode().host;
  }

  function current(draft) {
    const { panel, tab, sessionKey, path } = draft;
    const selected = tabFor(panel);
    return active === draft && panel.isConnected && panel.browserPanelIsOpen() &&
      panel.sessionKey === sessionKey && location.pathname === path &&
      selected?.id === tab.id && selected.url === tab.url && selected.failed === tab.failed && !selected.loading;
  }

  function close(draft, restore = false) {
    if (active !== draft) return;
    const live = restore && current(draft);
    active = undefined;
    draft.observer?.disconnect();
    draft.listeners?.abort();
    draft.resize?.disconnect();
    clearTimeout(draft.timeout);
    clearTimeout(draft.hoverTimer);
    draft.layer?.remove();
    draft.control.setAttribute("aria-pressed", "false");
    if (live) draft.panel.selectHostedTab(draft.tab.id);
  }

  // Open the stock Inspect element mode. It captures the viewport and hands presentation
  // back to the panel while we collect marks. The regular browser menu stays available.
  function start(panel, control) {
    hideToolbarHint(control);
    if (active?.panel === panel) {
      close(active, true);
      return;
    }
    const tab = tabFor(panel);
    const root = panel.shadowRoot ?? panel;
    const trigger = root?.querySelector('.bp-toolbar-menu-anchor [aria-haspopup="menu"]');
    if (!panel.browserPanelIsOpen() || !tab?.url || tab.loading || !trigger) return;
    if (active) close(active, true);
    if (root.querySelector(".bp-overlay--inspect")) panel.selectHostedTab(tab.id);

    const draft = { panel, tab, control, path: location.pathname, sessionKey: panel.sessionKey,
      markers: [], nextNumber: 1, focusAtStart: root.activeElement ?? document.activeElement,
      listeners: new AbortController() };
    active = draft;
    control.setAttribute("aria-pressed", "true");
    const sync = () => {
      if (!current(draft)) return close(draft);
      if (!draft.menuRequested) {
        // The lazy menu can retain its items while closed or leaving. Its click
        // handler discards selections until the overlay has actually opened.
        if (trigger.getAttribute("aria-expanded") !== "true") return;
        const menuId = trigger.getAttribute("aria-controls");
        const menu = menuId && (root.querySelector(`#${CSS.escape(menuId)}`) ?? document.getElementById(menuId));
        const item = menu?.querySelector('[role="menuitem"][data-value="inspect"]');
        if (menu?.inert || !item || item.disabled || item.getAttribute("aria-disabled") === "true") return;
        draft.menuRequested = true;
        item.click();
      }
      const overlay = root.querySelector(".bp-overlay--inspect");
      const image = overlay?.parentElement.querySelector(".bp-shot");
      if (draft.layer && (!draft.layer.isConnected || image !== draft.image ||
          image.getAttribute("src") !== draft.snapshot.dataUrl)) return close(draft);
      if (draft.layer || !image?.naturalWidth || image.getAttribute("src") !== draft.snapshot?.dataUrl) return;
      clearTimeout(draft.timeout);
      mountEditor(draft, overlay, image);
    };

    draft.observer = new MutationObserver(sync);
    draft.observer.observe(root, { childList: true, subtree: true, attributes: true,
      attributeFilter: ["class", "aria-expanded", "inert", "disabled", "aria-disabled"] });
    root.addEventListener("load", sync, { capture: true, signal: draft.listeners.signal });
    draft.timeout = setTimeout(() => {
      if (active !== draft) return;
      close(draft, true);
      control.title = "Could not open the picker. Try again when the page has loaded.";
    }, 5000);
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    sync();
    requestAnimationFrame(sync);
  }

  function format(value, limit = 140) {
    return String(value ?? "").replace(/\s+/g, " ").trim().slice(0, limit);
  }

  function point(layer, event) {
    const rect = layer.getBoundingClientRect();
    const clamp = value => Math.min(1, Math.max(0, value));
    return { x: clamp((event.clientX - rect.left) / rect.width),
      y: clamp((event.clientY - rect.top) / rect.height) };
  }

  function region(a, b) {
    return { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y),
      width: Math.abs(a.x - b.x), height: Math.abs(a.y - b.y) };
  }

  function drawBox(box, rect) {
    for (const name of ["x", "y", "width", "height"]) {
      box.style.setProperty(`--mark-${name}`, `${rect[name] * 100}%`);
    }
  }

  async function pickElement(draft, at) {
    const { cssWidth: width, cssHeight: height } = draft.snapshot;
    const hit = { x: Math.min(width - 1, at.x * width), y: Math.min(height - 1, at.y * height) };
    const result = await request({ type: "inspect", tabId: draft.tab.id, ...hit });
    const node = result?.ok && result.node;
    if (!node?.rect) return null;
    const { x, y, width: w, height: h } = node.rect;
    const clamp = n => Math.min(1, Math.max(0, n));
    const rect = region({ x: clamp(x / width), y: clamp(y / height) },
      { x: clamp((x + w) / width), y: clamp((y + h) / height) });
    if (!(rect.width > 0 && rect.height > 0)) return null;
    const tag = format(node.tag, 32);
    const id = format(node.id, 60);
    return { rect, target: `${tag}${id ? `#${id}` : ""}`, name: format(node.name),
      pick: { ...hit, tag: node.tag, id: node.id, name: node.name } };
  }

  function adjustRequest(draft, markers, preview) {
    return request({ type: "ask-adjust", tabId: draft.tab.id, url: draft.tab.url, preview,
      targets: markers.filter(marker => marker.pick).map(marker => ({ number: marker.number,
        ...marker.pick, edits: marker.edits ?? {} })) });
  }

  function adjustedBounds(original, reply) {
    const clamp = value => Math.min(1, Math.max(0, value));
    const { width, height, x, y } = original;
    return region({ x: clamp(x / reply.cssWidth), y: clamp(y / reply.cssHeight) },
      { x: clamp((x + width) / reply.cssWidth), y: clamp((y + height) / reply.cssHeight) });
  }

  async function adjustForm(draft, marker, card, inline, title, compare, onBack, onApply) {
    const defaults = await adjustRequest(draft, [marker], false);
    if (!current(draft) || card.hidden || !card.contains(inline)) return;
    const form = element("form", "oc-ask-adjust-form");
    const inputs = new Map();
    const error = element("div", "oc-ask-error");
    error.setAttribute("role", "alert");
    error.textContent = defaults?.ok ? "" : (defaults?.error || "Could not read the selected element.");
    const values = defaults?.defaults?.[0];
    const grid = element("div", "oc-ask-adjust-grid");
    if (values) for (const [key, label, type, min, max] of fields) {
      const row = element("label", key === "text" ? "oc-ask-adjust-text" : "", label);
      const input = element("input");
      input.type = type === "color" ? "text" : type;
      input.value = marker.edits?.[key] ?? "";
      if (type === "color") {
        input.pattern = "#[0-9a-fA-F]{6}";
        input.title = "Enter a hex color such as #3366CC";
        input.maxLength = 7;
        const color = element("input");
        color.type = "color";
        color.setAttribute("aria-label", `Pick ${label.toLowerCase()}`);
        const rgb = values[key]?.match(/^rgb\((\d+), (\d+), (\d+)\)$/);
        const original = rgb ? `#${rgb.slice(1).map(v => Number(v).toString(16).padStart(2, "0")).join("")}` : values[key];
        input.placeholder = /^#[0-9a-f]{6}$/i.test(original ?? "") ? original : "Custom";
        color.value = marker.edits?.[key] ?? (/^#[0-9a-f]{6}$/i.test(original ?? "") ? original : "#ffffff");
        color.oninput = () => { input.value = color.value; };
        input.oninput = () => { if (input.validity.valid && input.value) color.value = input.value; };
        const colors = element("span", "oc-ask-color-controls");
        colors.append(input, color);
        row.append(colors);
      } else {
        if (type === "number") {
          input.min = min;
          input.max = max;
          input.setAttribute("aria-label", `${label} in pixels`);
          input.placeholder = values[key]?.match(/^(-?[\d.]+)px$/)?.[1] ?? "Mixed";
          const measure = element("span", "oc-ask-measure");
          const unit = element("span", "oc-ask-unit", "px");
          unit.setAttribute("aria-hidden", "true");
          measure.append(input, unit);
          row.append(measure);
        } else {
          input.maxLength = 500;
          input.disabled = values.text === null;
          input.placeholder = values.text ?? "Text unavailable";
          row.append(input);
        }
      }
      inputs.set(key, input);
      grid.append(row);
    }

    const actions = element("div", "oc-ask-actions");
    const back = button("Note", onBack, "oc-ask-quiet");
    const apply = element("button", "oc-ask-primary", "Apply");
    apply.disabled = !values;
    const reset = button("Reset", () => {
      for (const input of inputs.values()) input.value = "";
      form.requestSubmit();
    }, "oc-ask-quiet");
    reset.disabled = !values;
    actions.append(back, compare, element("span", "oc-ask-spacer"), reset, apply);
    form.append(grid, error, actions);
    card.replaceChildren(title, form);
    card.classList.add("oc-ask-note--adjust");
    card.style.left = "";
    card.style.top = "";
    form.onsubmit = async event => {
      event.preventDefault();
      const proposed = Object.fromEntries([...inputs].flatMap(([key, input]) => {
        if (!input.value) return [];
        return [[key, input.type === "number" ? input.valueAsNumber : input.value]];
      }));
      for (const control of [apply, reset, back, compare, ...form.querySelectorAll("input")]) control.disabled = true;
      apply.textContent = "Rendering…";
      error.textContent = await onApply(proposed);
      if (!form.isConnected) return;
      apply.textContent = "Apply";
      for (const control of [apply, reset, back, compare, ...form.querySelectorAll("input")]) control.disabled = false;
      if (inputs.get("text")) inputs.get("text").disabled = values.text === null;
    };
    back.focus({ preventScroll: true });
  }

  function mountEditor(draft, overlay, image) {
    const layer = element("div", "oc-ask-layer");
    const surface = element("div", "oc-ask-surface");
    surface.tabIndex = -1;
    const pointer = selectionPointer();
    const outline = element("div", "oc-ask-outline");
    outline.hidden = true;
    const marked = element("div", "oc-ask-marks");
    const card = element("section", "oc-ask-note");
    card.hidden = true;
    const adjusted = element("img", "oc-ask-adjusted");
    adjusted.alt = "Proposed changes on the current page";
    adjusted.hidden = true;
    const status = element("div", "oc-ask-status");
    status.setAttribute("role", "status");
    const compare = button("Original", () => {
      adjusted.hidden = !adjusted.hidden;
      refresh();
    }, "oc-ask-quiet");
    compare.hidden = true;
    draft.layer = layer;
    draft.image = image;
    let badges = [];
    let editedMarker;

    async function renderAdjustments(markers) {
      if (!markers.some(marker => Object.keys(marker.edits ?? {}).length)) {
        draft.adjusted = undefined;
        adjusted.hidden = true;
        refresh();
        return "";
      }
      draft.rendering = true;
      try {
        const reply = await adjustRequest(draft, markers, true);
        if (!current(draft)) return "";
        if (!reply?.ok || !reply.dataUrl) return reply?.error || "Could not render these changes.";
        const image = new Image();
        image.src = reply.dataUrl;
        try { await image.decode(); } catch { return "Could not show these changes."; }
        if (!current(draft)) return "";
        draft.adjusted = { image, boxes: new Map(reply.rects.map(({ number, rect }) =>
          [number, adjustedBounds(rect, reply)])) };
        adjusted.src = reply.dataUrl;
        adjusted.hidden = false;
        refresh();
        return "";
      } finally {
        draft.rendering = false;
      }
    }
    async function attach(line) {
      if (draft.rendering || !draft.markers.length || !current(draft)) return;
      showPointer();
      showOutline();
      if (!draft.adjusted && draft.markers.some(marker => Object.keys(marker.edits ?? {}).length)) {
        const error = await renderAdjustments(draft.markers);
        if (!current(draft) || card.hidden || !card.contains(line)) return;
        if (error) {
          status.textContent = error;
          return;
        }
      }
      status.textContent = addAnnotationToChat(draft) ? "" : "Could not attach the annotation. Check the chat’s attachment limit.";
    }

    function positionBadges() {
      const positions = [];
      for (const { badge, rect } of badges) {
        const position = badgePosition(rect, layer.clientWidth, layer.clientHeight, positions);
        positions.push(position);
        badge.style.left = `${position.x}px`;
        badge.style.top = `${position.y}px`;
      }
    }

    function refresh() {
      marked.replaceChildren();
      badges = [];
      for (const marker of draft.markers) {
        const box = element("div", "oc-ask-mark");
        box.toggleAttribute("data-area", !marker.pick);
        const rect = (!adjusted.hidden && draft.adjusted?.boxes.get(marker.number)) || marker.rect;
        drawBox(box, rect);
        const badge = button(String(marker.number), () => { if (!draft.rendering) edit(marker); }, "oc-ask-badge");
        badge.setAttribute("aria-label", `Edit marker ${marker.number}`);
        badges.push({ badge, rect });
        marked.append(box, badge);
      }
      positionBadges();
      compare.hidden = !draft.adjusted;
      compare.textContent = adjusted.hidden ? "Changes" : "Original";
      positionCard();
    }

    function positionCard() {
      if (card.hidden || !editedMarker || card.classList.contains("oc-ask-note--adjust")) return;
      const { anchor, number, pick } = editedMarker;
      const adjustedRect = !adjusted.hidden && draft.adjusted?.boxes.get(number);
      const rect = adjustedRect || editedMarker.rect;
      const anchorY = adjustedRect ? rect.y + rect.height / 2 : anchor.y;
      const { clientWidth: width, clientHeight: height } = layer;
      const left = rect.x * width;
      const right = (rect.x + rect.width) * width;
      const above = rect.y * height - card.offsetHeight - 13;
      const below = (rect.y + rect.height) * height + 8;
      let x = left + 8;
      let y = above >= 8 ? above : below;
      if (pick && right + 14 + card.offsetWidth <= width - 8) {
        x = right + 14;
        y = anchorY * height - card.offsetHeight / 2;
      } else if (pick && left - 8 - card.offsetWidth >= 8) {
        x = left - 8 - card.offsetWidth;
        y = anchorY * height - card.offsetHeight / 2;
      }
      card.style.left = `${Math.max(8, Math.min(x, width - card.offsetWidth - 8))}px`;
      card.style.top = `${Math.max(8, Math.min(y, height - card.offsetHeight - 8))}px`;
    }

    function edit(marker) {
      editedMarker = marker;
      status.textContent = "";
      card.classList.remove("oc-ask-note--adjust");
      const heading = element("div", "oc-ask-note-title");
      heading.append(element("span", "oc-ask-number", String(marker.number)),
        element("span", "oc-ask-target-label", markerLabel(marker)));
      const remove = button("×", () => {
        draft.markers.splice(draft.markers.indexOf(marker), 1);
        editedMarker = undefined;
        card.hidden = true;
        if (Object.keys(marker.edits ?? {}).length) {
          draft.adjusted = undefined;
          adjusted.hidden = true;
        }
        refresh();
        surface.focus({ preventScroll: true });
      }, "oc-ask-quiet oc-ask-remove");
      remove.title = "Remove marker";
      remove.setAttribute("aria-label", "Remove marker");
      const note = element("textarea");
      note.value = marker.note;
      note.maxLength = 500;
      note.rows = 1;
      note.placeholder = "Add a comment…";
      note.setAttribute("aria-label", `Note ${marker.number}`);
      note.oninput = () => { marker.note = note.value; };
      const line = element("form", "oc-ask-comment-line");
      note.onkeydown = event => {
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
          event.preventDefault();
          line.requestSubmit();
        }
      };
      if (marker.pick) line.append(button("Adjust", () => {
        if (draft.rendering) return;
        void adjustForm(draft, marker, card, line, heading, compare, () => edit(marker), async edits => {
          const changed = draft.markers.map(entry => entry === marker ? { ...entry, edits } : entry);
          const error = await renderAdjustments(changed);
          if (!error && current(draft)) marker.edits = edits;
          return error;
        });
      }, "oc-ask-quiet"));
      const confirm = element("button", "oc-ask-primary oc-ask-confirm", "✓");
      confirm.type = "submit";
      confirm.setAttribute("aria-label", "Add annotation to chat");
      confirm.title = "Add annotation to chat";
      line.onsubmit = async event => {
        event.preventDefault();
        if (remove.disabled) return;
        remove.disabled = true;
        try {
          await attach(line);
        } finally {
          remove.disabled = false;
        }
      };
      line.append(note, compare, remove, confirm);
      card.replaceChildren(line);
      card.hidden = false;
      positionCard();
      note.focus({ preventScroll: true });
    }

    function showOutline(rect) {
      outline.hidden = !rect;
      if (rect) drawBox(outline, rect);
    }

    function showPointer(at) {
      pointer.hidden = !at;
      surface.toggleAttribute("data-ask-pointer", Boolean(at));
      if (!at) return;
      pointer.style.left = `${at.x * 100}%`;
      pointer.style.top = `${at.y * 100}%`;
      pointer.classList.toggle("oc-ask-pointer--left", (1 - at.x) * layer.clientWidth < 24);
      pointer.classList.toggle("oc-ask-pointer--below", at.y * layer.clientHeight < 24);
    }

    let drag;
    let picking = false;
    let hoverVersion = 0;
    surface.onpointermove = event => {
      if (!adjusted.hidden) return showPointer();
      const at = point(layer, event);
      if (drag?.id === event.pointerId) {
        showPointer();
        outline.dataset.kind = "region";
        showOutline(region(drag.start, at));
        return;
      }
      showPointer(event.pointerType === "touch" ? undefined : at);
      if (picking) return;
      const version = ++hoverVersion;
      outline.dataset.kind = "element";
      clearTimeout(draft.hoverTimer);
      draft.hoverTimer = setTimeout(async () => {
        const target = await pickElement(draft, at);
        if (current(draft) && version === hoverVersion) showOutline(target?.rect);
      }, 70);
    };
    surface.onpointerleave = () => {
      showPointer();
      if (drag) return;
      hoverVersion++;
      showOutline();
    };
    surface.onpointerdown = event => {
      if (event.button !== 0 || drag || picking || draft.rendering) return;
      event.preventDefault();
      if (draft.markers.length >= limit) {
        edit(draft.markers.at(-1));
        return;
      }
      if (!adjusted.hidden) {
        if (editedMarker) edit(editedMarker);
        return;
      }
      hoverVersion++;
      card.hidden = true;
      showPointer();
      drag = { id: event.pointerId, start: point(layer, event), x: event.clientX, y: event.clientY };
      surface.setPointerCapture(event.pointerId);
    };
    surface.onpointercancel = () => { drag = undefined; showPointer(); showOutline(); };
    surface.onpointerup = async event => {
      if (drag?.id !== event.pointerId) return;
      const start = drag;
      drag = undefined;
      const at = point(layer, event);
      picking = true;
      const marker = Math.hypot(event.clientX - start.x, event.clientY - start.y) >= 7
        ? { rect: region(start.start, at) }
        : await pickElement(draft, at);
      picking = false;
      if (!current(draft)) return;
      showOutline();
      if (!marker || marker.rect.width === 0 || marker.rect.height === 0) {
        status.textContent = "Choose another point or drag around an area";
        return;
      }
      marker.number = draft.nextNumber++;
      marker.note = "";
      marker.anchor = at;
      draft.markers.push(marker);
      draft.adjusted = undefined;
      refresh();
      edit(marker);
    };

    layer.onkeydown = event => {
      if (event.key === "Escape") {
        event.stopPropagation();
        if (!card.hidden) {
          card.hidden = true;
          surface.focus({ preventScroll: true });
        } else {
          close(draft, true);
          draft.control.focus();
        }
      }
    };
    layer.append(adjusted, surface, outline, marked, pointer, card, status);
    overlay.after(layer);
    const root = draft.control.getRootNode();
    if (draft.focusAtStart === (root.activeElement ?? document.activeElement)) {
      surface.focus({ preventScroll: true });
    }
    const position = () => {
      const stage = overlay.parentElement.getBoundingClientRect();
      const bounds = image.getBoundingClientRect();
      layer.style.left = `${bounds.left - stage.left}px`;
      layer.style.top = `${bounds.top - stage.top}px`;
      layer.style.width = `${bounds.width}px`;
      layer.style.height = `${bounds.height}px`;
    };
    position();
    draft.resize = new ResizeObserver(() => {
      if (!layer.isConnected) return;
      position();
      positionBadges();
      positionCard();
    });
    draft.resize.observe(image);
    draft.resize.observe(overlay.parentElement);
  }

  function annotatedImage(draft) {
    const canvas = element("canvas");
    const image = draft.adjusted?.image ?? draft.image;
    const scale = Math.min(1, 1600 / Math.max(image.naturalWidth, image.naturalHeight));
    canvas.width = Math.round(image.naturalWidth * scale);
    canvas.height = Math.round(image.naturalHeight * scale);
    const { width, height } = canvas;
    const ctx = canvas.getContext("2d");
    const accent = getComputedStyle(draft.layer.querySelector(".oc-ask-outline")).borderTopColor;
    ctx.drawImage(image, 0, 0, width, height);
    ctx.lineWidth = 2;
    const radius = 10;
    ctx.font = "bold 12px system-ui";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const badges = [];
    for (const marker of draft.markers) {
      const { number } = marker;
      const rect = draft.adjusted?.boxes.get(number) ?? marker.rect;
      const x = rect.x * width;
      const y = rect.y * height;
      ctx.strokeStyle = accent;
      ctx.setLineDash(marker.pick ? [] : [5, 3]);
      ctx.strokeRect(x, y, rect.width * width, rect.height * height);
      ctx.setLineDash([]);
      const badge = badgePosition(rect, width, height, badges);
      badges.push(badge);
      const cx = Math.min(badge.x + 11.5, width - radius);
      const cy = Math.min(badge.y + 11.5, height - radius);
      ctx.beginPath();
      ctx.arc(cx, cy, radius, 0, Math.PI * 2);
      ctx.fillStyle = accent;
      ctx.fill();
      ctx.strokeStyle = "#ffffff";
      ctx.stroke();
      ctx.fillStyle = "#101014";
      ctx.fillText(String(number), cx, cy + 1);
    }
    return canvas.toDataURL("image/png");
  }

  function addAnnotationToChat(draft) {
    const page = new URL(draft.tab.url);
    const title = format(draft.tab.title) || page.hostname;
    const event = new CustomEvent("openclaw:browser-annotation", { cancelable: true, detail: {
      dataUrl: annotatedImage(draft), fileName: "annotated-page.png",
      modelContext: annotationMessage(draft.markers),
      card: { title, displayUrl: page.hostname, markedRegionCount: draft.markers.length,
        inspectedElement: draft.markers.some(marker => Boolean(marker.pick)) },
    } });
    window.dispatchEvent(event);
    if (event.defaultPrevented) close(draft, true);
    return event.defaultPrevented;
  }

  const sync = () => {
    if (active && !current(active)) close(active);
    for (const [panel, { control, name, description }] of panels) {
      const tab = tabFor(panel);
      const action = annotationAction(tab?.url, tab?.failed);
      if (name.textContent !== action) {
        name.textContent = action;
        description.textContent = toolbarInstruction(action);
        control.setAttribute("aria-label", action);
        if (hintOwner === control) showToolbarHint(control);
      }
      control.disabled = active?.panel !== panel && (!panel.browserPanelIsOpen() || !tab?.url || tab.loading);
      if (control.disabled) hideToolbarHint(control);
    }
  };
  window.addEventListener("openclaw:native-browser-state", sync);

  const shortcut = event => {
    if (event.key === "Escape" && hintOwner) {
      hideToolbarHint(hintOwner);
      event.preventDefault();
      return;
    }
    if (event.defaultPrevented || event.repeat || !event.ctrlKey || !event.shiftKey ||
        event.altKey || event.metaKey || event.code !== "Period" ||
        event.composedPath().some(target => target?.isContentEditable ||
          target?.matches?.("input, textarea, select, [role='textbox']"))) return;
    const control = active?.control ?? recentToolbar;
    if (!control?.isConnected || control.disabled) return;
    event.preventDefault();
    control.click();
  };
  window.addEventListener("keydown", shortcut);

  const stopObserving = observe((message, reply) => {
    if (!reply?.ok) return;
    if (message.type === "snapshot" && active?.tab.id === message.tabId) {
      if (!(reply.cssWidth > 0 && reply.cssHeight > 0 && reply.dataUrl)) return;
      if (!active.layer) active.snapshot = reply;
      else if (active.snapshot.dataUrl !== reply.dataUrl || active.snapshot.cssWidth !== reply.cssWidth ||
          active.snapshot.cssHeight !== reply.cssHeight) close(active, true);
      return;
    }
    if (message.type !== "present") return;
    if (!message.visible || !message.rect) return sync();
    for (const [panel, { control }] of panels) {
      if (!control.isConnected) {
        hideToolbarHint(control);
        panels.delete(panel);
      }
    }
    const { x, y, width, height } = message.rect;
    let panel = descendantsAt(x + width / 2, y + height / 2);
    while (panel && panel.getAttribute("data-native-browser-scope") !== message.scope) panel = parent(panel);
    const root = panel?.shadowRoot ?? panel;
    const address = root?.querySelector(".bp-toolbar-location");
    if (!address || !panel.sessionKey) return;
    let control = panels.get(panel)?.control;
    if (!control?.isConnected) {
      control = button("", () => start(panel, control), "oc-ask-button");
      const label = labelToolbar(control);
      control.setAttribute("aria-pressed", "false");
      control.setAttribute("aria-keyshortcuts", "Control+Shift+.");
      control.onpointerenter = () => showToolbarHint(control);
      control.onpointerleave = () => hideToolbarHint(control);
      control.onfocus = () => showToolbarHint(control);
      control.onblur = () => hideToolbarHint(control);
      address.before(control);
      address.closest(".bp-toolbar")?.setAttribute("data-oc-ask-toolbar", "");
      panels.set(panel, { control, ...label });
    }
    recentToolbar = control;
    sync();
  });
  return () => {
    stopObserving();
    window.removeEventListener("openclaw:native-browser-state", sync);
    window.removeEventListener("keydown", shortcut);
    if (active) close(active, true);
    hint?.remove();
    for (const { control } of panels.values()) {
      const toolbar = control.closest(".bp-toolbar");
      control.remove();
      if (!toolbar?.querySelector(".oc-ask-button")) toolbar?.removeAttribute("data-oc-ask-toolbar");
    }
    panels.clear();
  };
}

export default {
  id: "arcforgelabs-robo-local-browser",
  activate() {
    const bridge = window.__OPENCLAW_ASK_PAGE__;
    if (window !== window.top || bridge?.version !== 1) return;
    return activate(bridge);
  },
};
