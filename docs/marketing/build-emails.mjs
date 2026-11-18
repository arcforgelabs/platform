// Builds the draft marketing emails from copy.json into emails/.
// Usage: node build-emails.mjs   (no network, no send; output is plain HTML for SendGrid's code editor)
// Email HTML needs literal colours and tables: mail apps ignore CSS variables and most layout CSS.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = here;
const copy = JSON.parse(fs.readFileSync(path.join(root, "copy.json"), "utf8"));
const out = path.join(root, "emails");
fs.mkdirSync(out, { recursive: true });

// Brand: docs/brand/README.md palette (dark, red, white, light). Body stays light for mail-app dark modes.
const C = { dark: "#0e1015", red: "#ff5c5c", white: "#fafafa", light: "#f4f4f5", ink: "#18181b", muted: "#52525b", rule: "#e4e4e7" };
const FONT = "Geist, 'Segoe UI', Helvetica, Arial, sans-serif";
const MONO = "'JetBrains Mono', Menlo, Consolas, monospace";
const LOGO = "https://arcforge.au/assets/icons/apple-touch-icon.png";
const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const tag = (url, campaign) => url + (url.includes("?") ? "&" : "?") + copy.utm.replace("{campaign}", campaign);

function shell({ title, preheader, body, reason }) {
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light only"><title>${esc(title)}</title></head>
<body style="margin:0;padding:0;background:${C.light};">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">${esc(preheader)}&#8199;&#65279;&#847;&#8199;&#65279;&#847;</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:${C.light};">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border:1px solid ${C.rule};border-radius:12px;overflow:hidden;">
<tr><td style="background:${C.dark};padding:20px 28px;">
  <table role="presentation" cellpadding="0" cellspacing="0"><tr>
  <td style="vertical-align:middle;"><img src="${LOGO}" width="36" height="36" alt="" style="display:block;border-radius:8px;"></td>
  <td style="vertical-align:middle;padding-left:12px;font-family:${FONT};font-size:17px;font-weight:700;letter-spacing:3px;color:${C.white};">ARC FORGE</td>
  </tr></table>
</td></tr>
<tr><td style="height:4px;background:${C.red};font-size:0;line-height:0;">&nbsp;</td></tr>
${body}
<tr><td style="padding:20px 28px 28px;border-top:1px solid ${C.rule};font-family:${FONT};font-size:12px;line-height:18px;color:${C.muted};">
  ${esc(reason)}<br>
  <a href="{{{unsubscribe}}}" style="color:${C.muted};">Unsubscribe</a> &middot;
  <a href="{{{unsubscribe_preferences}}}" style="color:${C.muted};">Email settings</a> &middot;
  <a href="https://arcforge.au/privacy#emails" style="color:${C.muted};">Privacy</a><br>
  {{Sender_Name}} &middot; {{Sender_Address}}, {{Sender_City}} {{Sender_State}} {{Sender_Zip}}
</td></tr>
</table></td></tr></table></body></html>
`;
}

function button(label, href) {
  return `<table role="presentation" cellpadding="0" cellspacing="0"><tr><td style="border-radius:8px;background:${C.red};">
  <a href="${esc(href)}" style="display:inline-block;padding:13px 22px;font-family:${FONT};font-size:15px;font-weight:700;color:${C.dark};text-decoration:none;border-radius:8px;">${esc(label)} &rarr;</a></td></tr></table>`;
}

function onsale(key, p) {
  const rows = p.rows.map(([k, v], i) => `<tr>
  <td style="padding:11px 0;${i ? `border-top:1px solid ${C.rule};` : ""}font-family:${MONO};font-size:12px;letter-spacing:1px;text-transform:uppercase;color:${C.muted};width:42%;">${esc(k)}</td>
  <td style="padding:11px 0;${i ? `border-top:1px solid ${C.rule};` : ""}font-family:${FONT};font-size:15px;font-weight:600;color:${C.ink};">${esc(v)}</td></tr>`).join("");
  const body = `<tr><td style="padding:32px 28px 8px;font-family:${FONT};">
  <div style="font-family:${MONO};font-size:12px;letter-spacing:2px;color:${C.muted};">YOU ASKED US TO TELL YOU</div>
  <h1 style="margin:10px 0 6px;font-size:30px;line-height:36px;color:${C.ink};">${esc(p.plan)} is on sale.</h1>
  <p style="margin:0 0 20px;font-size:17px;line-height:26px;color:${C.muted};">${esc(p.tagline)}</p>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 24px;">${rows}</table>
  ${button(p.cta, tag(p.url, "onsale-" + key))}
  <p style="margin:22px 0 24px;font-size:13px;line-height:20px;color:${C.muted};">This is the one email you asked for about ${esc(p.plan)}. We do not email you about it again.</p>
</td></tr>`;
  return shell({ title: p.subject, preheader: p.preheader, body,
    reason: `You get this email because you pressed Notify me for ${p.plan} on arcforge.au.` });
}

function news(id, n) {
  const items = n.items.map((it, i) => `<tr><td style="padding:16px 0;${i ? `border-top:1px solid ${C.rule};` : ""}font-family:${FONT};">
  <div style="font-family:${MONO};font-size:12px;color:${C.muted};">0${i + 1}</div>
  <div style="margin:4px 0 4px;font-size:18px;font-weight:700;color:${C.ink};">${esc(it.title)}</div>
  <div style="font-size:15px;line-height:23px;color:${C.muted};">${esc(it.text)} <a href="${esc(tag(it.link, id))}" style="color:${C.ink};font-weight:600;">See more</a></div>
</td></tr>`).join("");
  const body = `<tr><td style="padding:32px 28px 8px;font-family:${FONT};">
  <div style="font-family:${MONO};font-size:12px;letter-spacing:2px;color:${C.muted};">ARC FORGE NEWS &middot; DECEMBER 2026</div>
  <h1 style="margin:10px 0 18px;font-size:28px;line-height:34px;color:${C.ink};">We are open.</h1>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 20px;">${items}</table>
  ${button("See the plans", tag("https://arcforge.au/pricing", id))}
  <p style="margin:22px 0 24px;font-size:13px;line-height:20px;color:${C.muted};">We send news at most once a month.</p>
</td></tr>`;
  return shell({ title: n.subject, preheader: n.preheader, body,
    reason: "You get this email because you asked for Arc Forge news and offers on arcforge.au." });
}

const made = [];
for (const [key, p] of Object.entries(copy.onsale)) {
  fs.writeFileSync(path.join(out, `onsale-${key}.html`), onsale(key, p)); made.push(`onsale-${key}.html`);
}
for (const [id, n] of Object.entries(copy.news)) {
  fs.writeFileSync(path.join(out, `${id}.html`), news(id, n)); made.push(`${id}.html`);
}
const e = copy.enterprise_reply;
fs.writeFileSync(path.join(out, "enterprise-reply.txt"), `Subject: ${e.subject}\n\n${e.body}\n`); made.push("enterprise-reply.txt");
console.log(made.join("\n"));
