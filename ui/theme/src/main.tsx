import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { KcPage } from './kc.gen'
import './login/styles.css'

// Follow the device setting: dark unless the device asks for light. The
// attributes are the OpenClaw theme engine's, for the Knot family.
const light = window.matchMedia('(prefers-color-scheme: light)').matches
const root = document.documentElement
root.dataset.theme = light ? 'openknot-light' : 'openknot'
root.dataset.themeMode = light ? 'light' : 'dark'
root.style.colorScheme = light ? 'light' : 'dark'

// `pnpm dev` shows a page with mock data, for example /?page=login.ftl.
// The mock code is only in the dev build.
if (import.meta.env.DEV && !window.kcContext) {
  const { getKcContextMock } = await import('./login/KcPageStory')
  const page = new URLSearchParams(location.search).get('page') ?? 'login.ftl'
  window.kcContext = getKcContextMock({ pageId: page as never })
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {window.kcContext ? (
      <KcPage kcContext={window.kcContext} />
    ) : (
      <p>No Keycloak context.</p>
    )}
  </StrictMode>
)
