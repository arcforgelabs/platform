<#import "template.ftl" as layout>
<@layout.emailLayout title=msg("passwordResetSubject") button=msg("arcButton.UPDATE_PASSWORD") link=link note=msg("arcLinkExpires", linkExpirationFormatter(linkExpiration))>
</@layout.emailLayout>
