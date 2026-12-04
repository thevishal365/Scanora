export function clearLegacyScanoraStorage() {
  for (const storageName of ['sessionStorage', 'localStorage']) {
    try {
      const storage = window[storageName]
      for (let index = storage.length - 1; index >= 0; index -= 1) {
        const key = storage.key(index)
        if (key === 'scanora:session' || key === 'scanora:chat' || key?.startsWith('scanora:chat:')) {
          storage.removeItem(key)
        }
      }
    } catch {
      // Some browsers block storage access entirely.
    }
  }
}
