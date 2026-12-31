(() => {
  const cores = window.__DEMO_CORES__
  const frames = cores.map(c => {
    c.render()
    return c.sceneManager.renderer.domElement.toDataURL()
  })
  const step = window.demoStep || 0
  window.demoStep = step + 1
  const change = (input, value) => {
    input.value = value
    input.dispatchEvent(new Event('input', { bubbles: true }))
  }
  if (step === 0) {
    const r = document.querySelectorAll('input[type=range]')
    if (cores.length === 2) change(r[1], 38)
    else {
      change(r[0], 1.3)
      change(document.querySelector('input[type=color]'), '#aa2244')
    }
  }
  if (step === 1) document.querySelector('aside button').click()
  if (step === 2) {
    const canvas = cores[0].sceneManager.renderer.domElement
    for (const [type, x] of [['pointerdown', 80], ['pointermove', 160], ['pointerup', 160]]) {
      canvas.dispatchEvent(new PointerEvent(type, { pointerId: 1, pointerType: 'mouse', bubbles: true, buttons: type === 'pointerup' ? 0 : 1, clientX: x, clientY: 100 }))
    }
  }
  return {frames, keys: cores.map(c => Array.from(c.objects.keys()))}
})()
