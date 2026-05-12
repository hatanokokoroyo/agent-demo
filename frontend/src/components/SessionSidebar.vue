<script setup lang="ts">
import { computed } from 'vue'

import type { SessionRead } from '../api/types'
import StatusPill from './StatusPill.vue'

const props = defineProps<{
  sessions: SessionRead[]
  activeSessionId: string | null
}>()

const emit = defineEmits<{
  select: [sessionId: string]
  create: []
}>()

const formatter = new Intl.DateTimeFormat(undefined, {
  month: 'short',
  day: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

const empty = computed(() => props.sessions.length === 0)

function formatDate(value: string): string {
  return formatter.format(new Date(value))
}
</script>

<template>
  <aside class="sidebar">
    <!-- Brand -->
    <div class="sidebar-brand">
      <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
        <rect width="20" height="20" rx="5" fill="#2f81f7" />
        <path d="M5 10h10M10 5v10" stroke="#fff" stroke-width="2" stroke-linecap="round" />
      </svg>
      <span>Agent Console</span>
    </div>

    <!-- New session button -->
    <button class="btn-new-session" type="button" @click="emit('create')">
      <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
        <path d="M7 1v12M1 7h12" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
      </svg>
      New Session
    </button>

    <!-- Section label -->
    <div class="section-label">
      <span>Sessions</span>
      <span class="count">{{ sessions.length }}</span>
    </div>

    <!-- Session list -->
    <div class="session-list">
      <p v-if="empty" class="empty-hint">
        No sessions yet. Create one to start.
      </p>

      <button
        v-for="session in sessions"
        :key="session.id"
        type="button"
        class="session-item"
        :class="{ active: session.id === activeSessionId }"
        @click="emit('select', session.id)"
      >
        <div class="session-item__row">
          <span class="session-item__title">{{ session.title }}</span>
          <StatusPill :value="session.status" />
        </div>
        <div class="session-item__meta">
          <span>{{ session.model }}</span>
          <span>{{ formatDate(session.updated_at) }}</span>
        </div>
      </button>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  gap: 0;
  width: 240px;
  min-width: 240px;
  height: 100%;
  background: var(--bg-overlay);
  border-right: 1px solid var(--border);
  overflow: hidden;
}

.sidebar-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--border);
  font-weight: 600;
  font-size: 14px;
  color: var(--text);
}

.btn-new-session {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  margin: 12px 12px 4px;
  padding: 7px 12px;
  border-radius: var(--radius-md);
  border: 1px dashed var(--border);
  background: transparent;
  color: var(--text-muted);
  font-size: 13px;
  font-weight: 500;
  transition: border-color 0.15s, color 0.15s, background 0.15s;
}

.btn-new-session:hover {
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-soft);
}

.section-label {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 16px 6px;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--text-disabled);
}

.count {
  background: var(--bg-panel);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 0 6px;
  font-size: 11px;
  color: var(--text-muted);
}

.session-list {
  flex: 1;
  overflow-y: auto;
  padding: 4px 8px 12px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.empty-hint {
  margin: 12px 8px;
  padding: 12px;
  border: 1px dashed var(--border);
  border-radius: var(--radius-md);
  color: var(--text-disabled);
  font-size: 12px;
  text-align: center;
  line-height: 1.6;
}

.session-item {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 8px 10px;
  border-radius: var(--radius-md);
  border: 1px solid transparent;
  background: transparent;
  text-align: left;
  color: var(--text-muted);
  transition: background 0.12s, border-color 0.12s, color 0.12s;
}

.session-item:hover {
  background: var(--bg-panel);
  border-color: var(--border);
  color: var(--text);
}

.session-item.active {
  background: var(--accent-soft);
  border-color: rgba(47, 129, 247, 0.3);
  color: var(--text);
}

.session-item__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.session-item__title {
  font-size: 13px;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-item__meta {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--text-disabled);
}

.session-item.active .session-item__meta {
  color: rgba(47, 129, 247, 0.7);
}
</style>
