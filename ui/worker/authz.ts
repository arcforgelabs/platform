// The one place that decides who may do what in a customer account
// (platform#821). Roles are read live from Keycloak on every call; a role in
// a token is never trusted. The UI only hides buttons: this file enforces.
import type { Identity } from './access'
import type { AccountsDirectory, Role } from './keycloak'

export type { Role }

export type Permission =
  | 'account.read'
  | 'account.close'
  | 'members.read'
  | 'members.invite'
  | 'members.remove'
  | 'admins.manage'
  | 'owners.manage'
  | 'boxes.read'
  | 'boxes.users.manage'
  | 'boxes.support.manage'
  | 'boxes.buy'
  | 'local-gateways.manage'
  | 'boxes.backups.manage'
  | 'boxes.devices.manage'
  | 'signin.manage'
  | 'billing.manage'

// Owner: everything. Admin: people and box lists, but never Owners or
// Admins, never billing. User ('member' on the wire): their own view.
// "boxes.read" for a member means the boxes they are on; routes filter.
const MATRIX: Record<Permission, readonly Role[]> = {
  'account.read': ['owner', 'admin', 'member'],
  'account.close': ['owner'],
  'members.read': ['owner', 'admin', 'member'],
  'members.invite': ['owner', 'admin'],
  'members.remove': ['owner', 'admin'],
  'admins.manage': ['owner'],
  'owners.manage': ['owner'],
  'boxes.read': ['owner', 'admin', 'member'],
  'boxes.users.manage': ['owner', 'admin'],
  'boxes.support.manage': ['owner', 'admin'],
  'boxes.buy': ['owner'],
  'local-gateways.manage': ['owner'],
  // Back up, restore, delete and export a box (routes/backups.ts).
  'boxes.backups.manage': ['owner', 'admin'],
  // Approve, refuse or remove a computer on a box (routes/devices.ts).
  'boxes.devices.manage': ['owner', 'admin'],
  // The account's sign-in rule (keycloak.ts): the Owner's choice.
  'signin.manage': ['owner'],
  // The card, the invoices and a cancel (Stripe customer portal).
  'billing.manage': ['owner'],
}

export function allowed(role: Role, permission: Permission): boolean {
  return MATRIX[permission].includes(role)
}

export class HttpError extends Error {
  constructor(
    readonly status: 400 | 403 | 404,
    message: string
  ) {
    super(message)
  }
}

// 404 if the person is not a member (an outsider must not learn that the
// account exists), 403 if a member lacks the permission. Returns the
// caller's live role.
export async function authorize(
  dir: AccountsDirectory,
  identity: Identity,
  accountId: string,
  permission: Permission
): Promise<Role> {
  if (!identity.uid) throw new HttpError(404, 'not found')
  const role = await dir.roleOf(accountId, identity.uid)
  if (!role) throw new HttpError(404, 'not found')
  if (!allowed(role, permission)) throw new HttpError(403, 'forbidden')
  return role
}

// Removing a person: an Admin may remove a User only. Removing an Admin or
// an Owner needs a live Owner. Role changes are Owner only (the matrix).
export function mayRemove(caller: Role, target: Role): boolean {
  return caller === 'owner' || (caller === 'admin' && target === 'member')
}
