// Private fixture only. Access is the preview's directory, health and
// maintenance are synthetic. Enrollment, RPCs, publication and verification
// use the Worker modules with the same system pool as the rest of the lab.
import { createHash } from 'node:crypto'

export async function signedLab({ load, system, client, accountId }) {
  const { enrollmentStore, connectorTransport } = await load(
    'gateways/connector-transport'
  )
  const { gatewayTransaction, publicationOperations } =
    await load('pg/operations')
  const { signedReader } = await load('customize/signed')
  const { publicationStore } = await load('customize/store')
  const { advanceRename, confirmRename } = await load('customize/publication')
  const { draftAgentName } = await load('customize/inventory')
  const { editHealth } = await load('connector/health-decision')
  const enrollment = enrollmentStore(
    accountId,
    gatewayTransaction(system, accountId)
  )
  const org = { version: 1, accountId }

  return async function connect({
    id,
    host,
    actorId,
    authorize,
    signal,
    inspectOnly = false,
  }) {
    const role = await authorize()
    const computer = { computerId: host, gatewayId: host, generation: 1 }
    const target = {
      ...computer,
      scope: 'agent',
      agentId: id,
      upstreamAgentId: id === host ? 'main' : id,
    }
    const grantRevision = crypto.randomUUID()
    const binding = { ...computer, accountId, actorId, grantRevision }
    const access = {
      ...binding,
      version: 1,
      organisationRole: role,
      capabilities: inspectOnly
        ? ['discover', 'agent.open']
        : ['discover', 'agent.open', 'agent.edit'],
      expiresAt: Date.now() + 90000,
    }
    const current = () => !signal.aborted && Date.now() < access.expiresAt
    const assertCurrent = () => {
      if (!current()) throw Error('expired')
    }
    async function recheck() {
      if ((await authorize()) !== role) throw Error('role changed')
      assertCurrent()
      return true
    }
    // This is a private provisioning read, separate from the RPC response.
    const { publicKey } = await client({ agent: id, pin: true })
    let approved
    const channel = {
      ...binding,
      enrolledKey: publicKey,
      current,
      async request(method, query) {
        await recheck()
        const req = { agent: id, binding, method, query }
        if (
          method === 'arcforge.inventory.rename' ||
          method === 'arcforge.inventory.picture'
        ) {
          if (
            !approved ||
            (method === 'arcforge.inventory.picture') !==
              (approved.action === 'agent.picture') ||
            query.operationId !== approved.operationId ||
            query.enrollmentRevision !== pin.revision
          )
            throw Error('unapproved')
          req.approved = approved
          approved = undefined
        }
        return client(req)
      },
    }
    let [pin] = await enrollment.keys(access)
    if (!pin) {
      // Only the initial enrollment can use a null prior. Revocations,
      // expiry and key changes require explicit reprovisioning.
      await enrollment.enroll(
        {
          ...computer,
          accountId,
          publicKey,
          expiresAt: Date.now() + 30 * 86400000,
        },
        null,
        channel,
        signal,
        assertCurrent
      )
      ;[pin] = await enrollment.keys(access)
    }
    if (!pin || pin.publicKey !== publicKey) throw Error('pin mismatch')
    const transport = connectorTransport({
      keys: enrollment.keys,
      channel: async () => channel,
      enabled: current,
      writesEnabled: () => !inspectOnly && current(),
    })
    const source = {
      now: Date.now,
      key: async () => {
        const [latest] = await enrollment.keys(access)
        return latest?.revision === pin.revision ? latest.publicKey : null
      },
      read: (query) => transport.read(access, query, signal),
    }
    if (inspectOnly) {
      const { loadCustomize } = await load('customize/connector')
      const view = await loadCustomize(
        async () => {
          await recheck()
          return {
            ...org,
            enabled: true,
            actorId,
            access,
            now: Date.now(),
            inventory: { ...org, computer, agents: [target] },
          }
        },
        target,
        signedReader(source)
      )
      return { view, expiresAt: access.expiresAt }
    }
    const profile = await signedReader(source).profile({ ...org, target })
    if (!profile) throw Error('unverified profile')
    return {
      before: {
        observedAt: profile.observedAt,
        name: profile.data.name,
        revision: profile.revision,
      },
      async updateProfile(name, avatar) {
        const picture = avatar
          ? createHash('sha256').update(avatar).digest('hex')
          : undefined
        const observedAt = profile.observedAt
        const evidence = ['connector', 'runtime', 'probe'].map((source) => ({
          ...org,
          source,
          target:
            source === 'probe' ? { ...computer, scope: 'gateway' } : target,
          sequence: 1,
          observedAt,
          expiresAt: access.expiresAt,
          state: 'connected',
          allowedActions: ['agent.edit'],
          reason: 'fresh_report',
          healthRevision: profile.revision,
          incidentId: null,
        }))
        const snapshot = () => ({
          ...org,
          enabled: true,
          access,
          target,
          evidence,
          now: Date.now(),
          inventoryRevision: pin.revision,
          maintenanceRevision: 'lab',
          maintenanceClear: true,
          verifiedUntil: access.expiresAt,
          revision: profile.revision,
        })
        const resolve = async () => {
          await recheck()
          return {
            ctx: {
              ...org,
              enabled: true,
              actorId,
              access,
              now: Date.now(),
              inventory: { ...org, computer, agents: [target] },
              reports: { profile },
            },
            evidence,
            signalsEnabled: true,
            exactAgentRename: true,
            exactAgentPicture: true,
          }
        }
        const { healthRevision } = await editHealth(snapshot())
        const change = {
          ...org,
          actorId,
          target,
          grantRevision,
          expectedRevision: profile.revision,
          operationId: crypto.randomUUID(),
          healthRevision,
          expiresAt: Date.now() + 30000,
        }
        const op = { change, name, picture }
        const draft = draftAgentName((await resolve()).ctx, {
          ...change,
          name,
          picture,
        })
        if (!draft.ok) throw Error('invalid draft')
        const scope = { accountId, actorId, agent: target }
        const transaction = {
          run: (execute) =>
            system.transaction(async (query) => {
              await query('SET TRANSACTION ISOLATION LEVEL SERIALIZABLE', [])
              const scoped = { transaction: (fn) => fn(query) }
              let deadline = change.expiresAt
              const result = await execute({
                store: publicationStore(
                  // resolve() just checked directory access before this stage.
                  // A second directory query under PGlite's single connection
                  // would deadlock. Keep checking the request lease here.
                  publicationOperations(scoped, scope, async () => current())
                ),
                fence: {
                  transaction: (_stage, _change, check) => check(snapshot()),
                },
                limit: (until) => {
                  deadline = Math.min(deadline, until)
                },
              })
              assertCurrent()
              if (Date.now() >= deadline) throw Error('expired')
              return result
            }),
        }
        for (const stage of ['enqueue', 'claim', 'dispatch']) {
          const result = await advanceRename(
            await resolve(),
            draft.draft,
            op,
            stage,
            transaction
          )
          if (
            !result.ok ||
            result.status !== (stage === 'dispatch' ? 'dispatch' : 'pending')
          )
            throw Error('profile change denied at ' + stage)
          if (stage === 'dispatch')
            approved = picture ? { ...result.command, avatar } : result.command
        }
        const receipt = await transport.dispatch(access, op, signal)
        if (!receipt) throw Error('missing receipt')
        const store = publicationStore(
          publicationOperations(system, scope, recheck)
        )
        const applied = await confirmRename(resolve, op, receipt, store, source)
        if (applied.status !== 'applied') throw Error('unverified receipt')
        return { name, revision: applied.result.appliedRevision }
      },
    }
  }
}
