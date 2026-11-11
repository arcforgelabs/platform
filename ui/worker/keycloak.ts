// Customer accounts in Keycloak (platform#821). An account is an
// Organization: alias = account ID. Roles are the Organization's own groups
// /owners and /admins; a box's user list is /boxes/<box id>/operate and
// /boxes/<box id>/administer. The Worker reaches the admin API through the
// narrow route on KEYCLOAK_ADMIN_ORIGIN (tofu/keycloak-host admin-api.tf)
// with the console-accounts key (tofu/keycloak accounts.tf). That key can
// make accounts, groups and invites, read members and set their account
// groups. It cannot change a person's email, password or second step, and
// it cannot add or remove a member directly: Keycloak does that when an
// invite is accepted.

export type Role = 'owner' | 'admin' | 'member'
export type BoxLevel = 'operate' | 'administer'

export type Account = { id: string; name: string; role: Role }
export type Member = {
  uid: string
  email: string
  name: string
  role: Role
}
export type BoxUser = { uid: string; email: string; level: BoxLevel }
export type Invitation = { id: string; email: string; sentAt?: string }

export interface AccountsDirectory {
  // The caller's live role in one account, or null when not a member.
  roleOf(accountId: string, uid: string): Promise<Role | null>
  accountsOf(uid: string): Promise<Account[]>
  // Makes the account and invites its creator, who becomes its Owner after
  // the email link. A repeat returns the same pending account.
  createAccount(
    uid: string,
    name: string
  ): Promise<{ id: string; name: string; pending: boolean }>
  members(accountId: string): Promise<Member[]>
  setRole(accountId: string, uid: string, role: Role): Promise<void>
  invite(accountId: string, email: string): Promise<void>
  // Open invites: the people who have not taken their link yet.
  invitations(accountId: string): Promise<Invitation[]>
  cancelInvite(accountId: string, inviteId: string): Promise<void>
  resendInvite(accountId: string, inviteId: string): Promise<void>
  removeMember(accountId: string, uid: string): Promise<void>
  boxUsers(accountId: string, boxId: string): Promise<BoxUser[]>
  setBoxUser(
    accountId: string,
    boxId: string,
    uid: string,
    level: BoxLevel | null
  ): Promise<void>
}

export interface KeycloakEnv {
  KEYCLOAK_ADMIN_ORIGIN?: string
  KEYCLOAK_ISSUER?: string
  KEYCLOAK_CLIENT_ID?: string
  KEYCLOAK_CLIENT_SECRET?: string
  KEYCLOAK_ACCESS_CLIENT_ID?: string
  KEYCLOAK_ACCESS_CLIENT_SECRET?: string
  CONSOLE_ORIGIN?: string
}

export class KeycloakError extends Error {
  constructor(
    readonly status: number,
    message: string
  ) {
    super(message)
  }
}

// Refused by our rules, not by Keycloak: the route answers 409.
export class ConflictError extends Error {}

const ACCOUNT_ID = /^c[0-9a-hjkmnp-tv-z]{5}$/
const BOX_ID = /^[bc][0-9a-hjkmnp-tv-z]{5}$/
const ID_LETTERS = '0123456789abcdefghjkmnpqrstvwxyz'

type Org = {
  id: string
  alias: string
  name: string
  attributes?: Record<string, string[]>
}
type Group = { id: string; name: string; path: string }
type KcUser = {
  id: string
  email?: string
  firstName?: string
  lastName?: string
  username?: string
}

// Null when a binding is missing: the account routes then answer 404, and
// the Team page stays on demo data.
export function directoryFrom(
  env: KeycloakEnv,
  fetcher: typeof fetch = fetch
): AccountsDirectory | null {
  const need = [
    env.KEYCLOAK_ADMIN_ORIGIN,
    env.KEYCLOAK_ISSUER,
    env.KEYCLOAK_CLIENT_ID,
    env.KEYCLOAK_CLIENT_SECRET,
    env.KEYCLOAK_ACCESS_CLIENT_ID,
    env.KEYCLOAK_ACCESS_CLIENT_SECRET,
  ]
  if (need.some((v) => !v)) return null
  return new KeycloakDirectory(env as Required<KeycloakEnv>, fetcher)
}

