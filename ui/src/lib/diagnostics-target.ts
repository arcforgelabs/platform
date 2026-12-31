// The existing database policy fixes this target. Moving it needs a migration.
// Vite supplies only this routing hint. The Worker enforces access.
declare const __DIAGNOSTICS_TARGET__: string
export const diagnosticsTarget = __DIAGNOSTICS_TARGET__
