"""Materialize the host's three pinned role inputs in Ansible's private controller tempdir."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile

from ansible import constants as C
from ansible.errors import AnsibleError
from ansible.plugins.lookup import LookupBase


class LookupModule(LookupBase):
    def run(self, terms, variables=None, **kwargs):
        name, = terms
        if name != 'octopool-1626':
            raise AnsibleError(f'Unknown gateway runner release: {name}')
        role = Path(__file__).resolve().parents[1]
        release = role / 'releases' / name
        output = Path(tempfile.mkdtemp(dir=C.DEFAULT_LOCAL_TMP))
        sources = {}
        for line in (release / 'SHA256SUMS').read_text().splitlines():
            digest, relative = line.split()
            dest = output / relative
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(role / relative, dest)
            sources[dest.name] = (dest, digest)
        subprocess.run(['/usr/bin/patch', '--batch', '--forward', '--fuzz=0', '-p1', '-i', release / 'release.diff'],
                       cwd=output, check=True, stdout=subprocess.PIPE)
        for path, digest in sources.values():
            if sha256(path.read_bytes()).hexdigest() != digest:
                raise AnsibleError(f'{name}: unexpected release content for {path.name}')
        return [{key: str(path) for key, (path, _) in sources.items()}]
