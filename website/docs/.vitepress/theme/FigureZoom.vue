<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
const props=defineProps({en:Boolean})
const dialog=ref(),source=ref(''),description=ref(''),zoom=ref(false)
const label=props.en?'Enlarge image':'放大图片'
let root,observer
function identify(){
  for(const img of root.querySelectorAll('figure img,.comparelead img')){
    if(img.closest('a, button') || img.hasAttribute('tabindex'))continue
    img.setAttribute('tabindex','0')
    img.setAttribute('role','button')
    img.setAttribute('aria-haspopup','dialog')
    img.setAttribute('aria-label',label+' · '+img.alt)
    img.title=label
  }
}
function open(e){
  if(!e.target.matches('img[aria-haspopup="dialog"]'))return
  if(e.type==='keydown' && !['Enter',' '].includes(e.key))return
  e.preventDefault()
  source.value=e.target.currentSrc||e.target.src
  description.value=e.target.alt
  zoom.value=false
  dialog.value.showModal()
}
onMounted(()=>{
  root=dialog.value.closest('main').querySelector('article')
  identify()
  observer=new MutationObserver(identify)
  observer.observe(root,{childList:true,subtree:true})
  root.addEventListener('click',open)
  root.addEventListener('keydown',open)
})
onBeforeUnmount(()=>{
  observer?.disconnect()
  root?.removeEventListener('click',open)
  root?.removeEventListener('keydown',open)
})
</script>
<template>
  <dialog ref="dialog" class="zoom-photo" :aria-label="label" @click.self="dialog.close()">
    <div>
      <div class="zoom-bar">
        <button type="button" :aria-pressed="zoom" @click="zoom=!zoom">{{zoom?(en?'Fit':'适应窗口'):'2×'}}</button>
        <button type="button" autofocus @click="dialog.close()">{{en?'Close':'关闭'}} ×</button>
      </div>
      <div class="zoom-area" :class="{enlarged:zoom}" tabindex="0">
        <img v-if="source" :src="source" :alt="description">
      </div>
    </div>
  </dialog>
</template>
<style>
.reader img[aria-haspopup=dialog]{cursor:zoom-in}
.reader img[aria-haspopup=dialog]:focus-visible{outline:3px solid #205bcf;outline-offset:-4px}
.reader .zoom-photo{position:fixed;color:#193555;background:white;border:0;border-radius:12px;padding:0;margin:auto;width:min(94vw,1220px);max-width:96vw;max-height:94dvh}
.reader .zoom-photo::backdrop{background:#07192baf}
.zoom-bar{display:flex;justify-content:flex-end;gap:10px;border-bottom:1px solid #deebf3;padding:10px}
.reader .zoom-bar button{cursor:pointer;background:#eef4fc;color:#155089;font:600 14px system-ui;border-radius:6px;border:0;padding:7px 15px}
.zoom-area{max-height:78dvh;overflow:auto;overscroll-behavior:contain}
.reader .zoom-area img{display:block;width:100%;max-width:none;max-height:76dvh;object-fit:contain;margin:0;border:none}
.reader .zoom-area.enlarged img{width:200%;max-height:none}
</style>
