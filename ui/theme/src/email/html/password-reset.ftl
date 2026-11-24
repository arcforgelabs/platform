<#import "template.ftl" as layout>
<@layout.emailLayout title=msg("passwordResetSubject") button=msg("arcButton.UPDATE_PASSWORD") link=link note=msg("arcLinkExpires", linkExpirationFormatter(linkExpiration))>
${kcSanitize(msg("arcPasswordResetLine"))?no_esc}
</@layout.emailLayout>
