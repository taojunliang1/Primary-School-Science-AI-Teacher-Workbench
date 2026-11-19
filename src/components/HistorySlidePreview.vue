<script setup>
import { ref, watch } from 'vue'
import { previewChatArtifact } from '../data/chatApi'

const props = defineProps({
  artifactId: String,
  page: { type: Number, required: true },
  getToken: { type: Function, required: true },
  label: { type: String, required: true },
  exists: Boolean,
})
const url = ref('')
const error = ref('')
watch(() => [props.artifactId, props.page, props.exists], async (_, __, onCleanup) => {
  url.value = ''
  error.value = ''
  if (!props.artifactId || !props.exists) return
  const controller = new AbortController()
  let resource
  onCleanup(() => {
    controller.abort()
    if (resource) URL.revokeObjectURL(resource)
  })
  try {
    const result = await previewChatArtifact({
      artifactId: props.artifactId, token: props.getToken(), page: props.page, signal: controller.signal,
    })
    if (controller.signal.aborted) return
    resource = URL.createObjectURL(result.image)
    url.value = resource
  } catch (e) {
    if (!controller.signal.aborted) error.value = e.message
  }
}, { immediate: true })
</script>
<template>
  <figure>
    <figcaption>{{ label }}</figcaption>
    <div class="slide-frame">
      <img v-if="url" :src="url" :alt="label + ' · 第 ' + page + ' 页'" />
      <span v-else-if="!exists">此版本没有这一页</span>
      <span v-else-if="!artifactId || error">{{ error || '此版本没有预览文件' }}</span>
      <span v-else role="status">正在读取预览…</span>
    </div>
  </figure>
</template>
<style scoped>
figure { min-width: 0; margin: 0; }
figcaption { font-weight: 600; margin-bottom: 8px; }
.slide-frame { display: grid; place-items: center; aspect-ratio: 16 / 9; background: var(--el-fill-color-light); border: 1px solid var(--el-border-color-lighter); border-radius: 8px; overflow: hidden; }
.slide-frame img { width: 100%; height: 100%; object-fit: contain; }
.slide-frame span { padding: 10px; color: var(--el-text-color-secondary); font-size: 13px; }
</style>
