<template>
  <div class="control-panel">
    <h2>{{ t('122') }}</h2>
    
    <div class="section">
      <h3>{{ t('132a') }}</h3>
      <div class="slider-group" v-for="i in 6" :key="i">
        <label>J{{ i }}</label>
        <input 
          type="range" 
          :min="limits[i-1][0]" 
          :max="limits[i-1][1]" 
          v-model.number="joints[i-1]"
          @input="onJointChange"
        />
        <span>{{ joints[i-1].toFixed(1) }}°</span>
      </div>
    </div>
    
    <div class="section">
      <h3>{{ t('132b') }}</h3>
      <button @click="emit('command', { name: 'home', args: {} })">
        {{ t('133') }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { messages } from '@frameviz/vue'
const t=messages()
import { ref, watch } from 'vue'

const props = defineProps<{
  jointPositions?: number[] // in degrees
}>()

const emit = defineEmits<{
  (e: 'command', cmd: { name: string; args: Record<string, any> }): void
}>()

// Whole degrees inside each sample joint limit.
const limits = [[-169,169],[-99,130],[-200,70],[-269,269],[-130,130],[-359,359]]
const joints = ref([0, 0, 0, 0, 0, 0])

// Watch for external joint position updates (e.g., from backend)
watch(
  () => props.jointPositions,
  (newPositions) => {
    if (newPositions && newPositions.length === 6) {
      joints.value = [...newPositions]
    }
  },
  { immediate: true }
)

function onJointChange() {
  emit('command', {
    name: 'set_joints',
    args: { positions: joints.value.map(j => j * Math.PI / 180) }
  })
}
</script>

<style scoped>
.control-panel {
  padding: 16px;
}

.control-panel h2 {
  margin: 0 0 16px 0;
  font-size: 16px;
  font-weight: 500;
}

.section {
  margin-bottom: 24px;
}

.section h3 {
  margin: 0 0 12px 0;
  font-size: 14px;
  font-weight: 400;
  color: #b5c5d7;
}

.slider-group {
  display: grid;
  grid-template-columns: 30px 1fr 50px;
  gap: 8px;
  align-items: center;
  margin-bottom: 8px;
}

.slider-group label {
  font-size: 12px;
  color: #b5c5d7;
}

.slider-group input[type="range"] {
  width: 100%;
  accent-color: #75e2d2;
}

.slider-group span {
  font-size: 12px;
  text-align: right;
}

button {
  display: block;
  width: 100%;
  padding: 10px;
  margin-bottom: 8px;
  background: #14554f;
  border: 1px solid #24303c;
  border-radius: 6px;
  color: #eee;
  font-size: 14px;
  cursor: pointer;
  transition: background 0.2s;
}

button:hover {
  background: #17685f;
}
</style>
