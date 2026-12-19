type ProfileTemplateInput = {
  name: string
  avatar?: { openClaw: string }
  soul: string
  identity: { creature: string; vibe: string; emoji: string; summary: string }
  source?: { ref: string; version: string }
  customize?: { tools: { kind: 'skill' | 'plugin'; ref: string; version: string }[]; sandboxAll: boolean }
}

export function profileTemplate(draft: string, profile: ProfileTemplateInput) {
  const { name, avatar, soul, identity } = profile
  const id = `agent-${draft.slice(0, 8)}`
  const soulBody = profile.source ? `${soul.trim()}\n` : `# SOUL.md\n\n${soul.trim()}\n\n${identity.summary}\n`
  const assets = avatar ? [{ source: avatar.openClaw, path: 'workspace/avatars/profile.png' }] : []
  const identitySettings = [
    `    name: ${JSON.stringify(name)}`,
    ...(identity.creature ? [`    theme: ${JSON.stringify(identity.creature)}`] : []),
    ...(identity.emoji ? [`    emoji: ${JSON.stringify(identity.emoji)}`] : []),
    ...(avatar ? ['    avatar: avatars/profile.png'] : []),
  ]
  function dependencies(kind: 'skill' | 'plugin') {
    const tools = (profile.customize?.tools ?? []).filter((tool) => tool.kind === kind)
    return tools.length ? [`${kind}s:`, ...tools.flatMap(({ ref, version }) =>
      [`  - ref: ${JSON.stringify(ref)}`, `    version: ${JSON.stringify(version)}`])] : [`${kind}s: []`]
  }
  const manifest = [
    '---', 'schemaVersion: 1', 'agent:', `  id: ${id}`, `  name: ${JSON.stringify(name)}`,
    '  identity:', ...identitySettings,
    ...(avatar ? ['workspace:', '  files:', '    - source: workspace/avatars/profile.png', '      path: avatars/profile.png'] : []),
    ...dependencies('skill'), ...dependencies('plugin'), 'mcpServers: {}', 'automations: []', '---', '', soulBody,
  ].join('\n')
  return { id, files: {
    'package.json': JSON.stringify({ name: `arcforge-${id}`, version: '1.0.0', private: true, openclaw: { template: 'CLAW.md' } }, null, 2) + '\n',
    'CLAW.md': manifest,
  }, assets,
  }
}
