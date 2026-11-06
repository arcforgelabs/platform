#!/usr/bin/env bash
# Machine layer: does the box match its plan, and how fast are CPU and disk?
# Fixed settings, so two runs of one plan compare.
set -uo pipefail
out="$TESTBOX_OUT/machine"
mkdir -p "$out"
want_cpus="$(jq -r .cpus "$TESTBOX_HERE/plan.json")"
want_ram="$(jq -r .ram_gb "$TESTBOX_HERE/plan.json")"
cpus="$(nproc)"
ram_kb="$(awk '/^MemTotal:/ {print $2}' /proc/meminfo)"
# A provider keeps some RAM for itself: 85% of the plan's RAM passes.
gate=pass
[ "$cpus" -eq "$want_cpus" ] || gate=fail
[ "$ram_kb" -ge $(( want_ram * 1024 * 1024 * 85 / 100 )) ] || gate=fail
jq -n --arg gate "$gate" --argjson cpus "$cpus" --argjson want_cpus "$want_cpus" \
  --argjson ram_kb "$ram_kb" --argjson want_ram "$want_ram" \
  --arg model "$(awk -F': ' '/^model name/ {print $2; exit}' /proc/cpuinfo)" \
  --arg kernel "$(uname -r)" --arg os "$(. /etc/os-release; echo "$PRETTY_NAME")" \
  '{gate: $gate, cpus: $cpus, want_cpus: $want_cpus, ram_kb: $ram_kb, want_ram_gb: $want_ram, cpu_model: $model, kernel: $kernel, os: $os}' \
  >"$out/box.json"

for threads in 1 "$cpus"; do
  sysbench cpu --cpu-max-prime=20000 --threads="$threads" --time=30 run >"$out/sysbench-cpu-$threads.txt"
done
sysbench memory --threads="$cpus" --time=20 run >"$out/sysbench-memory.txt"
cd /var/tmp
# SQLite and session writes are small synced writes; memory search is random reads.
fio --name=fsync --rw=write --bs=4k --size=256m --fsync=1 --runtime=60 --time_based \
  --ioengine=psync --output-format=json --output="$out/fio-fsync.json"
fio --name=randread --rw=randread --bs=4k --size=1g --direct=1 --iodepth=32 --runtime=60 --time_based \
  --ioengine=libaio --output-format=json --output="$out/fio-randread.json"
rm -f /var/tmp/fsync.* /var/tmp/randread.*
# Ubuntu 26.04's 7zip package names the command 7z; older ones name it 7zz.
"$(command -v 7zz || command -v 7z)" b -mmt="$cpus" >"$out/7z.txt"
[ "$gate" = pass ]
