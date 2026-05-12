<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import ConfirmationDrawer from '../components/ConfirmationDrawer.vue'
import ChatTimeline from '../components/ChatTimeline.vue'
import ComposerPanel from '../components/ComposerPanel.vue'
import SessionSidebar from '../components/SessionSidebar.vue'
import StatusPill from '../components/StatusPill.vue'
import { useAgentStore } from '../stores/agent'
import type { ConfirmationDecision, TrustScope } from '../api/types'

const store = useAgentStore()
const route = useRoute()
const router = useRouter()

const bootstrapped = ref(false)
const modelOptions = [
  { value: 'deepseek-chat', label: 'DeepSeek Chat' },
  { value: 'deepseek-reasoner', label: 'DeepSeek Reasoner' },
]

const routeSessionId = computed(() => {
  const raw = route.params.sessionId
  return typeof raw === 'string' ? raw : null
})

const statusText = computed(() => {
  if (store.pendingConfirmation) {
    return 'Waiting for approval'
  }

  switch (store.connectionState) {
    case 'connecting':
      return 'Connecting…'
    case 'connected':
      return 'Live'
    case 'disconnected':
      return 'Reconnecting…'
    default:
      return 'Ready'
  }
})

const auditStats = computed(() => ({
  confirmations: store.history?.confirmation_requests.length ?? 0,
  executions: store.history?.command_executions.length ?? 0,
  trustRules: store.history?.trust_rules.length ?? 0,
}))

async function bootstrap(): Promise<void> {
  await store.loadSessions()
  const initialSessionId = routeSessionId.value ?? store.sessions[0]?.id ?? null
  if (initialSessionId) {
    if (routeSessionId.value !== initialSessionId) {
      await router.replace({ name: 'workspace', params: { sessionId: initialSessionId } })
    }
    await store.openSession(initialSessionId)
  }
  bootstrapped.value = true
}

async function handleCreateSession(): Promise<void> {
  const sessionId = await store.createAndOpenSession('New Session')
  if (routeSessionId.value !== sessionId) {
    await router.push({ name: 'workspace', params: { sessionId } })
  }
}

async function handleSelectSession(sessionId: string): Promise<void> {
  if (routeSessionId.value !== sessionId) {
    await router.push({ name: 'workspace', params: { sessionId } })
  }
}

async function handleConfirmation(
  decision: ConfirmationDecision,
  payload: { reason?: string; revisedCommand?: string; trustScope?: TrustScope },
): Promise<void> {
  await store.submitConfirmation(decision, payload)
}

onMounted(() => {
  void bootstrap()
})

watch(routeSessionId, (nextSessionId) => {
  if (!bootstrapped.value || !nextSessionId || nextSessionId === store.activeSessionId) {
    return
  }

  void store.openSession(nextSessionId)
})
</script>

<template>
  <div class="workspace">
    <!-- Left sidebar -->
    <SessionSidebar
      :sessions="store.sessions"
      :active-session-id="store.activeSessionId"
      @create="handleCreateSession"
      @select="handleSelectSession"
    />

    <!-- Main area -->
    <div class="workspace-main">
      <!-- Top header bar -->
      <header class="topbar">
        <div class="topbar-session">
          <h1 class="topbar-title">{{ store.activeSession?.title ?? 'No session' }}</h1>
          <StatusPill :value="store.activeSession?.status ?? store.connectionState" />
        </div>

        <div class="topbar-right">
          <!-- Audit counters -->
          <div class="audit-strip">
            <div class="audit-stat">
              <span class="audit-stat__val">{{ auditStats.confirmations }}</span>
              <span class="audit-stat__label">approvals</span>
            </div>
            <div class="audit-stat">
              <span class="audit-stat__val">{{ auditStats.executions }}</span>
              <span class="audit-stat__label">executions</span>
            </div>
            <div class="audit-stat">
              <span class="audit-stat__val">{{ auditStats.trustRules }}</span>
              <span class="audit-stat__label">trust rules</span>
            </div>
          </div>

          <!-- Model selector -->
          <select class="model-select" v-model="store.currentModel" title="Select model">
            <option v-for="opt in modelOptions" :key="opt.value" :value="opt.value">
              {{ opt.label }}
            </option>
          </select>

          <!-- New session -->
          <button class="btn-new" type="button" @click="handleCreateSession">+ New</button>
        </div>
      </header>

      <!-- Metadata row (cwd) -->
      <div v-if="store.activeSession" class="meta-bar">
        <span class="meta-cwd">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
            <path d="M1 3.5C1 2.67 1.67 2 2.5 2H5l1 1.5H9.5C10.33 3.5 11 4.17 11 5v4.5c0 .83-.67 1.5-1.5 1.5h-7C1.67 11 1 10.33 1 9.5V3.5z" stroke="currentColor" stroke-width="1.2" fill="none"/>
          </svg>
          {{ store.activeSession.working_directory }}
        </span>
      </div>

      <!-- Chat + Composer column -->
      <div class="chat-column">
        <ChatTimeline
          :messages="store.history?.messages ?? []"
          :streaming-text="store.streamingText"
        />
        <ComposerPanel
          :disabled="store.connectionState === 'connecting' || store.isSubmittingConfirmation"
          :status-text="statusText"
          @submit="store.sendUserMessage"
        />
      </div>
    </div>

    <!-- Error toast -->
    <Teleport to="body">
      <Transition name="toast">
        <div v-if="store.errorMessage" class="error-toast" role="alert">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
            <circle cx="7" cy="7" r="6" stroke="currentColor" stroke-width="1.2" />
            <path d="M7 4v3.5M7 9.5v.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
          </svg>
          <span>{{ store.errorMessage }}</span>
          <button type="button" class="toast-dismiss" @click="store.clearError">×</button>
        </div>
      </Transition>
    </Teleport>

    <!-- Confirmation drawer -->
    <ConfirmationDrawer
      :confirmation="store.pendingConfirmation"
      :busy="store.isSubmittingConfirmation"
      @decide="handleConfirmation"
    />
  </div>
