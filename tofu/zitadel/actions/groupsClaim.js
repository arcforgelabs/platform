// Copies every project role the person holds into one flat "groups" claim,
// for Cloudflare Access policies such as: groups contains claw:acme.
// Zitadel Actions v1: the function name must match the action name.
function groupsClaim(ctx, api) {
  if (ctx.v1.user.grants === undefined || ctx.v1.user.grants.count == 0) {
    return;
  }
  let groups = [];
  ctx.v1.user.grants.grants.forEach(grant => {
    grant.roles.forEach(role => {
      if (groups.indexOf(role) < 0) {
        groups.push(role);
      }
    });
  });
  api.v1.claims.setClaim('groups', groups);
}
