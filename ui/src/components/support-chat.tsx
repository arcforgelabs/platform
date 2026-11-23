import { useEffect } from 'react'
import { useMe } from '@/lib/api'

type ChatwootWindow = Window & {
  chatwootSettings?: Record<string, unknown>
  chatwootSDK?: { run: (o: { websiteToken: string; baseUrl: string }) => void }
  $chatwoot?: {
    setUser: (
      id: string,
      user: { name: string; email: string; identifier_hash: string }
    ) => void
  }
}

// The chat with Arc Forge support (Citadel step 6): Chatwoot's widget from
// the support desk. The Worker gives the settings only to a signed-in
// customer, with a hash of their ID; Chatwoot takes the ID only with it.
// The page sets nothing else: the desk's staff page trusts only the ID.
export function SupportChat() {
  const me = useMe()
  const chat = me.data?.supportChat
  const name = me.data?.name ?? ''
  const email = me.data?.email ?? ''
  useEffect(() => {
    if (!chat || document.getElementById('support-chat-sdk')) return
    const w = window as ChatwootWindow
    w.chatwootSettings = { position: 'right', launcherTitle: 'Support' }
    const ready = () =>
      w.$chatwoot?.setUser(chat.identifier, {
        name,
        email,
        identifier_hash: chat.identifierHash,
      })
    window.addEventListener('chatwoot:ready', ready, { once: true })
    const script = document.createElement('script')
    script.id = 'support-chat-sdk'
    script.src = `${chat.url}/packs/js/sdk.js`
    script.async = true
    script.onload = () =>
      w.chatwootSDK?.run({ websiteToken: chat.websiteToken, baseUrl: chat.url })
    document.body.appendChild(script)
  }, [chat, name, email])
  return null
}
