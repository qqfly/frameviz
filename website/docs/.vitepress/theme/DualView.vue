<script setup>
import LiveDemo from './LiveDemo.vue'
import site from '../../../site.json'
defineProps({en:Boolean})
</script>
<template>
  <LiveDemo home kind="target_trajectory" :en="en">
    <div class="trajectory-images">
      <img :src="site.base+'media/side5.png'" :alt="en?'Oblique view':'斜视图'">
      <img :src="site.base+'media/top5.png'" :alt="en?'Top view':'俯视图'">
    </div>
  </LiveDemo>
</template>
<style>
.trajectory-images{display:grid;grid-template-columns:1fr 1fr}
.trajectory-images img{width:100%}
</style>
