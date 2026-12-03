<script setup>
import { computed, ref } from 'vue'
import { showTime } from '../data/workspaceApi'
const props = defineProps({ invitation: Object })
const copied = ref(false), error = ref('')
const link = computed(() => location.origin + location.pathname + '#join?code=' + encodeURIComponent(props.invitation?.code || ''))
const localOnly = ['localhost','[::1]'].includes(location.hostname) || /^127\./.test(location.hostname)
async function copy() { try { await navigator.clipboard.writeText(link.value); copied.value = true; error.value = '' } catch { error.value = '无法自动复制，请选中下方链接手动复制。' } }
</script>
<template><div v-if="invitation?.code" class="collab-invite"><strong>邀请链接仅本次显示，请私下交给受邀者</strong><span>有效期至 {{ showTime(invitation.expiresAt) }}，仅可使用一次。</span><code>{{ link }}</code><div><el-button size="small" @click="copy">{{ copied ? '已复制邀请链接' : '复制邀请链接' }}</el-button></div><small v-if="localOnly">当前地址只能在这台电脑访问。家长或同事从其他设备打开时，需要使用已部署的网站地址或可访问的局域网地址。</small><small v-if="error">{{ error }}</small></div></template>
