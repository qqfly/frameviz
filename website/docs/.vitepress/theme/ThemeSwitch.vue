<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { applyAppearance, darkScene } from './appearance.js'

const props = defineProps({ en: Boolean })
const dark = ref(false)
const action = computed(() => dark.value
  ? (props.en ? 'Switch to light mode' : '切换到浅色模式')
  : (props.en ? 'Switch to dark mode' : '切换到深色模式'))

let media
function update(mode) {
  applyAppearance(mode)
  dark.value = darkScene()
}
function toggle() {
  const next = darkScene() ? 'light' : 'dark'
  update(next)
  try { localStorage.setItem('frameviz-appearance', next) } catch {}
}
function systemChange() {
  if (document.documentElement.dataset.appearance === 'auto') update('auto')
}
function onStorage(event) {
  if (event.key === null || event.key === 'frameviz-appearance') update()
}
function onPageShow(event) {
  if (event.persisted) update()
}
onMounted(() => {
  update(document.documentElement.dataset.appearance)
  media = matchMedia('(prefers-color-scheme: dark)')
  media.addEventListener('change', systemChange)
  window.addEventListener('storage', onStorage)
  window.addEventListener('pageshow', onPageShow)
})
onBeforeUnmount(() => {
  media?.removeEventListener('change', systemChange)
  window.removeEventListener('storage', onStorage)
  window.removeEventListener('pageshow', onPageShow)
})
</script>

<template>
  <button type="button" class="theme-trigger" :title="action" :aria-label="action" @click="toggle">
    <svg aria-hidden="true" viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
      <g class="theme-day"><circle cx="12" cy="12" r="4.25"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4m0-14.2-1.4 1.4M6.3 17.7l-1.4 1.4"/></g>
      <path class="theme-night" d="M20.8 14A9.2 9.2 0 0 1 10 3.2 9.2 9.2 0 1 0 20.8 14Z"/>
    </svg>
  </button>
</template>
<style>
/* The icon shows the destination, including before Vue mounts. */
.theme-trigger .theme-day,html[data-theme=dark] .theme-trigger .theme-night{display:none}
html[data-theme=dark] .theme-trigger .theme-day{display:block}
button.theme-trigger{
  display:inline-grid;place-items:center;flex:none;align-self:center;
  width:34px;height:34px;padding:0;margin:0 -6px;cursor:pointer;
  background:transparent;border:0;border-radius:50%;
  color:var(--text,var(--ink,#1d3656));
}
html[data-theme=dark] .theme-trigger{color:var(--accent)}
button.theme-trigger:hover{background:var(--hover,#edf3fa);color:var(--accent,#1456cd)}
button.theme-trigger:focus-visible{outline:2px solid var(--accent,#1456cd);outline-offset:1px}
.reader header small{align-items:center}
@media(max-width:650px){button.theme-trigger{margin:0 -3px;width:36px;height:36px}}
@media(max-width:440px){
 .product .nav nav{gap:10px}
 .product .nav .brand{gap:5px;font-size:18px}
 .product .nav .brand img{width:26px}
 .reader header small{gap:9px}
}
@media(max-width:380px){
 .product .nav .brand img{display:none}
 .reader header small .compare-top{display:none}
 .product .nav nav{gap:8px}
}
</style>
