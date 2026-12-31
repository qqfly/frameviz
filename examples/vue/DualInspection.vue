<script setup lang="ts">
import { FrameVizViewer } from '@frameviz/vue'
defineProps<{ first:string, second:string }>()
</script>
<template>
  <main style="display:flex;height:640px">
    <FrameVizViewer name="first" :view-id="first" ui-theme="dark" locale="zh" style="width:50%" />
    <FrameVizViewer name="second" :view-id="second" ui-theme="light" locale="en" style="width:50%"
      :inspection="{tree:true,axis:true,pick:true,focus:false}" />
  </main>
</template>
