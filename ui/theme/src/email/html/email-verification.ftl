<#import "template.ftl" as layout>
<@layout.emailLayout title=msg("emailVerificationSubject") button=msg("arcButton.VERIFY_EMAIL") link=link note=msg("arcLinkExpires", linkExpirationFormatter(linkExpiration))>
${kcSanitize(msg("arcEmailVerificationLine"))?no_esc}
</@layout.emailLayout>
