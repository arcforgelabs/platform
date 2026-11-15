#!/bin/bash
# PID 1 of one job container: start this container's own Docker (Sysbox
# makes that safe without a privileged container), then run the one-job
# runner as the runner user. The runner config leaves the environment first.
set -euo pipefail
config="${CI_JIT_CONFIG:?no runner config}"
unset CI_JIT_CONFIG
dockerd >/var/log/dockerd.log 2>&1 &
for _ in $(seq 1 60); do
  docker info >/dev/null 2>&1 && break
  sleep 1
done
docker info >/dev/null 2>&1 || { echo "ci-entrypoint: Docker did not start" >&2; exit 1; }
cd /home/runner/actions-runner
exec setpriv --reuid=runner --regid=runner --init-groups \
  env -i HOME=/home/runner USER=runner LANG=C.UTF-8 \
  PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  ImageOS=ubuntu24 RUNNER_TOOL_CACHE=/opt/hostedtoolcache AGENT_TOOLSDIRECTORY=/opt/hostedtoolcache \
  ./run.sh --jitconfig "$config"