export class KeycloakDirectory implements AccountsDirectory {
  private token: { value: string; until: number } | null = null

  constructor(
    private readonly env: Required<KeycloakEnv>,
    private readonly fetcher: typeof fetch = fetch,
    private readonly now: () => number = Date.now
  ) {}

  private async accessToken(): Promise<string> {
    if (this.token && this.token.until > this.now()) return this.token.value
    const res = await this.fetcher(
      `${this.env.KEYCLOAK_ISSUER}/protocol/openid-connect/token`,
      {
        method: 'POST',
        body: new URLSearchParams({
          grant_type: 'client_credentials',
          client_id: this.env.KEYCLOAK_CLIENT_ID,
          client_secret: this.env.KEYCLOAK_CLIENT_SECRET,
        }),
      }
    )
    if (!res.ok) throw new KeycloakError(res.status, 'token')
    const body = (await res.json()) as {
      access_token: string
      expires_in: number
    }
    this.token = {
      value: body.access_token,
      until: this.now() + Math.max(0, body.expires_in - 10) * 1000,
    }
    return body.access_token
  }

  // One admin call on the Organizations API. Only this path family is
  // routed at the edge, so the Worker never builds any other path.
  private async call(
    method: string,
    path: string,
    body?: unknown,
    form?: Record<string, string>
  ): Promise<Response> {
    const headers: Record<string, string> = {
      authorization: `Bearer ${await this.accessToken()}`,
      'cf-access-client-id': this.env.KEYCLOAK_ACCESS_CLIENT_ID,
      'cf-access-client-secret': this.env.KEYCLOAK_ACCESS_CLIENT_SECRET,
    }
    let payload: BodyInit | undefined
    if (form) payload = new URLSearchParams(form)
    else if (body !== undefined) {
      headers['content-type'] = 'application/json'
      payload = JSON.stringify(body)
    }
    return this.fetcher(
      `${this.env.KEYCLOAK_ADMIN_ORIGIN}/admin/realms/arcforge/organizations${path}`,
      { method, headers, body: payload }
    )
  }

  private async ok(res: Response, what: string): Promise<Response> {
    if (!res.ok) throw new KeycloakError(res.status, what)
    return res
  }

  private async json<T>(res: Response, what: string): Promise<T> {
    return (await (await this.ok(res, what)).json()) as T
  }

  // Keycloak 26.8.1 has no lookup by alias, but its attribute search
  // matches the alias. Check the alias anyway.
  private async org(accountId: string): Promise<Org | null> {
    if (!ACCOUNT_ID.test(accountId)) return null
    const all = await this.json<Org[]>(
      await this.call(
        'GET',
        `?q=${encodeURIComponent(`alias:${accountId}`)}&briefRepresentation=false`
      ),
      'find account'
    )
    return all.find((o) => o.alias === accountId) ?? null
  }

  private async mustOrg(accountId: string): Promise<Org> {
    const org = await this.org(accountId)
    if (!org) throw new KeycloakError(404, 'no such account')
    return org
  }

  private async group(org: Org, path: string): Promise<Group | null> {
    const res = await this.call(
      'GET',
      `/${org.id}/groups/group-by-path/${path.split('/').map(encodeURIComponent).join('/')}`
    )
    if (res.status === 404) return null
    return this.json<Group>(res, 'group')
  }

