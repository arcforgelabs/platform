"""Resolve the selected role inputs from the retained #1607 checkout and one overlay."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile

import yaml

from ansible import constants as C
from ansible.errors import AnsibleError
from ansible.plugins.lookup import LookupBase


class LookupModule(LookupBase):
    def run(self, terms, variables=None, **kwargs):
        name, repo_root = terms
        if name != 'octopool-1626':
            raise AnsibleError(f'Unknown gateway runner release: {name}')
        role = Path(__file__).resolve().parents[1]
        release = role / 'releases' / name
        # platform-role-self unpacks each main SHA into its own sibling directory;
        # these are tarball checkouts, not Git repositories.
        base = Path(repo_root).resolve().parent / 'aba85749b4943efe44e22c89d4331be5f578fefd'
        base_role = base / 'ansible/roles/gateway-runner'
        manifest = (base_role / 'defaults/main.yml').read_bytes()
        if sha256(manifest).hexdigest() != '5f2ac4d8bdba5e5f9bfa3ecdb55e2b548ca378225c73ba03fcaa2a1b8301c44b':
            raise AnsibleError(f'{name}: unexpected #1607 shelf manifest')
        defaults = yaml.safe_load(manifest)
        tools = defaults['platform_shelf_tools']
        scripts = defaults['platform_mint_scripts']
        paths = {t['dest']: str(base / t['src']) for t in tools + scripts}
        output = Path(tempfile.mkdtemp(dir=C.DEFAULT_LOCAL_TMP))
        sources = {}
        for line in (release / 'SHA256SUMS').read_text().splitlines():
            digest, relative = line.split()
            dest = output / relative
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(base_role / relative, dest)
            sources[dest.name] = (dest, digest)
        subprocess.run(['/usr/bin/patch', '--batch', '--forward', '--fuzz=0', '-p1', '-i', release / 'release.diff'],
                       cwd=output, check=True, stdout=subprocess.PIPE)
        for path, digest in sources.values():
            if sha256(path.read_bytes()).hexdigest() != digest:
                raise AnsibleError(f'{name}: unexpected release content for {path.name}')
        paths.update({key: str(path) for key, (path, _) in sources.items()})
        return [dict(sources=paths, tools=tools, scripts=scripts, plain=defaults['platform_shelf_plain'])]
