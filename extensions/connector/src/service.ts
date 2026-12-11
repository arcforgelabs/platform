// The connector's background run: once a minute, read the console's wanted
// settings, apply them through stock OpenClaw config, and report back. The
// box always dials out; the console never calls into a box.
import { readFile, rename, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { ConsoleError, type ConsoleClient } from "./tickets.js";
import { applyWrites, CONTRACT_VERSION, plan, readFields, remember, type BoxConfig, type FieldName, type SyncState, type Wanted } from "./sync.js";

export const CONNECTOR_VERSION = "0.2.0";
export const EVERY_MS = 60_000;
const STATE_FILE = "connector-sync.json";

export type Box = {
  /** The current config snapshot. */
  read(): BoxConfig;
  /** One transactional config write. */
  write(mutate: (draft: BoxConfig) => void): Promise<void>;
  /** The agent whose picture and name the console sets; none when unclear. */
  agentId(cfg: BoxConfig): string | undefined;
  openclawVersion: string;
};

export async function loadState(dir: string): Promise<SyncState & { applied: number }> {
  try {
    const s = JSON.parse(await readFile(join(dir, STATE_FILE), "utf8"));
    if (s && typeof s === "object" && s.last && typeof s.last === "object") return { ...s, applied: Number(s.applied) || 0 };
  } catch {
    // First run, or a damaged file: start again; the console resends.
  }
  return { applied: 0, last: {} };
}

async function saveState(dir: string, state: SyncState & { applied: number }): Promise<void> {
  const file = join(dir, STATE_FILE);
  await writeFile(`${file}.tmp`, JSON.stringify(state), { mode: 0o600 });
  await rename(`${file}.tmp`, file);
}

/** One run. Returns what it reported. */
export async function syncOnce(client: ConsoleClient, box: Box, stateDir: string): Promise<{ applied_version: number; results: Record<string, string> }> {
  const state = await loadState(stateDir);
  const fresh = (await client.request("GET", `/api/connector/wanted?after=${state.applied}`)) as Wanted | null;
  if (fresh) {
    if (fresh.contract !== CONTRACT_VERSION) throw new Error(`The console sent contract ${fresh.contract}; this connector knows ${CONTRACT_VERSION}. Update the connector.`);
    state.wanted = fresh;
  }
  const cfg = box.read();
  const agentId = box.agentId(cfg);
  const p = plan(state.wanted, readFields(cfg, agentId, state), state);
  if (p.writes.length) {
    try {
      await box.write((draft) => applyWrites(draft, agentId, p, state));
    } catch {
      for (const [name] of p.writes) p.results[name] = "failed";
    }
  }
  const have = readFields(box.read(), agentId, state);
  for (const [name, value] of p.writes) {
    if (name === "agent.name" && have[name] !== value) p.results[name] = "failed";
  }
  remember(state, have, p.results);
  const version = state.wanted?.version ?? 0;
  const report = {
    contract: CONTRACT_VERSION,
    applied_version: version,
    fields: have,
    results: p.results as Record<FieldName, string>,
    status: {
      openclaw: box.openclawVersion,
      connector: CONNECTOR_VERSION,
      observed_at: Date.now(),
    },
  };
  try {
    await client.request("POST", "/api/connector/report", report);
  } catch (e) {
    // The console never wrote that version for this box (for example after a
    // restore): forget it and read the whole wanted state again next run.
    if (e instanceof ConsoleError && e.status === 409) {
      await saveState(stateDir, { applied: 0, last: state.last, avatar: state.avatar });
    }
    throw e;
  }
  state.applied = version;
  await saveState(stateDir, state);
  return { applied_version: version, results: p.results as Record<string, string> };
}
