import { AgentPictures } from '../appearance/appearance-form'
import { ContentSection, SettingsCard } from '../components/content-section'
import { SupportAccess } from './support-access'

// Settings for the Agents product, under its own rail icon and name, as the
// Blacksmith console does for each product (Samuel, 25 Nov 2026).
export function SettingsAgents() {
  return (
    <ContentSection title='Agents'>
      <SettingsCard>
        <AgentPictures />
      </SettingsCard>
      <SettingsCard>
        <SupportAccess />
      </SettingsCard>
    </ContentSection>
  )
}
