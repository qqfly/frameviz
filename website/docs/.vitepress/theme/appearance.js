// This function also runs inline in <head>, before the first paint. Keep it self-contained.
export function applyAppearance(value) {
  if (value === undefined) {
    try { value = localStorage.getItem('frameviz-appearance') } catch {}
  }
  const mode = value === 'light' || value === 'dark' ? value : 'auto'
  const systemDark = matchMedia('(prefers-color-scheme: dark)').matches
  const root = document.documentElement
  root.dataset.appearance = mode
  const theme = mode === 'auto' ? (systemDark ? 'dark' : 'light') : mode
  if (root.dataset.theme !== theme) root.dataset.theme = theme
  return mode
}

export function darkScene() {
  return document.documentElement.dataset.theme === 'dark'
}

// Keep the current scene and camera intact when changing the palette.
export function watchSceneTheme(update) {
  const observer = new MutationObserver(() => update(darkScene()))
  observer.observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']})
  return () => observer.disconnect()
}

// The renderer accepts linear RGB. Use the same dark canvas color as the CSS backing.
export function viewPalette(dark, light = 0xf7fafc) {
  const linear = hex => [16, 8, 0].map(shift => {
    const c = ((hex >> shift) & 255) / 255
    return c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4
  })
  return {
    background: linear(dark ? 0x172436 : light),
    grid_color: dark ? linear(0x405674) : [.58, .69, .8],
    grid_sub_color: dark ? linear(0x293d55) : [.81, .86, .92]
  }
}
