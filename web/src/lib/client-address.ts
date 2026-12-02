import 'server-only'

import { isIP } from 'node:net'
import { headers } from 'next/headers'

export async function proxyClientAddress(): Promise<string | null> {
  if (process.env.SOUPLAS_TRUST_PROXY_HEADERS !== '1') return null
  const address = (await headers()).get('x-souplas-client-ip')
  return address && isIP(address) ? address : null
}
