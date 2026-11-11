import { admin } from './keycloak'

// tofu/keycloak accounts.tf, made by hand through the admin API for the
// account tests (accounts.spec.ts, accounts-directory.spec.ts).
export const SECRET = 'local-test-only-console-accounts'

export async function id(path: string, field: string, value: string) {
  const all = (await (await admin(path)).json()) as Record<string, string>[]
  return all.find((x) => x[field] === value)?.id
}

// accounts.tf, by hand: the client, its one realm role, and one fine-grained
// Users permission for it.
export async function useConsoleAccounts() {
  if (!(await id('/clients?clientId=console-accounts', 'clientId', 'console-accounts'))) {
    await admin('/clients', {
      method: 'POST',
      body: JSON.stringify({
        clientId: 'console-accounts',
        publicClient: false,
        secret: SECRET,
        serviceAccountsEnabled: true,
        standardFlowEnabled: false,
        implicitFlowEnabled: false,
        directAccessGrantsEnabled: false,
      }),
    })
  }
  const client = await id('/clients?clientId=console-accounts', 'clientId', 'console-accounts')
  const rm = await id('/clients?clientId=realm-management', 'clientId', 'realm-management')
  const sa = (await (await admin(`/clients/${client}/service-account-user`)).json()) as { id: string }
  const role = await (await admin(`/clients/${rm}/roles/manage-organizations`)).json()
  await admin(`/users/${sa.id}/role-mappings/clients/${rm}`, {
    method: 'POST',
    body: JSON.stringify([role]),
  })
  const ap = await id('/clients?clientId=admin-permissions', 'clientId', 'admin-permissions')
  const base = `/clients/${ap}/authz/resource-server`
  let policy = await id(`${base}/policy?name=console-accounts%20client`, 'name', 'console-accounts client')
  if (!policy) {
    policy = ((await (
      await admin(`${base}/policy/client`, {
        method: 'POST',
        body: JSON.stringify({ name: 'console-accounts client', clients: [client], logic: 'POSITIVE' }),
      })
    ).json()) as { id: string }).id
  }
  if (!(await id(`${base}/permission?name=console-accounts%20users`, 'name', 'console-accounts users'))) {
    await admin(`${base}/permission/scope`, {
      method: 'POST',
      body: JSON.stringify({
        name: 'console-accounts users',
        resourceType: 'Users',
        scopes: ['view', 'manage-group-membership'],
        policies: [policy],
        decisionStrategy: 'UNANIMOUS',
      }),
    })
  }
}

