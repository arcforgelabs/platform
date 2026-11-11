// Merge the runtime part of the rendered Recommended setup into this OpenClaw
// env's openclaw.json (platform#804). Runs inside `ocm env exec`, which sets
// OPENCLAW_HOME, as Kova's own support scripts expect.
import fs from "node:fs";
import path from "node:path";

const i = process.argv.indexOf("--setup");
if (i < 0 || !process.argv[i + 1]) throw new Error("usage: arcforge-apply-recommended-setup.mjs --setup <recommended-setup.json>");
const setup = JSON.parse(fs.readFileSync(process.argv[i + 1], "utf8"));
const stateDir = process.env.OPENCLAW_STATE_DIR || path.join(process.env.OPENCLAW_HOME ?? "", ".openclaw");
if (!process.env.OPENCLAW_STATE_DIR && !process.env.OPENCLAW_HOME) throw new Error("OPENCLAW_HOME is not set");
const configPath = process.env.OPENCLAW_CONFIG_PATH || path.join(stateDir, "openclaw.json");
const config = fs.existsSync(configPath) ? JSON.parse(fs.readFileSync(configPath, "utf8")) : {};

// Gateway auth, bind, secrets and storage are left out on purpose: they need
// Cloudflare Access and R2, and Kova's own Gateway checks need its settings.
config.agents = { ...config.agents, defaults: { ...config.agents?.defaults, sandbox: setup.agents.defaults.sandbox } };
config.tools = { ...config.tools, ...setup.tools };
config.session = { ...config.session, ...setup.session };
config.skills = { ...config.skills, ...setup.skills };
config.plugins = { ...config.plugins, entries: { ...config.plugins?.entries, "memory-core": setup.plugins.entries["memory-core"] } };

fs.mkdirSync(path.dirname(configPath), { recursive: true });
fs.writeFileSync(configPath, JSON.stringify(config, null, 2) + "\n");
console.log(`arcforge-recommended-setup: applied the recommended runtime settings to ${configPath}`);
