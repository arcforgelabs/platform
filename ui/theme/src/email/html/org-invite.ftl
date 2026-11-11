<#import "template.ftl" as layout>
<@layout.emailLayout title=msg("arcOrgInviteTitle", organization.name) button=msg("arcButton.orgInvite", organization.name) link=link>
${kcSanitize(msg("arcOrgInviteLine", organization.name, linkExpirationFormatter(linkExpiration)))?no_esc}
</@layout.emailLayout>
