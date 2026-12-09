# Independent restricted-header assessment

## Result and limits

The header refusal can reject valid Ubuntu 24.04/AppArmor 4.0.1 policy. It does not prove malformed policy. It also does not identify the target source or failing construct.

The supplied job reference is 20261208T214621Z-3a5c7162. Its reported refusal is loaded_policy_complete_structure_header, before writes or probes. I did not contact the target or inspect its policy. I did not approve, deploy, publish, edit tracked files, or change controls.

I assessed complete_source_map in ansible/roles/gateway-runner/files/c235hc-bwrap-profile-worker.py. The local file and the file at source 82f0a5304eee93bd0378188caccbd3dda460afac have the same SHA-256:

f03c7ad418bc2a6e37aeeceb9866cfcb8d5b3ae9f276d30749f83c41db4a48bd

The local parser reports version 4.0.1. Its Ubuntu package is apparmor 4.0.1really4.0.1-0ubuntu0.24.04.7. This is local grammar evidence, not target package verification.

## Authoritative grammar

- Upstream v4.0.1 parser/parser_yacc.y: https://gitlab.com/apparmor/apparmor/-/blob/v4.0.1/parser/parser_yacc.y
- Upstream v4.0.1 parser/parser_lex.l: https://gitlab.com/apparmor/apparmor/-/blob/v4.0.1/parser/parser_lex.l
- Ubuntu package manual: /usr/share/man/man5/apparmor.d.5.gz, dated 2026-04-13, AppArmor 4.0.1.

The yacc production is:

    profile_base: TOK_ID opt_id_or_var opt_cond_list flags TOK_OPEN ... rules TOK_CLOSE
    flags: /* empty */ | opt_flags TOK_OPENPAREN flagvals TOK_CLOSEPAREN
    opt_flags: /* empty */ | TOK_CONDID TOK_EQUALS
    flagvals: flagval | flagvals flagval

opt_flags checks that the conditional name is flags. The lexer consumes commas inside LIST_VAL_MODE. Both commas and whitespace can therefore separate flags. The flags= prefix is optional. Spaces around = and inside parentheses are accepted. The list must contain at least one valid flag. Native semantic checks reject unknown flags and conflicting profile modes.

The manual names enforce, complain, kill, default_allow, unconfined, prompt, audit, mediate_deleted, attach_disconnected, chroot_relative, debug, interruptible and value-bearing flags. Do not copy its BNF spelling attach_disconneced.path: the detailed entry spells attach_disconnected.path. This assessment does not propose supporting every flag.

The lexer ignores newlines in header/list states. The yacc grammar does not impose one physical line per header or closing brace. The preprocessor preserves these layouts; it is not a canonical formatter.

The grammar permits an explicit attachment even when the profile name starts with /. It also permits xattrs conditions, child profiles and hats. Those need separate semantic handling; they are not mere whitespace variants.

## Concrete local reproductions

All commands used the native parser with --config-file=/dev/null --skip-kernel-load --skip-cache. I used --stdout, --names and --preprocess only. All data was synthetic. No policy was loaded and no cache was written. I extracted only the pure structural functions through Python AST, without importing or running the worker entry point.

Each example below also had a separate empty profile named helper. Except where noted, --stdout returned 0, and --preprocess preserved the exact source bytes.

