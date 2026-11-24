<#import "template.ftl" as layout>
<@layout.emailLayout title=msg("emailVerificationSubject") button=msg("arcButton.VERIFY_EMAIL") link=link note=msg("arcLinkExpires", linkExpirationFormatter(linkExpiration))>
</@layout.emailLayout>
