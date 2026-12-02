"""A users run changes only admission lists, identity scopes and the default role.

No recommended-settings seed, plugin repair, role definitions, secret or runtime
installation. An incomplete/unprovisioned host must use its normal owner apply.
"""
import copy
import re

EMAIL = re.compile(r'[a-z0-9][a-z0-9._+-]*@[a-z0-9.-]+[.][a-z]{2,}')


def emails(value):
    if not isinstance(value, list) or any(not isinstance(e, str) or not EMAIL.fullmatch(e) for e in value):
        raise ValueError('users sync needs explicit lowercase email lists')
    if len(set(value)) != len(value):
        raise ValueError('users sync refuses duplicate addresses')
    return sorted(value)


def user_access_merge(now, profile, identity, lists):
    if profile not in ('customer', 'team'):
        raise ValueError('users sync is not admitted for maintenance/Arc')
    want = copy.deepcopy(now)
    gateway = want['gateway']
    auth = gateway['auth']
    roles = gateway['roles']
    if gateway['mode'] != 'local' or gateway['bind'] != 'loopback' or auth['mode'] != 'trusted-proxy':
        raise ValueError('users sync requires an already provisioned local trusted-proxy Gateway')
    if not isinstance(auth['trustedProxy']['allowUsers'], list) or not isinstance(auth['identityScopes'], dict):
        raise ValueError('users sync requires existing admission and scope maps')
    support = emails([identity['support_email']])[0]
    if profile == 'customer':
        if identity['login'] != 'arcforge' or set(lists) != {'users', 'administrators'}:
            raise ValueError('users sync requires exactly the console lists of an Arc Forge sign-in box')
        users, admins = emails(lists['users']), emails(lists['administrators'])
        allowed = sorted(set(users + admins))
        default = 'administrator' if admins and set(users) <= set(admins) else 'member'
    else:
        allowed = emails(identity['staff']['emails'])
        admins = emails(identity.get('administrators', []))
        if not allowed or support not in allowed or not set(admins) <= set(allowed):
            raise ValueError('team users sync requires its support and administrators on the staff list')
        if any(not e.endswith('@arcforge.au') or e == 'identity@arcforge.au' for e in allowed):
            raise ValueError('team users sync admits explicit Arc Forge humans only')
        default = 'unassigned'
    required = {'member', 'administrator', 'observer'} if profile == 'customer' else {'unassigned', 'member', 'administrator'}
    if not required <= set(roles['definitions']):
        raise ValueError('users sync cannot install missing role definitions')
    auth['trustedProxy']['allowUsers'] = allowed or ['no-box-user@closed.invalid']
    staff_scopes = ['operator.read', 'operator.write', 'operator.approvals', 'operator.questions']
    auth['identityScopes'] = ({e: ['operator.admin'] if e == support or e in admins else staff_scopes
                               for e in allowed} if profile == 'team' else
                              {e: ['operator.admin'] for e in sorted(set(admins + [support]))})
    roles['default'] = default
    return want


class FilterModule:
    def filters(self):
        return {'user_access_merge': user_access_merge}