1. profile unrelated /opt/example (attach_disconnected) { followed by a separate closing-brace line: valid; restricted stage header.
2. profile unrelated /opt/example flags = ( attach_disconnected ) {: valid; restricted stage header.
3. profile unrelated /opt/example flags=(enforce,mediate_deleted) {: valid; restricted stage header.
4. profile unrelated, attachment, flags and opening brace on separate lines: valid; restricted stage header.
5. profile unrelated /opt/example {} profile helper {} on one line: valid; restricted stage header.
6. profile unrelated /opt/example followed by an opening brace on the next line: valid.
7. profile unrelated (attach_disconnected) { with no attachment: valid; restricted stage attachment, not header. The regex misreads the bare flag group as an attachment.
8. profile /opt/name /opt/example {: valid; restricted stage attachment.
9. profile unrelated /opt/example xattrs=(user.foo=bar) {: valid; unsupported header shape.

For examples 1-5, complete_source_map raised loaded_policy_complete_structure_header against native preprocessor output. This independently confirms conservative false refusals. It does not show which, if any, occurs on the target.

The restricted regex accepts only absent flags or the exact text flags=(attach_disconnected), with a preceding whitespace separator. It requires a complete header ending at { on one physical line. It cannot accept any body or closing brace on that line.

### Invalid controls

- flags=(not_a_flag): native parser exit 1, Invalid profile flag.
- flags=(enforce,complain): native parser exit 1, conflicting modes.
- flags=(): native parser exit 1, unexpected closing parenthesis.
- A variable assignment after profile definitions: retained parent evidence shows native compile/preprocess exit 1.
- profile unrelated{ } without a token separator: native parser exit 1. Do not assume every compact spelling is valid.

A structural header label alone cannot distinguish these from valid unsupported syntax. The worker calls native --names and --preprocess before complete_source_map, which filters many malformed examples first. Keep that ordering and the later native compilation/equivalence checks.

## Parent-child identity

A valid synthetic parent with profile child and ^hat produced native names:

    helper
    unrelated
    unrelated//child
    unrelated//hat

complete_source_map rejected this at body_construct. It intentionally forbids nested profiles/hats. A valid top-level declaration profile unrelated//child produced the name unrelated//child, but the map rejected it at name.

Do not split // labels or match only their last component. Do not treat child as a top-level identity. Do not infer an attachment for a child from its parent or infer parent linkage solely from spelling. Both nested and explicit hierarchical labels need exact native identity reconciliation. Supporting them requires a bounded scope stack and reviewed semantics, not a wider name regex alone.

The reported header stage is not positive evidence of a child problem. In the current parser, a cleanly formatted nested child reaches body_construct instead. Header failure may also concern a sibling profile in the same complete source, not the requested identity.

## Safety implications and pitfalls

This restriction is custom. AppArmor has no equivalent rule that only flags=(attach_disconnected), one-line headers and flat literal names are valid. However, the restriction currently prevents real ambiguity in attachment ownership and block boundaries. Do not remove it wholesale while it protects those proof obligations.

The map feeds complete inventory equality, protected-name exclusion, attachment exclusion for /usr/bin/bwrap, original/preprocessed compiled-byte equality, and the observed raw buffer digest. Native --names alone does not establish attachments. Compiled-byte equality alone does not prove the custom map interpreted the same attachment semantics.

Specific hazards:

- Do not replace the flag segment with arbitrary .* or [^)]* and assume semantic safety.
- Do not discard flags or rewrite policy before compiling/hash comparison.
- Do not join all lines or split every brace. AARE patterns, variables, quoted strings and body blocks also use braces.
- Do not accept globs or variables as literal disjoint attachments. A pattern can match /usr/bin/bwrap without spelling it literally.
- Do not relax path-name plus explicit-attachment rejection without changing map semantics. Native parser accepts profile /opt/name /usr/bin/bwrap. Mapping its attachment to /opt/name would hide the protected attachment.
- xattrs can affect attachment selection. Do not ignore their syntax and call the resulting map complete.
- attach_disconnected itself has an upstream warning: it can alias disconnected objects and grant unwanted access. Recognition is not a recommendation to add or change this flag.
- chroot_relative and value-bearing attach_disconnected flags can affect path interpretation. Assess these separately rather than adding a universal flag allowlist now.
- Keep custody, source closure, byte/count limits, duplicate checks, exact inventory comparison, semantic compilation, binary equivalence, digest checks and refusal-before-probe/write ordering.
- Do not emit source text, profile names, file paths, parser stderr or raw snippets in public receipts. A hash is a correlation aid, not proof of source identity or attachment.

## Smallest trustworthy next step

Recommendation: diagnostic refinement first. The exact target construct remains unknown, and a grammar expansion cannot yet be justified as its fix.

Keep the refusal. Classify unsupported header shapes with fixed, bounded reason codes inside the existing inspection boundary. Suggested separate facts are flags syntax variant, flag-list variant, header continuation, compact block, xattrs condition, hierarchical identity, and unknown shape. Report these as unsupported shapes, not malformed policy. A recognizer should return unknown when uncertain; classification must not authorize acceptance.

For a later separately authorized read-only target inspection, retain bounded private evidence of the first rejected expanded header: source custody identity, full-source digest, line range and a redacted structural token shape. Do not select a likely distro file or infer the failing profile. Native compile validity can then separate valid unsupported policy from malformed input. The existing production job need not be rerun merely to discover that this custom stage is broad.

If retained target evidence shows only a spelling variant of the already accepted attach_disconnected flag, the smallest acceptance change is token-aware recognition of that same single flag, including optional flags= and bounded whitespace. Retain one header/open-brace per line, literal attachments and flat names for that narrow patch. This avoids new flag semantics, multiline bodies, children and attachment conditions. Add native-positive and native-negative fixtures, including a named profile with bare flags and no attachment.

If evidence instead shows multiline or compact syntax, use a bounded header scanner that separates whitespace/layout from structural tokens. Do not combine that with child-profile support. If evidence shows another flag or child/attachment condition, assess that construct first. Keep unknown cases refused.

## Verification boundary

No tracked file changed. Only this private report was written. No target, live approval or deployment action occurred. Local synthetic results prove grammar compatibility only; they do not prove target cause, target identity, or target repair.
