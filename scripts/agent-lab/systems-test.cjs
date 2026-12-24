// Synthetic guest only. Run from the installed OpenClaw directory.
const assert = require("node:assert/strict");
const { hostname } = require("node:os");
const { chromium } = require("playwright-core");
const { execFileSync } = require("node:child_process");
const { randomUUID } = require("node:crypto");

async function main() {
  assert.equal(hostname(), "iso-fro");
  assert.notEqual(process.getuid(), 0);
  const browser = await chromium.launch({
    executablePath: "/usr/bin/google-chrome",
    args: ["--disable-background-networking", "--disable-dev-shm-usage"],
  });
  try {
    for (const email of ["operator@example.test", "owner@example.test"]) {
      const page = await browser.newPage({
        viewport: { width: 1420, height: 920 },
        extraHTTPHeaders: { "x-lab-identity": email, "x-forwarded-for": "192.0.2.24" },
      });
      page.setDefaultTimeout(20000);
      await page.goto("http://127.0.0.1:18789/systems");
      await page.getByRole("button", { name: /iso-fro Linux/ }).waitFor();
      if (email.startsWith("operator")) {
        await page.getByText("You need admin access to view a desktop.").waitFor();
        assert.equal(await page.locator("openclaw-desktop-panel canvas").count(), 0);
      } else if (process.argv[2] === "verify") {
        await page.getByRole("button", { name: "Take control", exact: true }).click();
        const screen = page.locator("openclaw-desktop-panel canvas").last();
        await screen.click();
        await page.keyboard.press("Control+Alt+t");
        const proof = "/tmp/terminal-" + randomUUID();
        const desktop = (...args) =>
          execFileSync("docker", ["exec", "openclaw-desktop", ...args], { encoding: "utf8" });
        await page.waitForTimeout(2000);
        await page.keyboard.type(
          'test "$(id -u)" = 1000 && test ! -w /etc && test ! -e /home/openclaw && ' +
          'test ! -S /var/run/docker.sock && echo isolated > ' + proof, { delay: 18 },
        );
        await page.keyboard.press("Enter");
        await page.waitForTimeout(1000);
        assert.equal(desktop("cat", proof).trim(), "isolated");
        desktop("rm", proof);
        console.log("PASS member refused, owner controlled isolated TigerVNC through Systems");
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
main().catch((error) => { console.error(error.message); process.exitCode = 1; });