  // Makes /a, then /a/b, and so on. Organization groups only.
  private async ensureGroup(org: Org, path: string): Promise<Group> {
    const parts = path.split('/')
    let parent: Group | null = null
    for (let i = 0; i < parts.length; i++) {
      const at = parts.slice(0, i + 1).join('/')
      let g = await this.group(org, at)
      if (!g) {
        const res: Response = parent
          ? await this.call('POST', `/${org.id}/groups/${parent.id}/children`, {
              name: parts[i],
            })
          : await this.call('POST', `/${org.id}/groups`, { name: parts[i] })
        // 409: made by a request running at the same time.
        if (!res.ok && res.status !== 409)
          throw new KeycloakError(res.status, 'make group')
        g = await this.group(org, at)
        if (!g) throw new KeycloakError(500, 'group missing after create')
      }
      parent = g
    }
    return parent!
  }

  private async groupMembers(org: Org, group: Group): Promise<KcUser[]> {
    return this.json<KcUser[]>(
      await this.call(
        'GET',
        `/${org.id}/groups/${group.id}/members?first=0&max=1000&briefRepresentation=true`
      ),
      'group members'
    )
  }

  private async memberGroups(org: Org, uid: string): Promise<Group[] | null> {
    const res = await this.call(
      'GET',
      `/${org.id}/members/${encodeURIComponent(uid)}/groups?briefRepresentation=true`
    )
    if (res.status === 404) return null
    return this.json<Group[]>(res, 'member groups')
  }

  private static roleFrom(groups: Group[]): Role {
    const paths = new Set(groups.map((g) => g.path))
    if (paths.has('/owners')) return 'owner'
    if (paths.has('/admins')) return 'admin'
    return 'member'
  }

  // A pending creator joins by the self-invite; at their first call after
  // that, an account with no Owner gets its creator as Owner.
  private async heal(org: Org, uid: string): Promise<boolean> {
    if (org.attributes?.created_by?.[0] !== uid) return false
    const owners = await this.ensureGroup(org, 'owners')
    if ((await this.groupMembers(org, owners)).length > 0) return false
    await this.ok(
      await this.call(
        'PUT',
        `/${org.id}/groups/${owners.id}/members/${encodeURIComponent(uid)}`
      ),
      'heal owner'
    )
    return true
  }

  async roleOf(accountId: string, uid: string): Promise<Role | null> {
    const org = await this.org(accountId)
    if (!org) return null
    return this.roleIn(org, uid)
  }

  private async roleIn(org: Org, uid: string): Promise<Role | null> {
    const groups = await this.memberGroups(org, uid)
    if (!groups) return null
    const role = KeycloakDirectory.roleFrom(groups)
    if (role === 'member' && (await this.heal(org, uid))) return 'owner'
    return role
  }

  async accountsOf(uid: string): Promise<Account[]> {
    const res = await this.call(
      'GET',
      `/members/${encodeURIComponent(uid)}/organizations?briefRepresentation=false`
    )
    if (res.status === 404) return []
    const orgs = await this.json<Org[]>(res, 'accounts of')
    const out: Account[] = []
    for (const org of orgs) {
      if (!ACCOUNT_ID.test(org.alias)) continue
      const role = await this.roleIn(org, uid)
      if (role) out.push({ id: org.alias, name: org.name, role })
    }
    return out.sort((a, b) => a.name.localeCompare(b.name))
  }

  async createAccount(uid: string, name: string) {
    const clean = name.trim().replace(/\s+/g, ' ').slice(0, 80)
    if (!clean) throw new ConflictError('name is empty')
    // A repeat while the first invite is open returns the same account.
    const mine = await this.json<Org[]>(
      await this.call(
        'GET',
        `?q=${encodeURIComponent(`created_by:${uid}`)}&briefRepresentation=false`
      ),
      'find pending'
    )
    for (const org of mine) {
      if (org.attributes?.created_by?.[0] !== uid) continue
      if ((await this.memberGroups(org, uid)) === null) {
        await this.inviteSelf(org, uid)
        return { id: org.alias, name: org.name, pending: true }
      }
    }
    for (let tries = 0; tries < 5; tries++) {
      const id = newAccountId()
      const res = await this.call('POST', '', {
        name: `${clean} (${id})`,
        alias: id,
        enabled: true,
        redirectUrl: this.env.CONSOLE_ORIGIN || undefined,
        attributes: {
          created_by: [uid],
          created_at: [new Date(this.now()).toISOString()],
        },
      })
      if (res.status === 409) continue
      await this.ok(res, 'make account')
      const org = await this.mustOrg(id)
      await this.ensureGroup(org, 'owners')
      await this.ensureGroup(org, 'admins')
      await this.inviteSelf(org, uid)
      return { id, name: org.name, pending: true }
    }
    throw new KeycloakError(500, 'no free account ID')
  }

