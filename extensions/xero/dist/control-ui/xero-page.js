const errors = {
  service: "The Gateway’s Xero service is not running yet. Check again shortly. For a separately managed service, use the connector CLI on its host.",
  input: "Check the 32-character Client ID, Xero login email and HTTPS address.",
  existing: "A connection already exists. Check it before making changes.",
  client: "This host already has a different Xero app. Ask the owner to check its Client ID.",
  email: "Use the approved Xero login email and choose that same account at Xero.",
  denied: "No credentials were saved here. If you approved the wrong organisation, open its Connected Apps in Xero and disconnect this dedicated app before retrying.",
  one: "This Gateway needs one organisation. Open Connected Apps in each unwanted Xero organisation and disconnect this dedicated app there before retrying.",
  scope: "Xero did not confirm a read-only grant with offline access. Check existing permissions in Xero before retrying.",
  organisation: "Xero could not confirm the organisation. Check your Xero permissions.",
  encryption: "Ask the host administrator to enable encrypted token storage with Python cryptography.",
  failed: "Could not verify the connection. Check your sign-in, the redirect URL and the host’s network access.",
};

function mount(container, { host }) {
  const root = document.createElement("section");
  root.className = "af-xero";
  container.replaceChildren(root);
  function add(parent, tag, value, cls = "") {
    const node = document.createElement(tag);
    node.textContent = value;
    node.className = cls;
    parent.append(node);
    return node;
  }
  function link(parent, text, href) {
    const a = add(parent, "a", text);
    a.href = href;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    return a;
  }
  const callback = location.origin + "/xero/oauth/callback";
  add(root, "small", "XERO   /   READ ONLY");
  add(root, "h1", "Connect your organisation");
  add(root, "p", "One Xero organisation per Gateway. Anyone with the right tools on this Gateway can use the connection. Review agent access before signing in.");
  const status = add(root, "div", "Checking your connection…", "af-status");
  status.setAttribute("role", "status");
  const setup = add(root, "div", "");
  setup.hidden = true;
  const guide = add(setup, "details", "");
  guide.open = true;
  add(guide, "summary", "1. Register your Xero app once");
  const steps = add(guide, "ol", "");
  const first = add(steps, "li", "Open ");
  link(first, "Xero Developer → My Apps", "https://developer.xero.com/app/manage/");
  first.append(" and select New app. Use a dedicated PKCE app for this Gateway. Signing in again with the same app and login can disconnect another installation.");
  add(steps, "li", "Name the app. Choose Multiple organisations, then Mobile or desktop apps, or AI assistants (PKCE). You’ll connect just one organisation here.");
  add(steps, "li", "Enter your company or application URL. Paste this exact Redirect URL into Xero.");
  const row = add(guide, "div", "", "af-copy");
  add(row, "code", callback);
  const copy = add(row, "button", "Copy URL");
  copy.onclick = async () => {
    try { await navigator.clipboard.writeText(callback); copy.textContent = "Copied"; }
    catch { copy.textContent = "Select and copy the URL"; }
  };
  add(guide, "p", "Using a reverse proxy? Forward GET /xero/oauth/callback at the site root to the Gateway, including the query string, even if OpenClaw uses a path prefix.");
  add(guide, "p", "Review Xero’s terms. If you agree, create the app and copy its Client ID from Configuration. You don’t need a client secret.");
  add(setup, "h2", "2. Sign in to Xero");
  const form = add(setup, "form", "");
  function field(label, type, placeholder) {
    const wrapper = add(form, "label", label);
    const el = add(wrapper, "input", "");
    el.type = type;
    el.placeholder = placeholder;
    el.required = true;
    el.autocomplete = "off";
    return el;
  }
  const client = field("Client ID", "text", "Paste the public Client ID");
  client.pattern = "[0-9a-fA-F]{32}";
  client.title = "32 hexadecimal characters";
  const email = field("Xero sign-in email", "email", "Email used to sign in to Xero");
  add(form, "p", "Use the email that can connect apps for your organisation. It can differ from the app owner’s email. On first setup this becomes the approved login.");
  add(form, "p", "Read settings, invoices, contacts, payments and bank transactions. Offline access keeps you connected.");
  function option(label) {
    const wrapper = add(form, "label", "", "af-option");
    const input = add(wrapper, "input", "");
    input.type = "checkbox";
    wrapper.append(label);
    return input;
  }
  const reports = option("Also read profit and loss, balance sheet and aged reports if your app and Xero role allow them");
  const attachments = option("Also read attachments, including original bills");
  const go = add(form, "button", "Connect to Xero", "af-primary");
  const pending = add(root, "div", "");
  const refresh = add(root, "button", "Check connection");
  refresh.disabled = true;
  let closed = false;
  let timer;
  let revision = 0;
  async function request(action, fields = {}) {
    const turn = ++revision;
    clearTimeout(timer);
    go.disabled = refresh.disabled = true;
    if (action === "start") status.textContent = "Preparing secure sign-in…";
    try {
      const data = await host.request("xero.setup", { action, ...fields });
      if (closed || turn !== revision) return;
      const waiting = ["waiting", "busy"].includes(data.state);
      if (!waiting) pending.replaceChildren();
      if (data.state === "ready") {
        setup.hidden = true;
        status.textContent = "Connected · " + data.organisation + " · Read only. We verified the organisation. Report access is untested and requires Reports permission in Xero.";
        client.value = email.value = "";
      } else if (data.state === "confirm") {
        setup.hidden = true;
        status.textContent = "Connect " + data.organisation + " to this Gateway? Cancel stops setup here. To undo Xero consent, disconnect this dedicated app in Connected Apps for that organisation.";
        const accept = add(pending, "button", "Connect this organisation", "af-primary");
        const cancel = add(pending, "button", "Cancel");
        for (const [button, choice] of [[accept, "confirm"], [cancel, "cancel"]]) {
          button.onclick = () => {
            pending.replaceChildren();
            void request(choice, { confirmation: data.confirmation });
          };
        }
      } else if (data.state === "existing" || data.reason === "existing") {
        setup.hidden = true;
        status.textContent = "Xero credentials are already stored here. Their permissions may be broader than read only. Manage this connection with the operator CLI.";
      } else if (waiting) {
        setup.hidden = true;
        root.scrollTop = 0;
        status.textContent = data.state === "busy" ? "Checking connection…" : "Waiting for Xero. Select one organisation and return here within 10 minutes.";
        if (data.url?.startsWith("https://login.xero.com/identity/connect/authorize?")) {
          pending.replaceChildren();
          link(pending, "Continue to Xero ↗", data.url).className = "af-primary";
        }
        timer = setTimeout(() => request("status"), 2500);
      } else {
        setup.hidden = data.reason === "service";
        status.textContent = data.state === "empty" ? "Ready to set up" : errors[data.reason] || errors.failed;
      }
    } catch {
      if (!closed && turn === revision) status.textContent = "Could not reach Xero setup. Check your Gateway connection and administrator access.";
    } finally {
      if (!closed && turn === revision) go.disabled = refresh.disabled = false;
    }
  }
  form.onsubmit = (event) => {
    event.preventDefault();
    void request("start", { client: client.value.trim(), email: email.value.trim(), redirect: callback,
      reports: reports.checked === true, attachments: attachments.checked === true });
  };
  refresh.onclick = () => request("check");
  if (location.protocol === "https:") void request("check");
  else {
    status.textContent = "Open this Gateway over HTTPS to connect Xero.";
    refresh.hidden = true;
  }
  return { dispose() { closed = true; clearTimeout(timer); root.remove(); } };
}

export default {
  id: "arcforgelabs-xero",
  activate(host) {
    host.ui.registerPage({ id: "connect", label: "Xero", mount });
    host.ui.registerNavigation({ id: "connect", label: "Xero", page: { id: "connect" } });
  },
};
