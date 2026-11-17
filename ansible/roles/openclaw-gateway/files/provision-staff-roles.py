#!/usr/bin/env python3
"""Reconcile internal staff roles through stock Gateway RPC, as its OS user.

Private loopback owner password stays in memory/environment, never argv/output.
Input is the reviewed internal identity, NOT a public request. Authentication
must already have materialized each verified email's durable profile. Missing
or ambiguous profiles fail closed; no profile creation/linking/merging occurs.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def assignments(identity, profiles):
    emails = identity['staff']['emails']
    support = identity['support_email']
    if not emails or len(set(emails)) != len(emails) or support not in emails:
        raise ValueError('invalid reviewed staff list')
    selected = {}
    for email in emails:
        found = [p for p in profiles if email in p.get('emails', []) and not p.get('mergedInto')]
        if len(found) != 1 or found[0]['id'] == 'gateway-owner':
            raise ValueError('staff sign-in must first establish one non-owner verified profile')
        profile_id = found[0]['id']
        # administrators: the box's administer group, when the list is from the console.
        role = 'administrator' if email == support or email in identity.get('administrators', []) else 'member'
        if profile_id in selected:
            raise ValueError('distinct staff emails must resolve to distinct profiles')
        selected[profile_id] = role
    # This internal host's role roster has exactly one owner. Revoke stale
    # explicit roles as well as granting new ones; never touch the system owner.
    return {p['id']: selected.get(p['id'], 'unassigned') for p in profiles
            if p['id'] != 'gateway-owner' and not p.get('mergedInto')}


def box_assignments(roster, profiles):
    """An Arc Forge sign-in box: the roles of the people who have signed in.

    roster is the box's lists from the Platform console (Keycloak's
    /boxes/<box>/administer and /operate groups), written by the role. A
    person on the administer list (or the support address) gets
    administrator, on the operate list member, and a profile on neither list
    observer, the lowest role this box defines (its access is already refused
    by allowUsers). A listed person who has not signed in yet has no profile
    and is skipped: the timer gives the role after the first sign-in.
    """
    administrators = {e.lower() for e in roster['administrators']} | {roster['support_email'].lower()}
    users = {e.lower() for e in roster['users']}
    wanted = {}
    for profile in profiles:
        if profile['id'] == 'gateway-owner' or profile.get('mergedInto'):
            continue
        emails = {e.lower() for e in profile.get('emails', [])}
        wanted[profile['id']] = ('administrator' if emails & administrators
                                 else 'member' if emails & users else 'observer')
    return wanted


def main(argv=()):
    parser = argparse.ArgumentParser()
    parser.add_argument('--cli-json', type=json.loads,
                        default=['bash', '-lc', 'exec openclaw "$@"', 'openclaw'])
    # An Arc Forge sign-in box (customer profile, login arcforge): the
    # roster file the role writes from the console's lists; a box timer runs it.
    parser.add_argument('--box-roster', type=Path)
    args = parser.parse_args(argv)
    cli = args.cli_json
    home = Path.home()
    config = json.loads((home / '.openclaw/openclaw.json').read_text())
    if args.box_roster:
        identity = json.loads(args.box_roster.read_text())
        listed = sorted({e.lower() for e in identity['users'] + identity['administrators']})
        if (config['gateway']['mode'] != 'local' or config['gateway']['bind'] != 'loopback' or
                config['gateway']['roles']['default'] != 'member'):
            raise ValueError('the box role settings are not installed')
        if sorted(config['gateway']['auth']['trustedProxy']['allowUsers']) != (listed or ['no-box-user@closed.invalid']):
            raise ValueError('origin admission and the box roster disagree')
    else:
        identity = json.load(sys.stdin)
        if (config['gateway']['mode'] != 'local' or config['gateway']['bind'] != 'loopback' or
                config['gateway']['roles']['default'] != 'unassigned'):
            raise ValueError('internal zero-privilege default is not installed')
        if set(config['gateway']['auth']['trustedProxy']['allowUsers']) != set(identity['staff']['emails']):
            raise ValueError('origin admission and reviewed staff roster disagree')
    password = json.loads((home / '.arcforge/secrets.json').read_text())['gateway']['password']
    port = config['gateway'].get('port', 18789)
    if not isinstance(port, int) or not 1024 <= port <= 65535:
        raise ValueError('invalid local Gateway port')
    env = dict(os.environ, OPENCLAW_GATEWAY_PASSWORD=password, OPENCLAW_GATEWAY_PORT=str(port),
               OPENCLAW_STATE_DIR=str(home / '.openclaw'), OPENCLAW_CONFIG_PATH=str(home / '.openclaw/openclaw.json'))
    for key in ('OPENCLAW_GATEWAY_TOKEN', 'OPENCLAW_GATEWAY_URL', 'OPENCLAW_AGENT_DIR'):
        env.pop(key, None)

    def rpc(method, params=None):
        command = cli + ['gateway', 'call', method,
                   '--expect-url', f'ws://127.0.0.1:{port}', '--json']
        # No --url: stock explicit-URL calls require credentials in argv. The
        # checked local config/default port uses the private password env.
        if params is not None:
            command += ['--params', json.dumps(params)]
        result = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        if result.returncode != 0:
            raise ValueError('private Gateway RPC failed; no credential or response body logged')
        return json.loads(result.stdout)

    profiles = rpc('users.list')['profiles']
    # Validate the entire batch first.
    wanted = box_assignments(identity, profiles) if args.box_roster else assignments(identity, profiles)
    lowest = 'observer' if args.box_roster else 'unassigned'
    # Remove grants before adding them. users.setRole invalidates the policy
    # and disconnects that profile's active clients in the pinned stock beta,
    # so only a profile whose stored role differs is set (the box timer runs
    # every minute and changes nothing when nothing changed).
    changed = 0
    for profile in sorted(profiles, key=lambda p: wanted.get(p['id']) != lowest):
        profile_id = profile['id']
        if profile_id in wanted and profile.get('role') != wanted[profile_id]:
            result = rpc('users.setRole', {'profileId': profile_id, 'role': wanted[profile_id]})
            if result['profile']['id'] != profile_id or result['profile'].get('role') != wanted[profile_id]:
                raise ValueError('Gateway did not acknowledge the requested durable role')
            changed += 1
    if not changed and args.box_roster:
        return
    current = {p['id']: p for p in rpc('users.list')['profiles']}
    if any(current.get(profile_id, {}).get('role') != role for profile_id, role in wanted.items()):
        raise ValueError('durable staff role readback disagrees')
    print(f'PASS: {changed} box roles set from the console lists' if args.box_roster else
          'PASS: reviewed staff roles reconciled by private stock RPC; stale roles revoked')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (KeyError, ValueError, OSError, subprocess.TimeoutExpired) as error:
        print('Staff role provisioning refused: ' + str(error), file=sys.stderr)
        sys.exit(1)
