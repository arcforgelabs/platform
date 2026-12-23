export const states = {
  disabled: { label: 'Paired', state: 'off' },
  paused: { label: 'Remote access paused', state: 'paused' },
  unavailable: { label: 'Remote unavailable', state: 'down' },
  ready: { label: 'Ready', state: 'ok' },
} as const
export const archiveLabel = {
  archiving: 'Archiving',
  archived: 'Archived',
  unarchiving: 'Unarchiving',
  'archive-blocked': 'Archive interrupted',
  'archive-cancelling': 'Cancelling archive',
  'archive-cancel-blocked': 'Archive cancellation interrupted',
  'restore-blocked': 'Unarchive interrupted',
} as const
