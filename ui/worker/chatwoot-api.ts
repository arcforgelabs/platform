import type { ChatwootSyncHint } from './chatwoot-webhook'
import { deskOrigin } from './support-desk'
import type { TicketState } from './support-tickets'

export type ChatwootConversation = {
  state: TicketState
  updatedAt: number
  lastMessageAt: number | null
  contactId: number
  verifiedIdentifier: string | null
  channel: string | null
}

export type ChatwootPublicMessage = {
  id: number
  direction: 'incoming' | 'outgoing'
  text: string
  createdAt: number
  sourceId?: string
}

type ChatwootMessagePage = {
  messages: ChatwootPublicMessage[]
  before: number | null
}

type LinkedChatwootConversation = ChatwootSyncHint & { contactId: number }

export type ChatwootPlatformMessage = {
  sourceId: string
  text: string
  direction: 'incoming' | 'outgoing'
}

const PLATFORM_SOURCE =
  /^arcforge-message:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/

type Config = {
  origin: string
  token: string
  accountId: number
  inboxIds: ReadonlySet<number>
}

export class ChatwootApiError extends Error {
  constructor(
    readonly status: number,
    message: string
  ) {
    super(message)
  }
}

const STATES = new Map<string, TicketState>([
  ['open', 'open'],
  ['pending', 'waiting'],
  ['snoozed', 'waiting'],
  ['resolved', 'closed'],
])

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value))
    throw new ChatwootApiError(502, 'invalid Chatwoot response')
  return value as Record<string, unknown>
}

function positiveId(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0
}

function timestamp(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0
}

function publicMessage(
  row: Record<string, unknown>
): ChatwootPublicMessage | undefined {
  if (row.private !== false || row.status === 'failed') return undefined
  const { id, content, content_type, created_at, message_type } = row
  const direction =
    message_type === 0 ? 'incoming' : message_type === 1 ? 'outgoing' : null
  const deleted =
    row.content_attributes && object(row.content_attributes).deleted === true
  if (
    deleted ||
    !direction ||
    !positiveId(id) ||
    !timestamp(created_at) ||
    typeof content !== 'string' ||
    !content.trim() ||
    (content_type !== 'text' && content_type !== 'incoming_email')
  )
    return undefined
  const sourceId = row.source_id
  return {
    id,
    direction,
    text: content,
    createdAt: created_at,
    ...(typeof sourceId === 'string' && PLATFORM_SOURCE.test(sourceId)
      ? { sourceId }
      : {}),
  }
}

