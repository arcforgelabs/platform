// Run from ui with Node 24 after importing the reviewed release.
import { deepStrictEqual } from 'node:assert'
import { execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { nextVersion } from '../worker/legal-versions.ts'

const file = new URL('../legal-versions.json', import.meta.url)
const history = JSON.parse(readFileSync(file, 'utf8'))
const { documents } = JSON.parse(
  readFileSync(new URL('../legal-release.json', import.meta.url), 'utf8')
)
const prior = JSON.parse(
  execFileSync('git', ['show', 'HEAD:ui/legal-versions.json'], {
    cwd: new URL('../', import.meta.url),
    encoding: 'utf8',
  })
)
deepStrictEqual(
  history.slice(0, prior.length),
  prior,
  'Previously numbered legal releases must not change'
)
const month = process.argv[2]
const version = nextVersion(history.at(-1)?.version, month)
if (
  Object.entries(documents).every(([route, hash]) =>
    history.some((entry) => entry.documents[route] === hash)
  )
) {
  console.log('All documents already have numbers.')
} else {
  history.push({ version, documents })
  writeFileSync(file, JSON.stringify(history, null, 2) + '\n')
  console.log(version)
}
