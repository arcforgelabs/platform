"""Build fixed aggregate-only Grafana checks. Never output log rows or token labels."""
import datetime as dt
import json
import sys
import time

PATHS = ("sys/auth/oidc-workspace", "auth/oidc-workspace/config",
         "auth/oidc-workspace/role/workspace-check")
SELECT = '{source="openbao-audit",collector="alloy",host=~"prod-forge-openbao(-[2-5])?"}'

def checks(start, end, node, *, action="install"):
    if action not in ("install", "withdraw") or any(type(x) is not int for x in (start, end, node)):
        raise ValueError("invalid operation")
    changes = [(p, "create|update") for p in PATHS] if action == "install" else [(PATHS[0], "delete")]
    if not (1 <= node <= 5 and 0 < end-start <= 300 and end <= time.time()
            and time.time()-end < 86400):
        raise ValueError("invalid or stale closed window")
    host = "prod-forge-openbao" + (f"-{node}" if node != 1 else "")
    span = f"[{end-start}s]"
    def metric(filters, group="rt"):
        parse = (' | json ph="type", rid="request.id", rt="request.client_token", '
                 'p="request.path", op="request.operation", err="error", logical="response.data.error" | __error__="" ')
        return f'sum by ({group}) (count_over_time({SELECT}{parse}{filters} {span}))'
    def base_filter(path, op, leader):
        base = (f'| p="{path}" | op=~"{op}" | rid=~"[0-9a-f-]{{36}}" '
                '| rt=~"hmac-sha256:[0-9a-f]{64}" ')
        if leader:
            base += f'| host="{host}" '
        return base

    def pair(path, op, denied=False, leader=False):
        base = base_filter(path, op, leader)
        if denied:
            base += '| err=~".*permission denied.*" '
        req = metric(base+'| ph="request"', "rt,rid")
        resp = metric(base+'| ph="response" '+ ('| err=~".*permission denied.*"' if denied else '| err="" | logical=""'), "rt,rid")
        return (f'(count by (rt) (({req} == 1) and on(rt,rid) ({resp} == 1)) == 1 '
                f'and on(rt) ({metric(base)} == 2))')
    writes = [pair(p,op,leader=True) for p,op in changes]
    revoke = pair("auth/token/revoke-self","update")
    denied = pair("auth/token/lookup-self","read",True)
    total = metric('| p=~"(sys/auth|auth)/oidc-workspace(/.*)?" | op=~"create|update|delete|patch"', "ph")
    def stamp(path, op, phase, error, leader=False):
        base = base_filter(path, op, leader)
        if not error:
            base += '| logical="" '
        return (f'max_over_time({SELECT} | json stamp="time", ph="type", rt="request.client_token", '
                f'p="request.path", op="request.operation", rid="request.id", err="error", logical="response.data.error" '
                f'| __error__="" {base} | ph="{phase}" | err=~"{error}" '
                '| label_format ns=`{{ unixEpochNanos (toDate "2006-01-02T15:04:05Z07:00" .stamp) }}` '
                f'| unwrap ns | __error__="" {span}) by (rt)')
    times = [stamp(p,op,"response","",True) for p,op in changes]
    times += [stamp("auth/token/revoke-self","update","response",""),
              stamp("auth/token/lookup-self","read","request",".*permission denied.*")]
    sequence = [f'({a} < on(rt) {b})' for a,b in zip(times,times[1:])]
    sequence += [f'({times[0]} >= {start*10**9})',f'({times[-1]} < {end*10**9})']
    return dict(datasourceUid="grafanacloud-logs", queryType="instant",
                endRfc3339=dt.datetime.fromtimestamp(end,dt.timezone.utc).isoformat(),
                queries=dict(writes=total, closure='count('+' and on(rt) '.join(
                    [*writes, revoke, denied, *sequence])+')'))


def verified(data, *, action="install"):
    if action not in ("install", "withdraw"):
        return False
    expected = "1" if action == "withdraw" else "3"
    def rows(name):
        result = data[name]
        if result['metadata']['resultsTruncated'] is not False:
            raise ValueError("incomplete result")
        return sorted((tuple(sorted(x["labels"].items())),str(x["value"])) for x in result["data"])
    return (rows("writes")==[((("ph","request"),),expected),((("ph","response"),),expected)]
            and rows("closure")==[((),"1")])

if __name__ == "__main__":
    print(json.dumps(checks(*map(int,sys.argv[1:]))))