  // An open invite: send it again. A second invite would get 409 from
  // Keycloak 26.8.1 AND end the first link, so never send one twice.
  private async resendOpen(org: Org, email?: string): Promise<boolean> {
    const q = email ? `?email=${encodeURIComponent(email)}&exact=true` : ''
    const open = await this.json<
      { id: string; email: string; status?: string }[]
    >(await this.call('GET', `/${org.id}/invitations${q}`), 'invitations')
    const mine = open.find(
      (i) =>
        (!email || i.email === email) && (i.status ?? 'PENDING') === 'PENDING'
    )
    if (!mine) return false
    await this.ok(
      await this.call('POST', `/${org.id}/invitations/${mine.id}/resend`),
      'resend invite'
    )
    return true
  }

  private async inviteSelf(org: Org, uid: string) {
    if (await this.resendOpen(org)) return
    await this.ok(
      await this.call(
        'POST',
        `/${org.id}/members/invite-existing-user`,
        undefined,
        { id: uid }
      ),
      'invite creator'
    )
  }

  async members(accountId: string): Promise<Member[]> {
    const org = await this.mustOrg(accountId)
    const all = await this.json<KcUser[]>(
      await this.call(
        'GET',
        `/${org.id}/members?first=0&max=1000&briefRepresentation=true`
      ),
      'members'
    )
    const ids = async (path: string) => {
      const g = await this.group(org, path)
      return new Set(
        g ? (await this.groupMembers(org, g)).map((u) => u.id) : []
      )
    }
    const owners = await ids('owners')
    const admins = await ids('admins')
    return all.map((u) => ({
      uid: u.id,
      email: u.email ?? '',
      name:
        [u.firstName, u.lastName].filter(Boolean).join(' ') || (u.email ?? ''),
      role: owners.has(u.id) ? 'owner' : admins.has(u.id) ? 'admin' : 'member',
    }))
  }

  async setRole(accountId: string, uid: string, role: Role): Promise<void> {
    const org = await this.mustOrg(accountId)
    const current = await this.roleIn(org, uid)
    if (!current) throw new KeycloakError(404, 'not a member')
    if (current === role) return
    const owners = await this.ensureGroup(org, 'owners')
    const admins = await this.ensureGroup(org, 'admins')
    if (
      current === 'owner' &&
      (await this.groupMembers(org, owners)).length < 2
    )
      throw new ConflictError('an account keeps one Owner')
    const member = (g: Group) =>
      `/${org.id}/groups/${g.id}/members/${encodeURIComponent(uid)}`
    // Add the new role first, so a failure never leaves fewer rights to a
    // person who was meant to keep them.
    if (role === 'owner')
      await this.ok(await this.call('PUT', member(owners)), 'set owner')
    if (role === 'admin')
      await this.ok(await this.call('PUT', member(admins)), 'set admin')
    if (role !== 'owner' && current === 'owner')
      await this.ok(await this.call('DELETE', member(owners)), 'unset owner')
    if (current === 'admin' && role !== 'admin')
      await this.ok(await this.call('DELETE', member(admins)), 'unset admin')
  }

