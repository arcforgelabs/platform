export const AGENT_NAMES = [
  'Rock Lobster',
  'Clawdia',
  'Coral',
  'Crabcake',
  'Pincer',
  'Barnacle',
  'Scuttle',
  'Mantis',
  'Snapper',
  'Pebble',
  'Reef',
  'Tidepool',
  'Shelly',
  'Lobster Roll',
  'Crusty',
  'Crawdad',
] as const

export const AGENT_NAME_PATTERN = /^[A-Za-z0-9][A-Za-z0-9 -]{0,39}$/
export const AGENT_NAME_ERROR =
  'Name the agent with 1 to 40 letters, digits, spaces or dashes'
