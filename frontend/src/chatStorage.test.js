import { beforeEach, describe, expect, it } from 'vitest'
import { clearLegacyScanoraStorage } from './chatStorage'

beforeEach(() => {
  sessionStorage.clear()
  localStorage.clear()
})

describe('legacy Scanora browser storage', () => {
  it.each(['sessionStorage', 'localStorage'])('purges historical credentials and payloads from %s', (name) => {
    const storage = window[name]
    storage.setItem('scanora:session', '{"analysis":"legacy data"}')
    storage.setItem('scanora:chat', '["legacy conversation"]')
    storage.setItem('scanora:chat:legacy-data-in-key', '["legacy conversation"]')
    storage.setItem('another-app', 'unrelated')
    clearLegacyScanoraStorage()
    expect(storage.length).toBe(1)
    expect(storage.getItem('another-app')).toBe('unrelated')
  })

  it('tolerates corrupt values and repeated cleanup', () => {
    sessionStorage.setItem('scanora:session', '{bad json')
    clearLegacyScanoraStorage()
    clearLegacyScanoraStorage()
    expect(sessionStorage.length).toBe(0)
  })
})
