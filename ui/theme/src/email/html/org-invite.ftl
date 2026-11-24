<#import "template.ftl" as layout>
<#-- Keycloak needs a unique organisation name, so the stored name ends with
     " (<account ID>)". The email shows only the name the customer typed. -->
<#assign account = organization.name?remove_ending(" (" + organization.alias + ")")>
<@layout.emailLayout title=msg("arcOrgInviteTitle", account) button=msg("arcButton.orgInvite", account) link=link note=msg("arcLinkExpires", linkExpirationFormatter(linkExpiration))>
${kcSanitize(msg("arcOrgInviteLine", account))?no_esc}
</@layout.emailLayout>
