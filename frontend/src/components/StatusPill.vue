<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  value: string
}>()

const toneClass = computed(() => `tone-${props.value.replace(/_/g, '-')}`)
const label = computed(() => props.value.replace(/_/g, ' '))
</script>

<template>
  <span class="status-pill" :class="toneClass">{{ label }}</span>
</template>

<style scoped>
.status-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--bg-panel);
  color: var(--text-muted);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  white-space: nowrap;
}

.tone-idle {
  border-color: rgba(63, 185, 80, 0.3);
  background: var(--success-soft);
  color: var(--success);
}

.tone-streaming,
.tone-executing {
  border-color: rgba(47, 129, 247, 0.3);
  background: var(--accent-soft);
  color: var(--accent);
}

.tone-waiting-confirmation {
  border-color: rgba(210, 153, 34, 0.3);
  background: var(--warning-soft);
  color: var(--warning);
}

.tone-disconnected,
.tone-error,
.tone-failed {
  border-color: rgba(248, 81, 73, 0.3);
  background: var(--danger-soft);
  color: var(--danger);
}

.tone-connected,
.tone-connecting {
  border-color: rgba(47, 129, 247, 0.3);
  background: var(--accent-soft);
  color: var(--accent);
}
</style>
