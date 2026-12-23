import { defineChannelPluginEntry } from 'openclaw/plugin-sdk/channel-core'
import { appendSessionTranscriptMessageByIdentityStrict } from 'openclaw/plugin-sdk/session-transcript-runtime'
import { DatabaseSync } from 'node:sqlite'
import { staffMessage } from './staff.mjs'

const id = 'arcforgelabs-chatwoot'
const name = 'Platform Chatwoot'
const store = '/var/lib/arc-support-lab-ui/conversation-sessions.sqlite'
export default defineChannelPluginEntry({
  id,
  name,
  description: 'Receive verified public staff replies from Platform.',
  plugin: {
    id,
    meta: {
      id,
      label: 'Chatwoot',
      selectionLabel: name,
      docsPath: '/channels/' + id,
      blurb: 'Inbound staff messages only.',
    },
    capabilities: { chatTypes: ['group'] },
    gateway: {
      // The gateway RPC is the receiver. No polling or outbound transport.
      async startAccount({ abortSignal }) {
        if (!abortSignal.aborted)
          await new Promise((resolve) =>
            abortSignal.addEventListener('abort', resolve, { once: true }),
          )
      },
    },
    config: {
      listAccountIds: () => ['lab'],
      resolveAccount: () => ({
        accountId: 'lab',
        enabled: true,
        configured: true,
      }),
      isConfigured: () => true,
    },
  },
  registerFull(api) {
    api.registerGatewayMethod(
      id + '.staff',
      async ({ params, respond }) => {
        try {
          const db = new DatabaseSync(store, { readOnly: true })
          let binding
          try {
            binding = db
              .prepare('SELECT * FROM threads WHERE thread=?')
              .get(params.thread)
          } finally {
            db.close()
          }
          const message = staffMessage(params, binding)
          const result = await appendSessionTranscriptMessageByIdentityStrict({
            config: api.config,
            agentId: 'support-lab',
            sessionId: binding.session_id,
            sessionKey: binding.session_key,
            updateMode: 'inline',
            message,
          })
          if (result.kind !== 'result') throw Error('Transcript refused')
          respond(true, { ok: true, key: message.idempotencyKey })
        } catch (error) {
          api.logger.warn('Chatwoot staff event withheld: ' + error.name)
          respond(false, undefined, {
            code: 'INVALID_REQUEST',
            message: 'Staff event withheld',
          })
        }
      },
      { scope: 'operator.admin' },
    )
  },
})
