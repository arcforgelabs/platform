"""Fixed synthetic workload: no commands or input accepted."""
import os
import signal
import subprocess
import time

signal.signal(signal.SIGTERM, signal.SIG_IGN)
child = subprocess.Popen(['/usr/bin/sleep', '90'], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
print(os.geteuid(), os.getpid(), child.pid, flush=True)
time.sleep(90)