export function createChatwootReader(config: Config, fetchImpl = fetch) {
  const origin = deskOrigin({ CHATWOOT_URL: config.origin })
  if (!origin || !config.token || !positiveId(config.accountId))
    throw new ChatwootApiError(503, 'Chatwoot bridge is not configured')
  const base = new URL(origin)

  function conversationPath(ref: ChatwootSyncHint) {
    if (
      ref.accountId !== config.accountId ||
      !config.inboxIds.has(ref.inboxId) ||
      !positiveId(ref.conversationId)
    )
      throw new ChatwootApiError(400, 'invalid Chatwoot conversation reference')
    return `/api/v1/accounts/${config.accountId}/conversations/${ref.conversationId}`
  }

  async function request(path: string, body?: object) {
    const response = await fetchImpl(new URL(path, base), {
      method: body === undefined ? 'GET' : 'POST',
      headers: {
        Accept: 'application/json',
        Authorization: `Bearer ${config.token}`,
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      redirect: 'error',
      signal: AbortSignal.timeout(15_000),
    })
    if (!response.ok)
      throw new ChatwootApiError(response.status, 'Chatwoot request failed')
    return object(await response.json())
  }

  const reader = {
    async conversation(ref: ChatwootSyncHint): Promise<ChatwootConversation> {
      const payload = await request(conversationPath(ref))
      const state =
        typeof payload.status === 'string'
          ? STATES.get(payload.status)
          : undefined
      if (
        payload.id !== ref.conversationId ||
        payload.account_id !== ref.accountId ||
        payload.inbox_id !== ref.inboxId ||
        !state ||
        !timestamp(payload.updated_at)
      )
        throw new ChatwootApiError(502, 'unexpected Chatwoot conversation')
      const meta = object(payload.meta)
      const sender = object(meta.sender)
      if (!positiveId(sender.id))
        throw new ChatwootApiError(502, 'Chatwoot conversation has no contact')
      return {
        state,
        updatedAt: payload.updated_at,
        lastMessageAt: timestamp(payload.last_message_at)
          ? payload.last_message_at
          : null,
        contactId: sender.id,
        channel: typeof meta.channel === 'string' ? meta.channel : null,
        verifiedIdentifier:
          meta.hmac_verified === true &&
          typeof sender.identifier === 'string' &&
          sender.identifier.length > 0
            ? sender.identifier
            : null,
      }
    },

    async messages(
      ref: ChatwootSyncHint,
      before?: number
    ): Promise<ChatwootMessagePage> {
      if (before !== undefined && !positiveId(before))
        throw new ChatwootApiError(400, 'invalid Chatwoot message cursor')
      const query = before === undefined ? '' : `?before=${before}`
      const page = await request(`${conversationPath(ref)}/messages${query}`)
      if (!Array.isArray(page.payload))
        throw new ChatwootApiError(502, 'invalid Chatwoot message page')
      const messages: ChatwootPublicMessage[] = []
      let cursor: number | null = null
      for (const value of page.payload as unknown[]) {
        const row = object(value)
        if (
          !positiveId(row.id) ||
          (before !== undefined && row.id >= before) ||
          row.inbox_id !== ref.inboxId ||
          row.conversation_id !== ref.conversationId ||
          (row.account_id !== undefined && row.account_id !== ref.accountId)
        )
          throw new ChatwootApiError(502, 'unexpected Chatwoot message')
        cursor = cursor === null ? row.id : Math.min(cursor, row.id)
        const message = publicMessage(row)
        if (message) messages.push(message)
      }
      messages.sort((a, b) => a.id - b.id)
      return { messages, before: cursor }
    },
  }

  return {
    ...reader,
    async sendPlatformMessage(
      link: LinkedChatwootConversation,
      message: ChatwootPlatformMessage,
      beforeSend?: () => Promise<boolean>
    ): Promise<number> {
      if (!PLATFORM_SOURCE.test(message.sourceId) || !message.text.trim())
        throw new ChatwootApiError(400, 'invalid Platform support message')
      const conversation = await reader.conversation(link)
      if (conversation.contactId !== link.contactId)
        throw new ChatwootApiError(409, 'Chatwoot contact changed')
      if (conversation.channel !== 'Channel::Api')
        throw new ChatwootApiError(
          409,
          'Platform messages require the connected API inbox'
        )
      if (beforeSend && !(await beforeSend()))
        throw new ChatwootApiError(409, 'Platform message is already claimed')
      const result = await request(`${conversationPath(link)}/messages`, {
        content: message.text,
        content_type: 'text',
        message_type: message.direction,
        private: false,
        source_id: message.sourceId,
      })
      const posted = publicMessage(result)
      if (
        result.inbox_id !== link.inboxId ||
        result.conversation_id !== link.conversationId ||
        (result.account_id !== undefined &&
          result.account_id !== link.accountId) ||
        posted?.sourceId !== message.sourceId ||
        posted?.direction !== message.direction
      )
        throw new ChatwootApiError(502, 'unexpected Chatwoot message receipt')
      return posted.id
    },
  }
}

export function findPlatformMessage(
  snapshot: Pick<
    Awaited<ReturnType<typeof readLinkedChatwootConversation>>,
    'messages'
  >,
  message: ChatwootPlatformMessage
): number | undefined {
  const matchingSource = snapshot.messages.filter(
    (row) => row.sourceId === message.sourceId
  )
  if (matchingSource.length === 0) return undefined
  const [existing] = matchingSource
  if (
    matchingSource.length !== 1 ||
    !existing ||
    existing.direction !== message.direction ||
    existing.text !== message.text
  )
    throw new ChatwootApiError(409, 'ambiguous Chatwoot message receipt')
  return existing.id
}

/** Read a conversation only after it is linked to an authenticated contact. */
export async function readLinkedChatwootConversation(
  reader: ReturnType<typeof createChatwootReader>,
  link: LinkedChatwootConversation
): Promise<ChatwootConversation & { messages: ChatwootPublicMessage[] }> {
  const current = await reader.conversation(link)
  if (current.contactId !== link.contactId)
    throw new ChatwootApiError(409, 'Chatwoot contact changed')

  const messages = new Map<number, ChatwootPublicMessage>()
  let before: number | undefined
  while (true) {
    const page = await reader.messages(link, before)
    for (const message of page.messages) messages.set(message.id, message)
    if (page.before === null) {
      // Reject a mixed snapshot if the desk changes while we read its pages.
      const latest = await reader.conversation(link)
      if (
        latest.updatedAt !== current.updatedAt ||
        latest.lastMessageAt !== current.lastMessageAt ||
        latest.state !== current.state ||
        latest.contactId !== current.contactId ||
        latest.channel !== current.channel ||
        latest.verifiedIdentifier !== current.verifiedIdentifier
      )
        throw new ChatwootApiError(
          409,
          'Chatwoot conversation changed during reconciliation'
        )
      return {
        ...latest,
        messages: [...messages.values()].sort((a, b) => a.id - b.id),
      }
    }
    before = page.before
  }
}
