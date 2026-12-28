#!/usr/bin/env bash
# Fixture checks only. No provider client or deployment inputs.
set -euo pipefail
cd -- "$(dirname -- "$0")"
python3 -B test-runner-client.py
python3 -B test-writer.py
python3 -B test-reply-drop.py
python3 -B test-staff-approval.py
python3 -B test-service.py
python3 -B test-github-plan.py
python3 -B test-first-install.py
python3 -B test-github-writer.py
python3 -B test-verify-job.py
python3 -B test-github-writer-dispatch.py
python3 -B test-hosted-admission.py
python3 -B test-compute-route.py
