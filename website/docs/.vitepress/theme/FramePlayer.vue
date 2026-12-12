<script setup>
import { onBeforeUnmount,ref } from 'vue'
const { model }=defineProps({model:{type:Object,required:true}})
const index=ref(model.start),running=ref(false)
let timer
function stop(){
  clearTimeout(timer)
  running.value=false
}
function choose(i){stop();index.value=i}
function play(i=0){
  index.value=i
  if(i===model.rows.length-1)return stop()
  running.value=true
  timer=setTimeout(()=>play(i+1),i===0?950:1850)
}
onBeforeUnmount(stop)
</script>
<template>
  <figure class="preview lab" :class="model.key">
    <div class="lab-controls">
      <div class="viewsteps">
        <button v-for="(row,i) in model.rows" :key="row.label" :data-frame="i" :aria-pressed="i===index" @click="choose(i)">{{ row.label }}</button>
      </div>
      <button v-if="model.play" class="run-through" data-play @click="running?stop():play()">{{model.en?(running?'□ Stop':'▷ Replay'):(running?'□ 停止':'▷ 回放一次')}}</button>
    </div>
    <div v-for="(row,i) in model.rows" :key="i" class="visual" :hidden="i!==index" v-html="row.image"></div>
    <figcaption aria-live="polite"><span :data-caption="index">{{model.rows[index].note}}</span></figcaption>
  </figure>
</template>
