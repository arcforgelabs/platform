"""Before issuing a build runner, compare the reviewed pin with current CI.

Run from a clean, reviewed main checkout after fetching ci/pinned-disposable-v3.
No API calls or credentials. Only the wrapper and execution host may differ.
"""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
WF = ".github/workflows/"
PIN = "032c04418322896ae68ace6f162468204cb4529f"
LABELS = "    runs-on: [self-hosted, linux, x64, platform-build, \"google-${{ github.run_id }}\"]\n"


def canonical(text, flow):
    _, jobs = text.split("\njobs:\n  disposable:\n")
    wrapper, jobs = jobs.split(f"    uses: arcforgelabs/platform/{WF}disposable-{flow}.yml@{PIN}\n")
    if "secrets:" in wrapper or ": write" in wrapper:
        raise ValueError("Unexpected authority")
    if flow == "ci":
        # Only this exact main-push alternative is absent from the PR-only pin.
        # It evaluates false for every event the reusable workflow admits.
        push_only = (" || (runner.environment == 'self-hosted' && startsWith(runner.name, 'platform-gce-main-')"
                     " && github.event_name == 'push' && github.ref == 'refs/heads/main' && github.ref_protected"
                     " && github.run_attempt == 1 && ((vars.PLATFORM_CI_GOOGLE == 'on' && github.actor_id == '7961255' && github.triggering_actor == github.actor) || vars.PLATFORM_CI_GCE_BASE != '' && github.event.before == vars.PLATFORM_CI_GCE_BASE))")
        end = "((vars.PLATFORM_CI_GOOGLE == 'on' && github.actor_id == '7961255' && github.triggering_actor == github.actor) || github.event.pull_request.head.sha == vars.PLATFORM_CI_DISPOSABLE_SHA)"
        if jobs.count(end + push_only + " }}") != 1:
            raise ValueError("Unexpected main worker selection")
        jobs = jobs.replace(end + push_only + " }}", end + " }}", 1)
        verdict, jobs = jobs.split("  pr-local:\n", 1)
        expected = f"""    permissions: {{}}
    uses: arcforgelabs/platform/{WF}disposable-verdict.yml@{PIN}
    with:
      graph: ${{{{ needs.disposable.result }}}}
      gate: ${{{{ needs.disposable.outputs.gate }}}}
""" + """  disposable-result:
    # Security Review looks up exactly one unprefixed check in this attempt.
    name: ${{ needs.disposable.result == 'skipped' && 'Disposable gate (inactive)' || 'platform/ci-gate' }}
    needs: [disposable, disposable-verdict]
    if: >-
      ${{ always() && needs.disposable.result != 'skipped' &&
          github.event_name == 'pull_request' && github.run_attempt == 1 &&
          github.repository_id == '1409878220' && github.repository == 'arcforgelabs/platform' &&
          github.event.repository.private && github.actor_id == '7961255' &&
          github.event.pull_request.head.repo.id == github.event.repository.id &&
          github.event.pull_request.base.ref == 'main' && !github.event.pull_request.draft &&
          ((vars.PLATFORM_CI_GOOGLE == 'on' && github.triggering_actor == github.actor) || (vars.PLATFORM_CI_DISPOSABLE_SHA != '' &&
          github.event.pull_request.head.ref == vars.PLATFORM_CI_DISPOSABLE_BRANCH &&
          github.event.pull_request.head.sha == vars.PLATFORM_CI_DISPOSABLE_SHA)) }}
    permissions: {}
    runs-on: [self-hosted, linux, x64, platform-build, "google-${{ github.run_id }}"]
    timeout-minutes: 2
    steps:
    - name: Require the complete graph, selected lanes and independent verdict
      env:
        GRAPH: ${{ needs.disposable.result }}
        GATE: ${{ needs.disposable.outputs.gate }}
        VERDICT: ${{ needs.disposable-verdict.result }}
      run: |
        test "$GRAPH" = success && test "$GATE" = success && test "$VERDICT" = success
"""
        if not verdict.endswith(expected) or "always() &&" not in verdict or "secrets:" in verdict:
            raise ValueError("Unexpected outer verdict")
        jobs = "  pr-local:\n" + jobs
        jobs = jobs.replace("    name: ${{ needs.disposable.result == 'skipped' && 'platform/ci-gate' || 'Hosted gate (inactive)' }}", "    name: platform/ci-gate", 1)
        jobs = jobs.replace("    needs: [pr-local, disposable]\n", "    needs: pr-local\n", 1)
        jobs = jobs.replace("      needs.disposable.result == 'skipped' &&\n", "", 1)
        # The reusable graph owns both its failure report and final gate.
        for name in ("pr-failure-report", "ci-gate"):
            block = jobs.split(f"  {name}:\n", 1)[1].split("    runs-on:", 1)[0]
            if "    needs:\n    - disposable\n" not in block or "always() && needs.disposable.result == 'skipped'" not in block:
                raise ValueError(f"Missing disposable exclusion for {name}")
        jobs = jobs.replace("    needs:\n    - disposable\n", "    needs:\n", 2)
        jobs = jobs.replace("always() && needs.disposable.result == 'skipped'", "always()", 2)
    else:
        guard = "    needs: disposable\n    if: ${{ !cancelled() && needs.disposable.result == 'skipped' && ("
        start, tail = jobs.split(guard)
        expr, tail = tail.split(") }}\n", 1)
        if flow == "workflow-sanity":
            expr = "${{ " + expr + " }}"
        jobs = start + "    if: " + expr + "\n" + tail
    jobs, count = re.subn(r"^    runs-on: (?:>-\n(?:      [^\n]*\n)+|ubuntu-latest\n)",
                          LABELS, jobs, flags=re.M)
    if count != (22 if flow == "ci" else 1):
        raise ValueError("Runner inventory changed")
    if flow == "ci":
        start = jobs.index("\n  native-build:")
        end = jobs.index("\n    timeout-minutes:", start) + 1
        native = jobs[start:end]
        if native.count(LABELS) != 1:
            raise ValueError("Expected one native runner selector")
        jobs = jobs[:start] + native.replace(LABELS, LABELS.replace("google-", "google-native-")) + jobs[end:]
    return restrict(jobs, flow)


