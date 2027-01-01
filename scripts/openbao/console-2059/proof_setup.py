"""Build the private review record only from the authenticated waiting job."""
from console_cloud_proof import Binding
from console_setup_check import ISSUER, MOUNT, claims, role
from console_journal import require
from private_review import CONFIRMATION, DESIRED, PRIOR, VERSION


def review(binding, order, image, instance, run, jobs, settings):
    require(type(binding) is Binding and order.run == 53078342034
            and order.desired == DESIRED and order.prior == PRIOR
            and order.baseline_version == VERSION and order.recovery_of is None
            and order.confirmation == CONFIRMATION)
    binding.prepare(order, image, instance, run, jobs)
    prefix = "repo:arcforgelabs@283047083/platform@1409878220"
    require(settings["use_default"] is True and settings["use_immutable_subject"] is True
            and settings["sub_claim_prefix"] == prefix)
    subject = prefix + ":environment:production-release"
    match = claims(binding)
    path = f"{MOUNT}/data/{binding.run}"
    jwt = dict(role_type="jwt", bound_subject=subject, user_claim="sub",
               bound_audiences=["arcforge-console-delivery-2059"], bound_claims=match.copy(),
               bound_claims_type="string", token_type="service", token_no_default_policy=True,
               token_policies=[f"{MOUNT}-{binding.run}"], token_num_uses=1, token_ttl=60,
               token_max_ttl=60, token_explicit_max_ttl=60)
    role(binding, jwt, subject)
    return dict(issuer=ISSUER, subject=subject, custom_claims=match,
                tags=["tag:console-delivery-2059"], scopes=["auth_keys"],
                role_name=f"job-{binding.run}", role=jwt,
                policy=f'path "{path}" {{ capabilities = ["read"] }}',
                order=binding.scope, expires=binding.deadline)
