"""Read only local VM resource counters and session timestamps for staging."""
import concurrent.futures
import json
from pathlib import Path
import subprocess
import time

ROOT = Path('/var/lib/arc-agent-vms')
OUT = Path('/run/arc-console-observations')
HOSTS = {'bbc123': 22511, 'bef456': 22512, 'bst234': 22513}
GUEST = """
import hashlib, json, os, pathlib, shutil, time
assert pathlib.Path('/etc/arc-agent-vm').exists()
def ticks():
    values = list(map(int,open('/proc/stat').readline().split()[1:9]))
    return sum(values), values[3]+values[4]
total,idle=ticks()
time.sleep(1)
end,free=ticks()
mem={line.split(':')[0]:int(line.split()[1]) for line in open('/proc/meminfo') if line.startswith(('MemTotal:', 'MemAvailable:'))}
disk=shutil.disk_usage('/')
sessions=[]
for agent in ['main','bnv789']:
    store=pathlib.Path('/var/lib/arc-agent-lab-HOST/.openclaw/agents') / agent / 'sessions/sessions.json'
    if not store.exists(): continue
    for row in json.loads(store.read_text()).values():
        if isinstance(row.get('updatedAt'),int) and row.get('sessionId'):
            sessions.append([agent,hashlib.sha256(str(row['sessionId']).encode()).hexdigest()[:24],row['updatedAt']])
version=json.loads(pathlib.Path('/opt/arc-agent-lab/current/npm/node_modules/openclaw/package.json').read_text())['version']
print(json.dumps(dict(version=version,os=__import__('platform').freedesktop_os_release()['PRETTY_NAME'],cpu=str(os.cpu_count())+' vCPU',
    ram=round(mem['MemTotal']/1048576,2),cpuUse=round(100*(1-(free-idle)/(end-total)),2),
    memoryUse=round(100*(1-mem['MemAvailable']/mem['MemTotal']),2),
    volumes=[dict(name='/',used=round(disk.used/1e9,1),total=round(disk.total/1e9,1))],sessions=sessions)))
"""

def observe(host):
    result = subprocess.run(['ssh','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
        '-o','UserKnownHostsFile='+str(ROOT/'known'),'-i',str(ROOT/'key'),
        '-p',str(HOSTS[host]),'lab@127.0.0.1',
        f'sudo -u openclaw python3 -I -'], input=GUEST.replace('HOST',host), text=True,
        capture_output=True, timeout=12, check=True)
    row = json.loads(result.stdout)
    path = OUT / host
    now = int(time.time()*1000)
    last = json.loads(path.read_text()) if path.exists() else {}
    row['at'] = now
    row['history'] = [r for r in last.get('history',[]) if now-1800000 <= r[0] < now-5000]
    row['history'].append([now,row.pop('cpuUse'),row.pop('memoryUse')])
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(row))
    tmp.replace(path)

with concurrent.futures.ThreadPoolExecutor(3) as pool:
    while True:
        for host, job in [(h,pool.submit(observe,h)) for h in HOSTS]:
            if job.exception():
                print(host, 'observation unavailable',flush=True)
        time.sleep(58)
