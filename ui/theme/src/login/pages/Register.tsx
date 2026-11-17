import { useState } from 'react'
import type { JSX } from 'keycloakify/tools/JSX'
import type { LazyOrNot } from 'keycloakify/tools/LazyOrNot'
import { getKcClsx } from 'keycloakify/login/lib/kcClsx'
import type { UserProfileFormFieldsProps } from 'keycloakify/login/UserProfileFormFieldsProps'
import type { PageProps } from 'keycloakify/login/pages/PageProps'
import type { KcContext } from '../KcContext'
import type { I18n } from '../i18n'
import { lead, primaryButton, quietLink } from '../ui'

type Props = PageProps<Extract<KcContext, { pageId: 'register.ftl' }>, I18n> & {
  UserProfileFormFields: LazyOrNot<
    (props: UserProfileFormFieldsProps) => JSX.Element
  >
}

// Self sign-up (tofu/keycloak self_registration_enabled). One form, one
// button. Keycloak's own user-profile fields keep the realm's rules (email,
// first and last name). With the email check on, Keycloak asks for the
// password after this page, then sends the link. No reCAPTCHA: the edge
// challenge (tofu/edge-rules) guards this page.
export default function Register(props: Props) {
  const {
    kcContext,
    i18n,
    doUseDefaultCss,
    Template,
    classes,
    UserProfileFormFields,
  } = props
  const { kcClsx } = getKcClsx({ doUseDefaultCss, classes })
  const { url, messagesPerField } = kcContext
  const [submittable, setSubmittable] = useState(false)

  return (
    <Template
      kcContext={kcContext}
      i18n={i18n}
      doUseDefaultCss={doUseDefaultCss}
      classes={classes}
      headerNode='Make your sign-in'
      displayMessage={messagesPerField.exists('global')}
    >
      <p className={lead}>Next, you choose your box.</p>
      <form
        id='kc-register-form'
        action={url.registrationAction}
        method='post'
        className='flex flex-col'
      >
        <UserProfileFormFields
          kcContext={kcContext}
          i18n={i18n}
          kcClsx={kcClsx}
          onIsFormSubmittableValueChange={setSubmittable}
          doMakeUserConfirmPassword
        />
        <button
          type='submit'
          disabled={!submittable}
          className={`${primaryButton} mt-2`}
        >
          Continue
        </button>
      </form>
      <p className='mt-4 text-center'>
        <a href={url.loginUrl} className={quietLink}>
          I have a sign-in
        </a>
      </p>
    </Template>
  )
}
