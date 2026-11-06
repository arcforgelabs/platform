// Merge the runtime part of the rendered Golden Config into this OpenClaw
// env's openclaw.json (platform#804). Runs inside `ocm env exec`, which sets
// OPENCLAW_HOME, as Kova's own support scripts expect.
import fs from "node:fs";
import path from "node:path";

const i = process.argv.indexOf("--golden");
if (i < 0 || !process.argv[i + 1]) throw new Error("usage: arcforge-apply-golden.mjs --golden <golden.json>");
const golden = JSON.parse(fs.readFileSync(process.argv[i + 1], "utf8"));
const stateDir = process.env.OPENCLAW_STATE_DIR || path.join(process.env.OPENCLAW_HOME ?? "", ".openclaw");
if (!process.env.OPENCLAW_STATE_DIR && !process.env.OPENCLAW_HOME) throw new Error("OPENCLAW_HOME is not set");
const configPath = process.env.OPENCLAW_CONFIG_PATH || path.join(stateDir, "openclaw.json");
const config = fs.existsSync(configPath) ? JSON.parse(fs.readFileSync(configPath, "utf8")) : {};

// Gateway auth, bind, secrets and storage are left out on purpose: they need
// Cloudflare Access and R2, and Kova's own Gateway checks need its settings.
config.agents = { ...config.agents, defaults: { ...config.agents?.defaults, sandbox: golden.agents.defaults.sandbox } };
config.tools = { ...config.tools, ...golden.tools };
config.session = { ...config.session, ...golden.session };
config.skills = { ...config.skills, ...golden.skills };
config.plugins = { ...config.plugins, entries: { ...config.plugins?.entries, "memory-core": golden.plugins.entries["memory-core"] } };

fs.mkdirSync(path.dirname(configPath), { recursive: true });
fs.writeFileSync(configPath, JSON.stringify(config, null, 2) + "\n");
console.log(`arcforge-golden: applied the Golden runtime settings to ${configPath}`);
