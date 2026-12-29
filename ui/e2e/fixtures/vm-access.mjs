// Local owner console only. Keep the same request and permission checks as
// managed boxes, without contacting a hosted directory or a gateway queue.
export function vmAccessWrite(method, path) {
  if (method === 'DELETE')
    return /^\/api\/accounts\/c[a-z0-9]{5}\/boxes\/[bc][a-z0-9]{5}\/blocked\/[a-f0-9-]{36}$/.test(
      path
    )
  if (method !== 'PUT') return false
  return /^\/api\/accounts\/c[a-z0-9]{5}\/(?:boxes\/[bc][a-z0-9]{5}\/(?:users|blocked)\/[a-f0-9-]{36}|members\/[a-f0-9-]{36}\/role)$/.test(
    path
  )
}

export async function prepareAccess(pg) {
  await pg.exec(`
    CREATE TABLE IF NOT EXISTS fixture.vm_grant(
      account text, host text references fixture.agent(id), uid text,
      level text check(level in ('operate','administer','blocked')),
      primary key(account,host,uid),
      foreign key(account,uid) references fixture.membership(account,uid)
    );
    INSERT INTO fixture.vm_grant(account,host,uid,level)
    SELECT m.account,a.id,m.uid,'blocked' FROM fixture.membership m
    JOIN fixture.agent a ON a.account=m.account AND a.host_id IS NULL
    WHERE m.role='member' ON CONFLICT DO NOTHING;
  `)
}

export function vmDirectory({ pg, rows, one }) {
  return {
    roleOf: async (account, user) =>
      (
        await one(
          'select role from fixture.membership where account=$1 and uid=$2',
          account,
          user
        )
      )?.role,
    async setRole(account, user, role) {
      if (!['member', 'admin'].includes(role))
        throw Error('Unsupported staging role')
      await pg.query(
        "update fixture.membership set role=$3 where account=$1 and uid=$2 and role!='owner'",
        [account, user, role]
      )
    },
    async boxUsers(account, host) {
      return rows(
        `select m.uid,p.email,concat_ws(' ',p.first,p.last) as name,m.role,
      case when m.role='member' then coalesce(g.level,'operate') else 'administer' end as level
      from fixture.membership m join fixture.person p using(uid)
      left join fixture.vm_grant g on g.account=m.account and g.uid=m.uid and g.host=$2
      where m.account=$1 and g.level is distinct from 'blocked'`,
        account,
        host
      )
    },
    async groupMemberIds(account, path) {
      const match = /^boxes\/([bc][a-z0-9]{5})\/blocked$/.exec(path)
      if (!match) return []
      return (
        await rows(
          "select uid from fixture.vm_grant where account=$1 and host=$2 and level='blocked'",
          account,
          match[1]
        )
      ).map((row) => row.uid)
    },
    async inGroup(account, user, path) {
      return (await this.groupMemberIds(account, path)).includes(user)
    },
    async setInGroup(account, user, path, on) {
      const match = /^boxes\/([bc][a-z0-9]{5})\/blocked$/.exec(path)
      if (!match) throw Error('Unsupported local group')
      if (!on && !(await this.inGroup(account, user, path))) return
      await this.setBoxUser(account, match[1], user, on ? 'blocked' : 'operate')
    },
    async setBoxUser(account, host, user, level) {
      if (level === null) {
        await pg.query(
          'delete from fixture.vm_grant where account=$1 and host=$2 and uid=$3',
          [account, host, user]
        )
        return
      }
      await pg.query(
        `insert into fixture.vm_grant(account,host,uid,level)
        select account,id,$3,$4 from fixture.agent where account=$1 and id=$2 and host_id is null
        on conflict(account,host,uid) do update set level=excluded.level`,
        [account, host, user, level]
      )
    },
  }
}
