import { randomBytes } from 'node:crypto'
import { existsSync, readFileSync, appendFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const path = join(process.cwd(), '.env.local')
const current = existsSync(path) ? readFileSync(path, 'utf8') : ''
if (/^WEB_SESSION_KEY=.+$/m.test(current)) {
  console.log('Clé de session déjà configurée.')
} else if (/^WEB_SESSION_KEY=/m.test(current)) {
  const next = current.replace(/^WEB_SESSION_KEY=.*$/m, `WEB_SESSION_KEY=${randomBytes(32).toString('base64')}`)
  writeFileSync(path, next, { mode: 0o600 })
  console.log('Clé de session créée.')
} else {
  appendFileSync(path, `${current && !current.endsWith('\n') ? '\n' : ''}WEB_SESSION_KEY=${randomBytes(32).toString('base64')}\n`, { mode: 0o600 })
  console.log('Clé de session créée.')
}