def guard(flow):
    return """github.event_name == 'pull_request' && github.run_attempt == 1 &&
      !github.event.pull_request.draft && github.actor_id == '7961255' &&
      github.repository_id == '1409878220' && github.repository == 'arcforgelabs/platform' &&
      github.event.repository.private && github.event.pull_request.base.ref == 'main' &&
      github.event.pull_request.head.repo.id == github.event.repository.id &&
      ((vars.PLATFORM_CI_GOOGLE == 'on' && github.actor_id == '7961255' && github.triggering_actor == github.actor) || vars.PLATFORM_CI_DISPOSABLE_SHA != '') &&
      ((vars.PLATFORM_CI_GOOGLE == 'on' && github.actor_id == '7961255' && github.triggering_actor == github.actor) || github.event.pull_request.head.sha == vars.PLATFORM_CI_DISPOSABLE_SHA) &&
      ((vars.PLATFORM_CI_GOOGLE == 'on' && github.actor_id == '7961255' && github.triggering_actor == github.actor) || github.event.pull_request.head.ref == vars.PLATFORM_CI_DISPOSABLE_BRANCH) &&
      github.workflow_ref == format('arcforgelabs/platform/.github/workflows/""" + flow + """.yml@refs/pull/{0}/merge', github.event.pull_request.number)"""


def restrict(jobs, flow):
    gate = guard(flow)
    if flow == "ci":
        jobs = jobs.replace("    if: >-\n      github.event_name", "    if: >-\n      " + gate + " &&\n      github.event_name", 1)
        jobs = jobs.replace("    if: >-\n      ${{ !cancelled()", "    if: >-\n      ${{ " + gate + " &&\n      !cancelled()", 1)
        jobs = jobs.replace("\n    if: ${{ always()", "\n    if: >-\n      ${{ " + gate + " &&\n      always()")
    else:
        start, rest = jobs.split("    if: ", 1)
        expr, rest = rest.split("\n", 1)
        expr = expr.removeprefix("${{ ").removesuffix(" }}")
        jobs = start + "    if: >-\n      ${{ " + gate + " &&\n      (" + expr + ") }}\n" + rest
        return jobs
    jobs = jobs.replace("  ci-gate:\n", "  ci-gate:\n    outputs:\n      gate: ${{ steps.lanes.outcome }}\n", 1)
    return jobs.replace("    - name: Every selected lane passed\n", "    - name: Every selected lane passed\n      id: lanes\n", 1)


def main():
    for flow in ("ci", "native-boat", "workflow-sanity"):
        caller = (ROOT / WF / (flow + ".yml")).read_text()
        frozen = subprocess.check_output(
            ["git", "show", f"{PIN}:{WF}disposable-{flow}.yml"], cwd=ROOT, text=True)
        if canonical(caller, flow) != frozen.split("\njobs:\n")[1]:
            raise SystemExit(f"{flow} changed. Stop and review a new runner pin.")
        print(f"{flow} matches the reviewed job graph")


if __name__ == "__main__":
    main()
