import { useMutation, useQueryClient } from '@tanstack/react-query'
import { demo, sendJson } from './api'
import {
  pickedAccount,
  type SigninRule,
  type Team,
  teamKey,
} from './console-api'

export type { Team } from './console-api'

export type InviteInput = {
  email: string
  role: 'member' | 'admin'
  claws: string[]
}

// Live: the Worker checks the caller's role and sends the Keycloak invite
// (email only; the person joins as a User, and box access is set after they
// join). Demo: the cache holds a preview and nothing is sent.
export function useInvite() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (input: InviteInput) => {
      if (!demo) {
        const team = client.getQueryData<Team>(teamKey(pickedAccount()))
        if (!team?.account)
          throw new Error('The team list is unavailable. Reload and try again.')
        await sendJson('POST', `/api/accounts/${team.account.id}/invites`, {
          email: input.email,
        })
        await client.invalidateQueries({ queryKey: ['team'] })
        return team
      }
      const team = client.getQueryData<Team>(teamKey(pickedAccount()))
      if (!team)
        throw new Error('The team list is unavailable. Reload and try again.')
      const email = input.email.trim().toLowerCase()
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email))
        throw new Error('Enter a valid email address.')
      if (team.members.some((m) => m.email.toLowerCase() === email))
        throw new Error(
          'This person is already on the team. Use another email.'
        )
      if (
        team.seatsIncluded !== null &&
        team.members.length >= team.seatsIncluded
      )
        throw new Error('No seats are free. View billing before you try again.')
      if (
        !input.claws.length ||
        input.claws.some((name) => !team.claws.some((c) => c.name === name))
      )
        throw new Error('Choose at least one available agent.')
      const next: Team = {
        ...team,
        members: [
          ...team.members,
          {
            email,
            name: email,
            role: input.role,
            claws: [...new Set(input.claws)],
            invited: true,
          },
        ],
      }
      client.setQueryData(teamKey(pickedAccount()), next)
      return next
    },
  })
}

// Send an open invite again (a new link; the old one stops), or take it
// back. Owner and Admin only; the Worker checks.
export function useInviteAction() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (input: {
      accountId: string
      inviteId: string
      action: 'resend' | 'cancel'
    }) => {
      const base = `/api/accounts/${input.accountId}/invites/${input.inviteId}`
      if (input.action === 'resend') await sendJson('POST', `${base}/resend`)
      else await sendJson('DELETE', base)
      await client.invalidateQueries({ queryKey: ['team'] })
      return input.action
    },
  })
}

// Change a person's role. Owner only, and the last Owner stays; the Worker
// checks both and its refusal is shown as it is.
export function useSetRole() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (input: {
      accountId: string
      uid: string
      role: 'owner' | 'admin' | 'member'
    }) => {
      await sendJson(
        'PUT',
        `/api/accounts/${input.accountId}/members/${input.uid}/role`,
        { role: input.role }
      )
      await client.invalidateQueries({ queryKey: ['team'] })
      return input.role
    },
  })
}

// The account's sign-in rule. Owner only; the Worker checks, then gives
// every member the rule in Keycloak. Demo: the cache holds the choice.
export function useSetSigninRule() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (rule: SigninRule) => {
      const team = client.getQueryData<Team>(teamKey(pickedAccount()))
      if (!team)
        throw new Error('The team list is unavailable. Reload and try again.')
      if (!demo) {
        if (!team.account)
          throw new Error('The team list is unavailable. Reload and try again.')
        await sendJson('PUT', `/api/accounts/${team.account.id}/signin-rule`, {
          rule,
        })
        await client.invalidateQueries({ queryKey: ['team'] })
        return rule
      }
      client.setQueryData(teamKey(pickedAccount()), {
        ...team,
        signinRule: rule,
      })
      return rule
    },
  })
}

// Put a person on one box's user list, or take them off (level null). Owner
// and Admin only; the Worker checks, and refuses a box of another account.
// The box gets the list at its next gateway users run (applied: false).
export function useSetBoxAccess() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (input: {
      accountId: string
      boxId: string
      uid: string
      level: 'operate' | 'administer' | null
    }) => {
      const path = `/api/accounts/${input.accountId}/boxes/${input.boxId}/users/${input.uid}`
      if (input.level) await sendJson('PUT', path, { level: input.level })
      else await sendJson('DELETE', path)
      await client.invalidateQueries({ queryKey: ['team'] })
      return input.level
    },
  })
}

// Hide one box from a person and block them from it, or undo that. The Worker
// takes them off the box's user list, refuses an Owner, and lets an Admin
// block Users only. The box gets the change at its next gateway users run.
export function useSetBoxBlocked() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (input: {
      accountId: string
      boxId: string
      uid: string
      blocked: boolean
    }) => {
      const path = `/api/accounts/${input.accountId}/boxes/${input.boxId}/blocked/${input.uid}`
      if (input.blocked) await sendJson('PUT', path, {})
      else await sendJson('DELETE', path)
      await client.invalidateQueries({ queryKey: ['team'] })
      return input.blocked
    },
  })
}