  async invite(accountId: string, email: string): Promise<void> {
    const org = await this.mustOrg(accountId)
    const address = email.trim().toLowerCase()
    if (await this.resendOpen(org, address)) return
    const res = await this.call(
      'POST',
      `/${org.id}/members/invite-user`,
      undefined,
      {
        email: address,
      }
    )
    if (res.status === 409) throw new ConflictError('already a member')
    await this.ok(res, 'invite')
  }

  async invitations(accountId: string): Promise<Invitation[]> {
    const org = await this.mustOrg(accountId)
    const all = await this.json<
      { id: string; email: string; sentDate?: number; status?: string }[]
    >(await this.call('GET', `/${org.id}/invitations`), 'invitations')
    return all
      .filter((i) => (i.status ?? 'PENDING') === 'PENDING')
      .map((i) => ({
        id: i.id,
        email: i.email,
        sentAt: i.sentDate
          ? new Date(i.sentDate * 1000).toISOString()
          : undefined,
      }))
  }

  private async invitation(org: Org, inviteId: string): Promise<string> {
    if (!/^[0-9a-f-]{36}$/.test(inviteId))
      throw new KeycloakError(404, 'no such invite')
    return `/${org.id}/invitations/${inviteId}`
  }

  async cancelInvite(accountId: string, inviteId: string): Promise<void> {
    const org = await this.mustOrg(accountId)
    await this.ok(
      await this.call('DELETE', await this.invitation(org, inviteId)),
      'cancel invite'
    )
  }

  // Keycloak 26.8.1 gives the resent invite a new ID: list again after it.
  async resendInvite(accountId: string, inviteId: string): Promise<void> {
    const org = await this.mustOrg(accountId)
    await this.ok(
      await this.call('POST', `${await this.invitation(org, inviteId)}/resend`),
      'resend invite'
    )
  }

  // Waits on Samuel's choice of how a member leaves (platform#821): the
  // console-accounts key cannot remove a membership in Keycloak 26.8.1.
  async removeMember(): Promise<void> {
    throw new KeycloakError(501, 'remove member is not built yet')
  }

  async boxUsers(accountId: string, boxId: string): Promise<BoxUser[]> {
    if (!BOX_ID.test(boxId)) throw new KeycloakError(404, 'no such box')
    const org = await this.mustOrg(accountId)
    const out = new Map<string, BoxUser>()
    for (const level of ['operate', 'administer'] as const) {
      const g = await this.group(org, `boxes/${boxId}/${level}`)
      if (!g) continue
      for (const u of await this.groupMembers(org, g))
        out.set(u.id, { uid: u.id, email: u.email ?? '', level })
    }
    return [...out.values()]
  }

  async setBoxUser(
    accountId: string,
    boxId: string,
    uid: string,
    level: BoxLevel | null
  ): Promise<void> {
    if (!BOX_ID.test(boxId)) throw new KeycloakError(404, 'no such box')
    const org = await this.mustOrg(accountId)
    const groups = await this.memberGroups(org, uid)
    if (!groups) throw new KeycloakError(404, 'not a member')
    const inside = new Set(groups.map((g) => g.path))
    for (const l of ['operate', 'administer'] as const) {
      const path = `boxes/${boxId}/${l}`
      const g =
        l === level
          ? await this.ensureGroup(org, path)
          : await this.group(org, path)
      if (!g) continue
      const at = `/${org.id}/groups/${g.id}/members/${encodeURIComponent(uid)}`
      if (l === level) await this.ok(await this.call('PUT', at), 'set box user')
      // Keycloak answers 400 to leaving a group the person is not in.
      else if (inside.has(`/${path}`))
        await this.ok(await this.call('DELETE', at), 'unset box user')
    }
  }
}

export function newAccountId(random: (n: number) => Uint8Array = randomBytes) {
  return (
    'c' + [...random(5)].map((b) => ID_LETTERS[b % ID_LETTERS.length]).join('')
  )
}

function randomBytes(n: number) {
  return crypto.getRandomValues(new Uint8Array(n))
}