</template>

<style scoped>
/* ── Full viewport shell ── */
.workspace {
  display: flex;
  height: 100%;
  overflow: hidden;
  background: var(--bg);
}

/* ── Main column ── */
.workspace-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-width: 0;
}

/* ── Top bar ── */
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 0 20px;
  height: 52px;
  min-height: 52px;
  border-bottom: 1px solid var(--border);
  background: var(--bg-overlay);
  flex-shrink: 0;
}

.topbar-session {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.topbar-title {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}

/* Audit strip */
.audit-strip {
  display: flex;
  gap: 1px;
  background: var(--border);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  overflow: hidden;
}

.audit-stat {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 4px 12px;
  background: var(--bg-panel);
  gap: 1px;
}

.audit-stat__val {
  font-size: 14px;
  font-weight: 700;
  color: var(--text);
  line-height: 1;
}

.audit-stat__label {
  font-size: 10px;
  color: var(--text-disabled);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

/* Model select */
.model-select {
  padding: 5px 8px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background: var(--bg-panel);
  color: var(--text-muted);
  font-size: 12px;
  cursor: pointer;
  transition: border-color 0.15s;
}

.model-select:focus {
  outline: none;
  border-color: var(--accent);
}

/* New session button */
.btn-new {
  padding: 5px 12px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background: transparent;
  color: var(--text-muted);
  font-size: 12px;
  font-weight: 600;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
}

.btn-new:hover {
  background: var(--bg-panel);
  border-color: var(--accent);
  color: var(--accent);
}

/* Meta bar (cwd) */
.meta-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 20px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg);
  flex-shrink: 0;
}

.meta-cwd {
  display: flex;
  align-items: center;
  gap: 5px;
  font-family: var(--mono);
  font-size: 11.5px;
  color: var(--text-disabled);
}

/* ── Chat column (scrollable chat + fixed composer) ── */
.chat-column {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* ── Error toast ── */
.error-toast {
  position: fixed;
  bottom: 24px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 16px;
  border-radius: var(--radius-lg);
  border: 1px solid rgba(248, 81, 73, 0.35);
  background: #1a0a0a;
  color: var(--danger);
  font-size: 13px;
  box-shadow: var(--shadow-lg);
  z-index: 60;
  max-width: 480px;
}

.toast-dismiss {
  background: none;
  border: none;
  color: var(--text-muted);
  font-size: 16px;
  line-height: 1;
  padding: 0 2px;
  margin-left: 4px;
  transition: color 0.15s;
}

.toast-dismiss:hover {
  color: var(--text);
}

.toast-enter-active,
.toast-leave-active {
  transition: opacity 0.2s, transform 0.2s;
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateX(-50%) translateY(12px);
}

/* ── Responsive ── */
@media (max-width: 768px) {
  .workspace {
    flex-direction: column;
  }

  .audit-strip {
    display: none;
  }
}
</style>
