<script setup>
import {useData} from 'vitepress'
import site from '../../../site.json'
const {frontmatter} = useData()
const featured = [
  ['picking','点选与平移','Pick and move points'],
  ['target_trajectory','双视图拖动','Drag a path in two views'],
  ['instancing','512 个方块的波浪','Animate 512 boxes'],
  ['projection','比较相机投影','Compare projections']
]
const topics=frontmatter.value.topic==='browse' ? featured.concat([
  ['gizmo','移动和旋转物体','Move and rotate objects'],
  ['lines_indices','连接线段','Connect line segments'],
  ['pointcloud_mesh','点云与网格','Points and meshes'],
  ['pcd_pointcloud','点云采样','Sample a PCD file'],
  ['scene_slider','滑条与回调','Slider callbacks'],
  ['export_html','播放离线动画','Play an offline animation']
]) : featured
</script>
<template>
<div class="live-links" id="interactive">
  <b><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M12 2 3 7v10l9 5 9-5V7zM3 7l9 5 9-5M12 12v10"/></svg>{{frontmatter.en?'Interactive examples':'交互示例'}}</b>
  <a v-for="[id,zh,en] in topics" :key="id" :href="site.base+(frontmatter.en?'':'zh/')+'docs/'+id+'/#live'">{{frontmatter.en?en:zh}} <span>→</span></a>
</div>
</template>
<style>
.live-links{display:flex;align-items:center;flex-wrap:wrap;gap:12px 28px;border-top:1px solid #dfe6ef;padding:18px 0 4px;margin:22px 0 0;font-size:14px}
.live-links b{color:#172b43;display:flex;align-items:center;gap:7px}
.live-links a{font-weight:550}
.reader .live-links{margin:20px 0 24px}
@media(max-width:740px){.live-links{display:grid;grid-template-columns:1fr 1fr;gap:13px;padding-block:14px;font-size:13px}.live-links b{grid-column:1/-1}.live-links a span{display:none}}
</style>
