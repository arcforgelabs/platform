// The caller supplies only the signed-in owner's mapped VM agents.
export async function vmCustomize({ url, accountId, actorId, all, agentLab }) {
  const agents = all.filter((a) => a.account === accountId)
  const missing = () => new Response(null, { status: 404 })
  if (!agents.length) return missing()
  const grants = {
    accountId,
    actorId,
    grantRevision: JSON.stringify(agents.map(({ id, host }) => [id, host])),
  }
  const target = ({ id, host }) => ({
    agentId: id,
    upstreamAgentId: id === host ? 'main' : id,
    computerId: host,
    gatewayId: host,
    generation: 1,
  })
  if (url.pathname.endsWith('/agents')) {
    if (url.searchParams.get('view') !== 'customize') return missing()
    return Response.json({
      ...grants,
      customize: true,
      expiresAt: Date.now() + 90000,
      agents: agents.flatMap((a) => {
        const label = a.status === 'online' && a.label
        return label
          ? [{ ...target(a), label, canInspect: true, canOpen: true }]
          : []
      }),
    })
  }
  const params = url.searchParams
  const selected = agents.find((a) => a.id === params.get('agentId'))
  if (!selected) return missing()
  const expected = target(selected)
  if (
    params.size !== Object.keys(expected).length ||
    Object.entries(expected).some(
      ([key, value]) => params.get(key) !== String(value)
    )
  )
    return missing()
  try {
    const { view, expiresAt } = await agentLab.inspect(selected, actorId)
    return view.ok
      ? Response.json({ ...view, ...grants, expiresAt })
      : missing()
  } catch {
    return new Response(null, { status: 503 })
  }
}
