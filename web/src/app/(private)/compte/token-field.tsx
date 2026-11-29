'use client'

import { useEffect, useState } from 'react'

export function TokenField({ label }: { label: string }) {
  const [token, setToken] = useState('')

  useEffect(() => {
    const readToken = () => {
      const value = new URLSearchParams(window.location.hash.slice(1)).get('token')
      if (value) {
        setToken(value)
        window.history.replaceState(window.history.state, '', window.location.pathname + window.location.search)
      }
    }
    readToken()
    window.addEventListener('hashchange', readToken)
    return () => window.removeEventListener('hashchange', readToken)
  }, [])

  return <label>{label}<input name="token" minLength={20} maxLength={200} autoComplete="off" value={token} onChange={event => setToken(event.target.value)} required /></label>
}
