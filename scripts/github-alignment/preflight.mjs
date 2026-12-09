import { execFileSync } from "node:child_process";
import { execGhRead, execPlainGh } from "../lib/plain-gh.mjs";
import { parseGithubResponse } from "../pr-lib/gh-api-preflight.mjs";

const server = "https://octopool.arcforge.au";
const pool = "maintainers";
const repository = "arcforgelabs/platform";
const loginCommand = `octopool login --server ${server} --pool ${pool}`;
const options = { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"], timeout: 15_000 };

function checkRead() {
  try {
    const name = execGhRead(["api", "--hostname", "github.com", `repos/${repository}`, "--jq", ".full_name"], options);
    if (name.trim().toLowerCase() !== repository) {
      throw new Error("Unexpected repository");
    }
    console.log(`GitHub read access verified for ${repository}.`);
    return true;
  } catch (error) {
    if (error.code === "PLATFORM_GH_INVALID_PIN") {
      console.error(error.message);
    } else {
      console.error(error.code === "ENOENT"
        ? "GitHub CLI is missing from PATH. Install the native GitHub CLI and reopen this shell."
        : `GitHub could not verify read access to ${repository}. Check connectivity and the native GitHub CLI login for github.com.`);
    }
    return false;
  }
}

function checkOctopool() {
  let session;
  try {
    session = JSON.parse(execFileSync("octopool", ["whoami", "--json"], options));
  } catch (error) {
    console.error(error.code === "ENOENT"
      ? "Octopool is missing from PATH. Install the verified Octopool release and reopen this shell."
      : `Octopool could not read its saved login. Run ${loginCommand}.`);
    return false;
  }
  if (typeof session?.server !== "string" || session.server.replace(/\/$/, "") !== server ||
      session.pool !== pool || typeof session.login !== "string" || !session.login ||
      (process.env.OCTOPOOL_URL && process.env.OCTOPOOL_URL.replace(/\/$/, "") !== server) ||
      (process.env.OCTOPOOL_POOL && process.env.OCTOPOOL_POOL !== pool)) {
    console.error(`Octopool is pointed at another server or pool. Check OCTOPOOL_URL and OCTOPOOL_POOL, then run ${loginCommand}.`);
    return false;
  }

  try {
    execFileSync("octopool", ["health"], options);
  } catch (error) {
    const rejected = /\b(?:401 Unauthorized|invalid_auth)\b/i.test(error.stderr ?? "");
    console.error(rejected
      ? `Octopool rejected its caller token. Check for an OCTOPOOL_TOKEN override and run ${loginCommand}.`
      : "Octopool health could not be verified. Check the service connection and pool access.");
    return false;
  }

  try {
    // Included headers force the protected native call, including a fresh policy check.
    const result = execPlainGh(["api", "--hostname", "github.com", "--method", "GET", "user", "--include"], options);
    const { body, status } = parseGithubResponse(result);
    if (status !== "200" || typeof body?.login !== "string" ||
        body.login.toLowerCase() !== session.login.toLowerCase()) {
      console.error("The protected GitHub CLI login differs from the Octopool login. Check the active GitHub account and token overrides.");
      return false;
    }
    console.log("Octopool policy and the protected GitHub CLI login verified. GitHub checks write permission when you submit an operation.");
    return true;
  } catch (error) {
    const policyFailure = /string rewrite policy unavailable or invalid/i.test(error.stderr ?? "");
    console.error(policyFailure
      ? "Octopool login passed, but its rewrite policy could not be loaded or validated. Check the Octopool service and local policy configuration."
      : "The protected GitHub CLI probe failed. Check the native GitHub CLI login and Octopool configuration.");
    return false;
  }
}

const args = process.argv.slice(2);
if (args.length > 1 || (args.length === 1 && args[0] !== "--read-only")) {
  console.error("Usage: node scripts/github-alignment/preflight.mjs [--read-only]");
  process.exitCode = 2;
} else {
  const readReady = checkRead();
  const writerReady = args[0] === "--read-only" || checkOctopool();
  process.exitCode = readReady && writerReady ? 0 : 1;
}
