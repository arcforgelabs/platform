import { ContentSection } from '../components/content-section'
import { AppearanceForm } from './appearance-form'

export function SettingsAppearance() {
  return (
    <ContentSection title='Appearance' desc='On this device.'>
      <AppearanceForm />
    </ContentSection>
  )
}
