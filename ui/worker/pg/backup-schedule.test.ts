import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'
import { BACKUP_CRON } from './backup'

it('runs at night, on the schedule tofu sets', () => {
  const tf = readFileSync('../tofu/console/backups.tf', 'utf8')
  expect(tf).toContain(`cron = "${BACKUP_CRON}"`)
})
