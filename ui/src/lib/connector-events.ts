import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useMe } from './api'

export function useConnectorEvents() {
  const { data: me } = useMe()
  const query = useQueryClient()
  const accounts = me?.connectorPush
    ? (me.accounts ?? [])
        .map(({ id }) => id)
        .sort()
        .join(',')
    : ''
  useEffect(() => {
    if (!accounts) return
    let refresh: ReturnType<typeof setTimeout> | undefined
    let reports = false
    let setups = false
    const invalidate = (event: 'reported' | 'setup' | 'open') => {
      reports ||= event !== 'setup'
      setups ||= event !== 'reported'
      if (refresh !== undefined) return
      refresh = setTimeout(() => {
        refresh = undefined
        if (reports) void query.invalidateQueries({ queryKey: ['claws'] })
        if (setups)
          void query.invalidateQueries({ queryKey: ['purchase-status'] })
        reports = false
        setups = false
      }, 100)
    }
    const clean = accounts
      .split(',')
      .map((account) => watch(account, invalidate))
    return () => {
      clean.forEach((close) => close())
      clearTimeout(refresh)
    }
  }, [accounts, query])
}

function watch(
  account: string,
  invalidate: (event: 'reported' | 'setup' | 'open') => void
) {
  let stopped = false
  let delay = 1000
  let socket: WebSocket
  let retry: ReturnType<typeof setTimeout>
  let timeout: ReturnType<typeof setTimeout>
  let heartbeat: ReturnType<typeof setInterval>
  function clearLink() {
    clearTimeout(timeout)
    clearInterval(heartbeat)
  }
  function open() {
    const url = new URL(
      '/api/accounts/' + encodeURIComponent(account) + '/connector/events',
      window.location.href
    )
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(url)
    socket = ws
    const close = () => ws.close()
    timeout = setTimeout(close, 15_000)
    ws.addEventListener('open', () => {
      if (stopped) return close()
      clearTimeout(timeout)
      delay = 1000
      invalidate('open')
      heartbeat = setInterval(() => {
        if (ws.readyState !== WebSocket.OPEN) return
        ws.send('ping')
        timeout = setTimeout(close, 12_000)
      }, 25_000)
    })
    ws.addEventListener('message', (event) => {
      if (stopped) return
      if (event.data === 'pong') clearTimeout(timeout)
      if (event.data === 'reported' || event.data === 'setup')
        invalidate(event.data)
    })
    ws.addEventListener('error', close)
    ws.addEventListener(
      'close',
      () => {
        clearLink()
        if (stopped) return
        retry = setTimeout(open, delay + Math.floor(Math.random() * 500))
        delay = Math.min(delay * 2, 60_000)
      },
      { once: true }
    )
  }

  open()
  return () => {
    stopped = true
    clearTimeout(retry)
    clearLink()
    socket.close()
  }
}
