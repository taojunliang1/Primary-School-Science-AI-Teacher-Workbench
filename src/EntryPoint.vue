<script setup>
import { defineAsyncComponent, onBeforeUnmount, onMounted, ref } from 'vue'
import { familyRoute } from './data/workspaceApi'
const TeacherApp = defineAsyncComponent(() => import('./App.vue'))
const FamilyPortal = defineAsyncComponent(() => import('./components/FamilyPortal.vue'))
const family = ref(familyRoute(window.location.hash)), child = ref(null)
let previous = window.location.hash, changing = false
async function routeChanged() {
  const hash = window.location.hash, next = familyRoute(hash)
  if (next === family.value) { previous = hash; return }
  if (changing) return
  changing = true
  try {
    if (child.value?.canLeave && !await child.value.canLeave()) { window.location.hash = previous; return }
    family.value = next; previous = hash
  } finally { changing = false }
}
onMounted(() => window.addEventListener('hashchange', routeChanged))
onBeforeUnmount(() => window.removeEventListener('hashchange', routeChanged))
</script>
<template><FamilyPortal v-if="family" ref="child"/><TeacherApp v-else ref="child"/></template>
