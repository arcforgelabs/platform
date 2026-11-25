"""Resolve the selected role inputs from the retained #1607 checkout and checked overlays."""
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
        if name not in ('octopool-1626', 'clawhub-allowlist', 'bubblewrap-audit-1628', 'docs-site-openbao-install',
                        'boat-key-1645', 'roboforge-binding-repair-1585', 'binding-field-1666', 'c235hc-combined',
                        'docs-site-openbao-combined', 'docs-site-pilot-diagnostics',
                        'c235hc-gateway-batch-2', 'c235hc-gateway-batch-3', 'c235hc-gateway-batch-4', 'c235hc-gateway-batch-5', 'c235hc-gateway-batch-6', 'c235hc-gateway-batch-7', 'c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            raise AnsibleError(f'Unknown gateway runner release: {name}')
        role = Path(__file__).resolve().parents[1]
        release = role / 'releases' / 'octopool-1626'
        # The installed shelves keep the bytes they were reviewed with. Main's copies of
        # these four files move on with new stacks (#1705), so the releases carry their own.
        pinned = role / 'releases' / 'c235hc-gateway-batch-2'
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
        shelf = '4386f01ca91031c70b9b770cb719bdba5a3c588d'
        previous = '16613ed291fabe040774b454d504f9cff45e87e3'
        previous_checksums = {'platform-customer-gateway': '874bd922c1abefb7e717d1ad93b4920491b5fea03a009456dd981ff072063b5d'}
        if name != 'octopool-1626':
            previous, shelf = shelf, '9a68d104aa262c526dcb5e37db71aff693dbec54'
            previous_checksums = {'platform-tofu': '785ce9309b8e126bcb2b5470214bd81130c449c8124fa40d1250a541c48d6701'}
            wrapper = pinned / 'platform-tofu'
            if sha256(wrapper.read_bytes()).hexdigest() != '3088491e4bfef4aa791324bce5272b868b12287ea7b04bdccaae13aee2f1e991':
                raise AnsibleError(f'{name}: unexpected platform-tofu content')
            paths['platform-tofu'] = str(wrapper)
        if name in ('bubblewrap-audit-1628', 'boat-key-1645'):
            previous, shelf = shelf, '63038a8c37e3e59c8bce2a93946ccd5e35e4f3ae'
            previous_checksums = {'platform-customer-gateway': sources['platform-customer-gateway'][1]}
            audit = role / 'releases' / 'bubblewrap-audit-1628'
            subprocess.run(['/usr/bin/patch', '--batch', '--forward', '--fuzz=0', '-p1',
                            '-i', audit / 'release.patch'],
                           cwd=output, check=True, stdout=subprocess.PIPE)
            for line in (audit / 'SHA256SUMS').read_text().splitlines():
                digest, relative = line.split()
                path = output / relative
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected audit content for {path.name}')
        if name == 'binding-field-1666':
            previous = shelf
            helper = output / 'files/platform-customer-gateway'
            previous_checksums = {'platform-customer-gateway': sha256(helper.read_bytes()).hexdigest()}
            binding = role / 'releases' / name / 'release.patch'
            subprocess.run(['/usr/bin/patch', '--batch', '--forward', '--fuzz=0', '-p1', '-i', binding],
                           cwd=output, check=True, stdout=subprocess.PIPE)
            if sha256(helper.read_bytes()).hexdigest() != 'ba3b90720e4dbb146812b7b51dc3fede6a47fcfb7913ddee24fc11c0ee180903':
                raise AnsibleError(f'{name}: unexpected release content for platform-customer-gateway')
            paths['platform-customer-gateway'] = str(helper)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        def add_pilot(shelf, tools):
            # The reader is called through platform-tofu's pinned shelf path.
            # It needs no fixed link and is not an operator command.
            pilot = role / 'releases' / 'docs-site-openbao-install'
            private_tool = 'platform-stack-keys'
            tool = dict(src='ansible/roles/gateway-runner/files/platform-stack-keys',
                        dir='libexec', dest=private_tool, mode='0700')
            tools = [*tools, tool]
            previous_checksums = {}
            pilot_place_key = output / 'place-key'
            shutil.copyfile(base / 'scripts/gateway/place-key', pilot_place_key)
            subprocess.run(['/usr/bin/patch', '--batch', '--forward', '--fuzz=0', '-p1',
                            '-i', pilot / 'place-key.patch'],
                           cwd=output, check=True, stdout=subprocess.PIPE)
            pilot_paths = {
                private_tool: (role / 'files/platform-stack-keys',
                               '9131e9eaf97aa980427b935268d3e8507e82f7d0eaf58dda3e0e5558885cd31e'),
                'place-key': (pilot_place_key,
                              'cfbbc288718c9704284ce7476ef775352359ab6c27dd2c233076bd69d7a95492'),
                # The release's own copy: main's mint-token moves on (#1676) and
                # this shelf keeps the bytes it was reviewed with.
                'mint-token': (pilot / 'mint-token',
                               '5a398091e085bbcfe50c3ecfe64ae0937417bc779aef3d614ce923959e4b846b'),
            }
            for key, (path, digest) in pilot_paths.items():
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                if key in paths:
                    previous_checksums[key] = sha256(Path(paths[key]).read_bytes()).hexdigest()
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
            return shelf, tools, private_tool, previous_checksums

        private_tool = None
        if name == 'docs-site-openbao-install':
            previous = shelf
            shelf, tools, private_tool, previous_checksums = add_pilot(shelf, tools)
        if name == 'boat-key-1645':
            previous = shelf
            place_key = role / 'releases' / name / 'place-key'
            if sha256(place_key.read_bytes()).hexdigest() != '5d5b5945132e91f706712d8c9e5c4e0ea44a08dfeb7db71478047b67696ebb75':
                raise AnsibleError(f'{name}: unexpected release content for place-key')
            previous_checksums = {'place-key': sha256(Path(paths['place-key']).read_bytes()).hexdigest()}
            paths['place-key'] = str(place_key)
        if name in ('roboforge-binding-repair-1585', 'c235hc-combined', 'docs-site-openbao-combined'):
            # Reconstruct the reviewed helper for the old shelves without selecting the diagnostic.
            helper = output / 'files/platform-reviewed-apply'
            shutil.copyfile(pinned / 'platform-reviewed-apply', helper)
            subprocess.run(['/usr/bin/patch', '--batch', '--reverse', '--fuzz=0', '-p1',
                            '-i', role / 'releases/roboforge-binding-repair-1585/output-diagnostics.patch'],
                           cwd=output, check=True, stdout=subprocess.PIPE)
            if sha256(helper.read_bytes()).hexdigest() != '38c14d8d6e5df1b7093561a352ebd13bb104d39e15157d264f8ffe09bf86df92':
                raise AnsibleError(f'{name}: unexpected repair helper content')
        if name in ('docs-site-pilot-diagnostics', 'c235hc-gateway-batch-2', 'c235hc-gateway-batch-3', 'c235hc-gateway-batch-4', 'c235hc-gateway-batch-5', 'c235hc-gateway-batch-6', 'c235hc-gateway-batch-7', 'c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # #1686: the repair helper names each failed plan guard. Every guard stays as strict.
            helper = output / 'files/platform-reviewed-apply'
            shutil.copyfile(pinned / 'platform-reviewed-apply', helper)
            if sha256(helper.read_bytes()).hexdigest() != '1cab7ae54b1c0631ad11266fe695fc2909c56100404f92caf90bab95991cff52':
                raise AnsibleError(f'{name}: unexpected repair helper content')
        if name == 'roboforge-binding-repair-1585':
            previous = shelf
            previous_checksums = {'platform-reviewed-apply': sha256(
                Path(paths['platform-reviewed-apply']).read_bytes()).hexdigest()}
            repair = role / 'releases' / name
            subprocess.run(['/usr/bin/patch', '--batch', '--forward', '--fuzz=0', '-p1',
                            '-i', repair / 'operator.patch'],
                           cwd=output, check=True, stdout=subprocess.PIPE)
            for line in (repair / 'SHA256SUMS').read_text().splitlines():
                digest, relative = line.split()
                path = output / relative
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected operator content for {path.name}')
            paths[helper.name] = str(helper)
        if name in ('boat-key-1645', 'roboforge-binding-repair-1585'):
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-combined', 'docs-site-openbao-combined', 'docs-site-pilot-diagnostics',
                    'c235hc-gateway-batch-2', 'c235hc-gateway-batch-3', 'c235hc-gateway-batch-4', 'c235hc-gateway-batch-5', 'c235hc-gateway-batch-6', 'c235hc-gateway-batch-7', 'c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            previous = shelf
            changed_tools = ('platform-customer-gateway', 'platform-reviewed-apply')
            previous_checksums = {
                key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed_tools}
            # The binding patch has the ClawHub helper as its input. Apply the audit last.
            for relative in ('roboforge-binding-repair-1585/operator.patch',
                             'binding-field-1666/release.patch', 'bubblewrap-audit-1628/release.patch'):
                subprocess.run(['/usr/bin/patch', '--batch', '--forward', '--fuzz=0', '-p1',
                                '-i', role / 'releases' / relative],
                               cwd=output, check=True, stdout=subprocess.PIPE)
            reviewed = {
                'files/platform-customer-gateway':
                    '8fd911fac41088c978a8f5195f427850826f7189f25fcaa717619fa00f797740',
                'files/platform-operator-command':
                    'b886a0d360bedb19040ccf3c37b8908c28f1d5cd3dbf2fefa79602b94e99210a',
                'templates/openclaw-operator-sudoers.j2':
                    '4d4d072d2948a5418106ab26dda83ea0d7a4170c1bfddcca2680840427260ebf',
            }
            paths[helper.name] = str(helper)
            for relative, digest in reviewed.items():
                path = output / relative
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected combined content for {path.name}')
                paths[path.name] = str(path)
            shelf = '4f3756885dd5bd32b006fc556fd146a20b93b61f'
        if name in ('docs-site-openbao-combined', 'docs-site-pilot-diagnostics', 'c235hc-gateway-batch-2', 'c235hc-gateway-batch-3', 'c235hc-gateway-batch-4', 'c235hc-gateway-batch-5', 'c235hc-gateway-batch-6', 'c235hc-gateway-batch-7', 'c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # The pilot tools on the installed c235hc shelf (#1674), feature off.
            # The combined release changes none of the pilot's three tools.
            previous = shelf
            shelf, tools, private_tool, previous_checksums = add_pilot(shelf, tools)
        if name in ('docs-site-pilot-diagnostics', 'c235hc-gateway-batch-2', 'c235hc-gateway-batch-3', 'c235hc-gateway-batch-4', 'c235hc-gateway-batch-5', 'c235hc-gateway-batch-6', 'c235hc-gateway-batch-7', 'c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # One install from 4f375688: the pilot's tools and the #1686 repair helper.
            previous_checksums['platform-reviewed-apply'] = (
                '38c14d8d6e5df1b7093561a352ebd13bb104d39e15157d264f8ffe09bf86df92')
        if name in ('c235hc-gateway-batch-2', 'c235hc-gateway-batch-3', 'c235hc-gateway-batch-4', 'c235hc-gateway-batch-5', 'c235hc-gateway-batch-6', 'c235hc-gateway-batch-7', 'c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # Also from 4f375688: the #1628 ordinary-user probe in the Bubblewrap audit, and
            # #1681's key-window-status and key-window-close routes with the mint-token they call.
            subprocess.run(['/usr/bin/patch', '--batch', '--forward', '--fuzz=0', '-p1',
                            '-i', role / 'releases/bubblewrap-probe-1628/release.patch'],
                           cwd=output, check=True, stdout=subprocess.PIPE)
            subprocess.run(['/usr/bin/patch', '--batch', '--forward', '--fuzz=0', '-p1',
                            '-i', role / 'releases/key-window-1681/operator.patch'],
                           cwd=output, check=True, stdout=subprocess.PIPE)
            batch = {
                output / 'files/platform-customer-gateway':
                    'b49504fd24b318acabca14e78e62b59fed3473846cc6fb8aecaa489e0ec7b720',
                output / 'files/platform-operator-command': '2176217c87d6a5bd2149ff9935a2dea8c24923050bfb31e5ca591f708de0912b',
                output / 'templates/openclaw-operator-sudoers.j2': '5dc874ae29f16f283f972db9b182f68f1dc7381ccfc6de4bdf6449ea70f6b5d5',
                pinned / 'platform-key-window':
                    'dc6281988084f66a4a778a1b9200736e6d8701ef84cdde2a7d3a66cb87255c31',
                pinned / 'mint-token':
                    '5245c917c891bc093ca388d641ccf2d6798a3a716b853822ad36e2e636abe14c',
            }
            for path, digest in batch.items():
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected batch content for {path.name}')
                paths[path.name] = str(path)
            previous_checksums.update({
                'platform-customer-gateway': '8fd911fac41088c978a8f5195f427850826f7189f25fcaa717619fa00f797740',
                'platform-key-window': 'c35e5c949e19b2d578463db41ecfe8fc0deef8bb8e5bbee5f634e5e56a6a81c3',
            })
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name == 'c235hc-gateway-batch-3':
            # From the installed batch-2 shelf 050ab72f: only the repair helper, which now
            # lets the #1676 repair catch up state for the c235hc support policy when the
            # plan changes nothing (#1676 job 20261123T132003Z-29517b0d).
            helper = role / 'releases' / name / 'platform-reviewed-apply'
            if sha256(helper.read_bytes()).hexdigest() != '7c86b40da4f975372dde3575e64d7dc08f85e6304b7bada5d7c88fd368163583':
                raise AnsibleError(f'{name}: unexpected repair helper content')
            paths['platform-reviewed-apply'] = str(helper)
            previous = shelf
            previous_checksums = {
                'platform-reviewed-apply': '1cab7ae54b1c0631ad11266fe695fc2909c56100404f92caf90bab95991cff52'}
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-4', 'c235hc-gateway-batch-5', 'c235hc-gateway-batch-6', 'c235hc-gateway-batch-7', 'c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the installed batch-2 shelf 050ab72f (batch-3 never ran, Deploy queue #1709):
            # batch-3's repair helper change (#1708), the Chatwoot support desk's admission
            # (tofu/chatwoot-host, #1705) and the console's support desk key (#1710). Each file is
            # main's copy at 7fe824f; against the installed bytes each adds only chatwoot-host
            # lines, platform-reviewed-apply also #1708's support policy catch-up, and place-key
            # also the reviewed boat-console/api-key slot (b2ee101).
            release = role / 'releases' / 'c235hc-gateway-batch-4'
            changed = {
                'platform-tofu': '0c69a9922214c68d11b07ec51287c2129c32138d45df030150b6c164fcdd955f',
                'platform-reviewed-plan': 'f61164ea9d775875fac8de0bef2229a70d78f17f146785d921e3c50d80df3585',
                'platform-reviewed-apply': '374df14e4bacce74c20bdfb291d4756592c1126a1b0c2ba6ff6f0f2ffb9d4a27',
                'platform-key-window': '68d82c0a222e36cf656f2beab3be970b08c7ce07053c5b93bab740c9cd727056',
                'platform-stack-setup': '3d767e143ea3082dc946e37b4a87946a1b735299b637b1b9bf697cfc62836ab4',
                'mint-token': '031bd15c04d7f2cbe5b52066ff8e87c258d91c2414a2ce4358cb2db78a0f8092',
                'place-key': 'ae1bff34a0dde786094ced02de00acd3e16ec088298b30b6dbd97f9fe5db1f48',
                # state-buckets makes the chatwoot-host state bucket (README Apply step 2).
                'platform-order-setup': '1a56188b065b19deedb136cb6256ed4119de2640a353f657bd6d610b62fe7e03',
            }
            # The operator route and its sudo rules are role files, not shelf tools.
            operator = {
                'platform-operator-command': '983bded153f00220def5e008ba6e3066a1fb9edb7163b126daa5f5cb0713ae12',
                'openclaw-operator-sudoers.j2': '6587ee60bb57796db789212f387a29a56cae4b0824d952cca48d53b485f209a4',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in {**changed, **operator}.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-5', 'c235hc-gateway-batch-6', 'c235hc-gateway-batch-7', 'c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the batch-4 shelf 9331f25b (Deploy #1714 step 1 installs it first).
            # - platform-reviewed-apply: the Vultr users apply checks its exact reviewed
            #   addresses and an ACL-only change before the write (EXACT, Deploy #1701);
            # - platform-order-setup: the owner key leaves the host only once Vultr refuses it;
            # - platform-customer-gateway: the batch-4 bytes plus only the staff adoption
            #   change (keycloak_named_owner, a box with no buyer yet), not main's copy, which
            #   also has the c235hc support host staging that batch-4 leaves out;
            # - platform-order-runner: main's copy at cd5330c. The batch-4 runner predates
            #   #1694, so it has no team-cloud build and stopped Eli's Team order aebe579b
            #   ("the product's build type is not one the runner builds"). Main's copy adds
            #   team-cloud, the staff adoption change (Samuel's card, 24 Nov 2026) and the
            #   fixed grant source (#1621), which runs only for platform_fixed_grant_slots
            #   (empty) and needs no other new tool.
            # platform-reviewed-apply and platform-order-setup are main's copies too.
            # The operator route does not change.
            release = role / 'releases' / 'c235hc-gateway-batch-5'
            changed = {
                'platform-reviewed-apply': '8639121d9ee38f2e1861414143736c72e65f24228c7bbfed3f4f37edbb5e7e67',
                'platform-order-setup': '1aaa08834a7abdde0bdab533a436c5a4848ad9704d756bd0d28b4bb063bdc485',
                'platform-order-runner': '77a52f5c44be7e11a06eb9cbb7855cb0cd2247bbddb3e7e5819557ae78917ef0',
                'platform-customer-gateway': '810ba8eb5a9d10ae9966ddf27564b59ad747c1ed4ec010a3ee8a003c54b4fc3f',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in changed.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-6', 'c235hc-gateway-batch-7', 'c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the batch-5 shelf 62b35999 (Deploy #1701 installs it first), for Connect
            # a computer (#1729, Deploy #1736):
            # - platform-backup-runner: main's copy at 460a033 (the installed copy plus only
            #   the five device kinds; it leaves the refused device ids for the job);
            # - platform-customer-gateway: the batch-5 bytes plus only the four device modes
            #   (tag device-jobs, stock pairing calls on the box; no sudo rule names them).
            # The operator route does not change.
            release = role / 'releases' / 'c235hc-gateway-batch-6'
            changed = {
                'platform-backup-runner': '141d189705dec7e850e409120c61553df43b34d669c2c895f26c954ba9ff34b9',
                'platform-customer-gateway': '8cdc6a47ae77826a821164f4b1dde9127bdefefc422018f3eb6a8f24ea7207c2',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in changed.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-7', 'c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the batch-6 shelf e67cf4a2 (Deploy #1736 installs it first), for the
            # HubSpot hooks host of one built box (#1722). Each file is main's copy with
            # only the #1722 lines (the batch-4 bytes are main's copies before it):
            # - platform-reviewed-apply: the hooks mode (hooks_counts), the own-state
            #   lock and floor for any box in that mode;
            # - platform-tofu: the reviewed apply may run in one box's own state;
            # - platform-operator-command and its sudo rules: the 1722 hooks-apply route.
            release = role / 'releases' / 'c235hc-gateway-batch-7'
            changed = {
                'platform-reviewed-apply': '14e39e927df72436ab9f99912e6135abbe76f1ffe7c2346610392819a1d277d9',
                'platform-tofu': '87fb809cd8e45e3e71f6d4b5b06215aa31a44d6907e2373d8dcf8253c379cc29',
            }
            # The operator route and its sudo rules are role files, not shelf tools.
            operator = {
                'platform-operator-command': '97da5794f60ce6b7f78eddf730a57f416dd2f37aec1466027843345f463e0e08',
                'openclaw-operator-sudoers.j2': 'a4b1df9dad9c6fdb2d3e581482edee91d6f2ef5c3d97a0fba4773b9f77e3e9fd',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in {**changed, **operator}.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the batch-7 shelf 459d435b. platform-customer-gateway: the batch-6 bytes
            # plus only the device modes' id passing the request check (batch-6 refused
            # device-approve, device-reject and device-remove with "invalid Gateway
            # deployment request"; #1752). The operator route does not change.
            release = role / 'releases' / 'c235hc-gateway-batch-8'
            changed = {
                'platform-customer-gateway': '2bb5e63f01f9dcb0fcbce17734fe0677ef5426b78a865f09374934463b039469',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in changed.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # The batch-8 shelf 8cdcc7a7 plus platform-reviewed-apply: the batch-7 bytes plus
            # only the hooks DNS create allowing provider-computed unknowns (id, created_on);
            # its name, type, proxied and content must stay known (Deploy #1722 refused the
            # real cw42km plan with "unknown values"). The operator route does not change.
            # batch-8 was never installed, so this installs over the batch-7 shelf 459d435b
            # (`previous` from the batch-8 step) and checks both changed files against it.
            release = role / 'releases' / 'c235hc-gateway-batch-9'
            changed = {
                'platform-reviewed-apply': '6fe9f2884f75ecd3ec93da5de7f6689dd1286b3afd49b13eed9b14ae1823d787',
            }
            previous_checksums.update({key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed})
            for key, digest in changed.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the batch-9 shelf 92864767. platform-reviewed-apply: main's copy at #1780
            # plus only the hooks tunnel update allowing its provider-computed created_at,
            # source and version to be unknown (Deploy #1722 refused the real cw42km plan).
            # The ingress check stays exact. The operator route does not change.
            release = role / 'releases' / 'c235hc-gateway-batch-10'
            changed = {
                'platform-reviewed-apply': '331160f5e34a2e2d0c5bdfd2ba26f687c3f3da2f08bd1a72382230756226bb65',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in changed.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the batch-10 shelf f8934557 (Deploy #1722 installs it first), for orders that
            # take the promoted cut (#1758, Deploy #1779):
            # - platform-order-runner: main's copy (pin the cut; stage 5 at the live
            #   tofu/console code; code from the cut, customers/ from the order's commit;
            #   with #1772: stage 3 waits for CI in the same tick, stage 8 one restore-test);
            # - platform-customer-gateway: the batch-8 bytes plus only the `--data <commit>`
            #   form of apply and restore-test. The operator route does not change.
            release = role / 'releases' / 'c235hc-gateway-batch-11'
            changed = {
                'platform-order-runner': '95f578bf8b391d14561a9514bedffeb39f482ffba532f85f0e26f3d924ef7e3c',
                'platform-customer-gateway': '3dedf144318d133237c9b11373f67ea65f6987d605f245aa69caf8313fc89991',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in changed.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the batch-11 shelf f9979d93 (shelf f50c8f29). platform-reviewed-apply: main's copy, the batch-10
            # bytes plus only:
            # - #1676 (from #1787): the c235hc server ID repair accepts new output fields that
            #   are empty, and names removed, new non-empty or changed fields, never values;
            # - #1783/#1789: the hooks apply also takes 1 add and 0 change (the DNS record
            #   only, no tunnel change), and the shared tofu/customers apply may create the
            #   one hooks DNS record of c0test. The operator route does not change.
            release = role / 'releases' / 'c235hc-gateway-batch-12'
            changed = {
                'platform-reviewed-apply': '08b182900f5cef942aaffd3ed92c61db6a6f754f2ff493434edc8240620b43e8',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in changed.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the batch-12 shelf f50c8f29, for the #1676 repair (job 20261124T211810Z-ce6177e8):
            # platform-reviewed-apply is the batch-12 bytes plus only server_id never counting as a
            # new output field, because the saved c235hc output has no server_id key at all.
            release = role / 'releases' / 'c235hc-gateway-batch-13'
            changed = {
                'platform-reviewed-apply': '8ccb010e701463697010f9aa2ce54cd75b39814f9ede9f60a4d2b7d07cac50b5',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in changed.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the batch-13 shelf 04999b3c, for the rebuildable gateway (#1785): each file is
            # main's copy, the batch-13 bytes plus only #1785:
            # - platform-order-runner: the progress of each order, its stop and the halt latch
            #   live in the console order record (signed), not on this host; `resume`;
            # - platform-box-users-sync: also reads the runner's built/<box>.json notes.
            # The operator route does not change.
            release = role / 'releases' / 'c235hc-gateway-batch-14'
            changed = {
                'platform-order-runner': '9b27e4eb286b833e2a3568f98ad05fa9dc116bc5b673160e415cf4ccfa657296',
                'platform-box-users-sync': 'f1642e6bb5735c4755e0ed2a0faf19ec7923627181ca016a3f031d75f1c1e554',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in changed.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the batch-14 shelf 0ac2e3f3 (role run at f679f4c4, Deploy #1817), for the
            # router models of the boxes (#1791, #1792, #1815). Each file is main's copy at
            # f058b4a3, and against the installed bytes each adds only those lines:
            # - platform-clawrouter: a grant per provider (openai, baseten, meta), refresh-boxes,
            #   reset-grants <provider>, and box policies on budgetMode soft;
            # - platform-order-setup and place-key: the key slots baseten-boxes and meta-boxes;
            # - platform-operator-command and its sudo rules: `1287 clawrouter-refresh-boxes`
            #   and `1166 order-(place|replace)-key-(baseten|meta)-boxes`.
            # platform-reviewed-apply does not change (Deploy #1790 runs on it).
            release = role / 'releases' / 'c235hc-gateway-batch-15'
            changed = {
                'platform-clawrouter': 'e0fee78bdf044b98c22893c1e008f4fc630780950818ac2c07c65ed0a1b230a4',
                'platform-order-setup': '6bbc58074d404d3f952930ebf27091367390d25bbe218aeee86c0491a0a83831',
                'place-key': '85667878688e1af22e5c57f689b0b52a340551dc17f5ed7794854344fa983879',
            }
            # The operator route and its sudo rules are role files, not shelf tools.
            operator = {
                'platform-operator-command': '4d99c77dea7e0fd214dc983657ab7a72021cb5fb70dc50a04eae0d670c2c3c08',
                'openclaw-operator-sudoers.j2': '361101074f3d1fb71d623319332e778575bd7280fa4cf2b6aec196327d412a16',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in {**changed, **operator}.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name in ('c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'):
            # From the batch-15 shelf 0fc0b84d (Deploy #1817), for the c235hc hooks name
            # (#1823, Deploy #1790). platform-reviewed-apply is main's copy, the batch-13
            # bytes plus only: the hooks job skips the c235hc support count rule (0 add,
            # 1 change), and names no counts (hooks_counts allows 1/1 or 1/0; an empty
            # plan is refused). The operator route does not change.
            release = role / 'releases' / 'c235hc-gateway-batch-16'
            changed = {
                'platform-reviewed-apply': '42786aa55c50c056020991c12ee16c91f036ce79681d6f05b03c0bd2e051bfc4',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in changed.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        if name == 'c235hc-gateway-batch-17':
            # From the batch-16 shelf 71606ab1, for the console's box online light (#1720,
            # Deploy #1833). Against the installed bytes each file adds only the #1720 lines:
            # - platform-console: main's copy at e6a33c7 (the #1607 base aba85749 plus only
            #   #1720): `box-status-values <main SHA>` places the Grafana read token in
            #   apply/console.env;
            # - place-key: the batch-15 bytes plus only the TF_VAR_box_status_read slot;
            # - platform-operator-command and its sudo rules: the batch-15 bytes plus only
            #   `1166 console-box-status-values`.
            release = role / 'releases' / name
            changed = {
                'platform-console': '21e58df165e136ea05e54ed52dbb43e665d7aaf39eee924a44ec74d08b8841c4',
                'place-key': 'e21b3a12c2faf83e4f55ab057a167a59a95bee17d217baa5202829b72697bb8b',
            }
            # The operator route and its sudo rules are role files, not shelf tools.
            operator = {
                'platform-operator-command': '54ab5a1839167e1aee4ab65f026da7c176cd4638df9f95106c52d49fd76c87ed',
                'openclaw-operator-sudoers.j2': 'd905afe51730f7dcb1fa3659f7b27933f17c8b1a33fc0c675809192a435e7e2b',
            }
            previous = shelf
            previous_checksums = {key: sha256(Path(paths[key]).read_bytes()).hexdigest() for key in changed}
            for key, digest in {**changed, **operator}.items():
                path = release / key
                if sha256(path.read_bytes()).hexdigest() != digest:
                    raise AnsibleError(f'{name}: unexpected release content for {key}')
                paths[key] = str(path)
            manifest = ''.join(
                f"{item['dir']}/{item['dest']} {item['mode']} "
                f"{sha256(Path(paths[item['dest']]).read_bytes()).hexdigest()};"
                for item in tools + [dict(t, dir='sbin', mode='0755') for t in scripts])
            shelf = sha256(manifest.encode()).hexdigest()[:40]
        return [dict(sources=paths, tools=tools, scripts=scripts, plain=defaults['platform_shelf_plain'],
                     shelf=shelf, previous=previous, previous_checksums=previous_checksums,
                     private_tool=private_tool,
                     # The previous shelf holds the pilot's private tool already (#1674).
                     previous_private=name in ('c235hc-gateway-batch-3', 'c235hc-gateway-batch-4', 'c235hc-gateway-batch-5', 'c235hc-gateway-batch-6', 'c235hc-gateway-batch-7', 'c235hc-gateway-batch-8', 'c235hc-gateway-batch-9', 'c235hc-gateway-batch-10', 'c235hc-gateway-batch-11', 'c235hc-gateway-batch-12', 'c235hc-gateway-batch-13', 'c235hc-gateway-batch-14', 'c235hc-gateway-batch-15', 'c235hc-gateway-batch-16', 'c235hc-gateway-batch-17'))]
