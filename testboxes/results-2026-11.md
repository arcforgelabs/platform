# Test-box results, November 2026 (paused)

Status: **paused** by Samuel at 04:14 UTC 6 Nov 2026. Issue #804, Deploy record #809. The sweep tool and plan files stay in place; nothing runs on a schedule, so no box starts until someone runs `platform-testbox sweep` again.

All numbers are from synthetic data on new boxes, one box per plan, one run each unless a run number is given. The suite is in `scripts/testbox/suite/`; its layers are in [README.md](README.md#the-suite).

## Result in one line

The whole path works on both providers: the gateway's service keys, our Crabbox fork (`0.80.0-arcforge-22f70b8`), the Golden Config and OpenClaw's own Kova tests (12 of 12 pass on every box that ran them). Every run deleted its box.

## Vultr, run `20261105T234532Z` (Ubuntu 24.04.5: run before #838 pinned 26.04)

| Plan | CPU | US$/month | sysbench 1 thread / all | Memory MiB/s | Disk randread IOPS (p99 µs) | fsync IOPS (p99 µs) | 7z MIPS | Sandbox image build ms | Sandbox start median / max ms | SQLite smoke ms | OpenClaw layer s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `vhp-4c-8gb-amd` (shared) | EPYC Rome | 48 | 1268 / 5108 | 10392 | 78343 (700) | 1336 (95) | 14623 | 33512 | 223 / 301 | 1378 | 1795 of 1800 |
| `voc-g-4c-16gb-80s-amd` (dedicated) | EPYC Rome | 120 | 1680 / 6672 | 5810 | 128441 (391) | 5355 (29) | 22678 | 21924 | 151 / 160 | 758 | 1571 |
| `vx1-g-4c-16g-240s` | EPYC Turin | 111.69 | 1698 / 3605 | 19269 | 291296 (179) | 21298 (2) | 19143 | 15762 | 89 / 97 | 533 | 1462 |

`vx1` has by far the fastest disk and memory. Its all-thread score is only 2.1 times its 1-thread score, so its 4 vCPUs may be 2 cores with SMT.

## Linode (Ubuntu 26.04.1)

| Run | Plan | CPU | US$/month | sysbench 1 thread / all | Memory MiB/s | Disk randread IOPS (p99 µs) | fsync IOPS (p99 µs) | Sandbox image build ms | Sandbox start median / max ms | SQLite smoke ms |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 `125803Z` | `g6-dedicated-4` | EPYC 7642 | 72 | 569 / 1192 | 12797 | 65229 (1401) | 1978 (33) | 28163 | 164 / 527 | 1073 |
| 1 | `g6-standard-4` | EPYC 7713 | 48 | 1275 / 4929 | 5199 | 70354 (872) | 2143 (83) | 31039 | 188 / 216 | 1009 |
| 2 `140609Z` | `g6-dedicated-4` | EPYC 7713 | 72 | 1282 / 2787 | 7246 | 69910 (815) | 1719 (194) | 28298 | 196 / 231 | 1009 |
| 2 | `g6-standard-4` | EPYC 7713 | 48 | 1222 / 5041 | 5182 | 63449 (840) | 1803 (200) | 38801 | 207 / 241 | 1199 |
| 3 `230527Z` | `g6-dedicated-4` | EPYC 7642 | 72 | 571 / 1195 | 6377 | 25152 (7242) | 1844 (64) | 26327 | 172 / 182 | 1110 |
| 3 | `g6-standard-4` | EPYC 7713 | 48 | 1269 / 5069 | 4966 | 64276 (831) | 2122 (200) | 31474 | 219 / 239 | 1102 |
| 4 `20261106T012654Z` | `g6-dedicated-4` | EPYC 7713 | 72 | 1289 / 2820 | 11637 | 58817 (1155) | 2220 (41) | 30256 | 206 / 217 | 984 |
| 4 | `g6-standard-4` | EPYC 7642 | 48 | 562 / 2233 | 2943 | 74218 (1368) | 3062 (24) | 32349 | 156 / 172 | 1154 |

Kova ran only in run 4 (12 of 12 pass on both). Runs 1 to 3 had no Kova result: the suite's Kova files were in a subfolder that Crabbox did not sync (fixed in #829). OpenClaw layer in run 4: 1693 s (dedicated) and 1779 s (standard) of 1800 s.

## Findings

1. **Linode does not hold a CPU model to a plan.** In 4 runs each Linode plan got the older EPYC 7642 at least once. On a 7642 the 1-thread score is about half. Dedicated did not buy a faster CPU.
2. **Vultr is steadier and, at the top, faster.** Vultr `voc-g` (dedicated) beat every Linode box on CPU, disk and SQLite. `vx1` was the fastest box for disk, memory, sandbox start and SQLite.
3. **The OpenClaw layer (Kova) took 24 to 30 minutes on 4-CPU boxes.** The 30-minute limit was too short; #838 made it 60 minutes and the box TTL 120 minutes.
4. **Vultr boxes ran Ubuntu 24.04** until #838 pinned OS 2760 (Ubuntu 26.04 LTS x64). The Vultr numbers above are from 24.04.
5. **Kova gives pass or fail, not times.** The manifest has no per-scenario timing, so the "Gateway load time" Samuel asked for is not measured yet. The sandbox start and SQLite numbers are the nearest measured signals.

## Not done (open work)

- **The 7-plan sweep for the Power and Plus tiers** (#832, started 02:42 UTC 6 Nov on main eaf3985) was still running at the pause. See the section below.
- **Gateway load time per box.** Save Kova's per-scenario timings (`gateway-performance`, `bundled-plugin-startup`, `agent-cold-warm-message`) into the manifest.
- **Load with 1-3 users and several sandboxed agents at once.** Kova is single-user. This is the test that answers "1 or 2 dedicated CPUs for Plus".
- **A rerun of the Vultr plans on Ubuntu 26.04** after #838.
- **Bare metal** (`vbm-*`): off until Vultr confirms hourly billing in writing.
- **Hands-free keys** (#825): the Vultr service user and its key were made by hand steps; the minter should make them.
- **Owner key removal** from `apply/vultr-identities.env`, after Samuel confirms the Vultr owner API access is off.
- **Invoices**: check the Vultr and Linode invoices against `billed_hours` in Deploy record #809.
- **Upstream Crabbox fix** for the Vultr `/account` 403: only when Samuel asks (our fork has the fix).

## The 7-plan sweep at the pause

The sweep runs as root under `sudo -n platform-testbox`, and the operator list has no stop command, so it could not be stopped from an operator shell. Each box is deleted by Crabbox after its run (`--stop-after always`) and has a 120-minute TTL. At 04:15 UTC 3 plans had finished (`linode-g6-dedicated-2`, `linode-g7-premium-4`, `vultr-vhp-2c-4gb-amd`), `vultr-voc-c-2c-4gb` was running, and `vultr-voc-g-1c-4gb`, `vultr-voc-g-2c-8gb` and `vultr-vx1-g-2c-8g` were left. Their results are added here when the sweep ends.

Gap: a `platform-testbox stop` command would let an operator end a sweep early.
