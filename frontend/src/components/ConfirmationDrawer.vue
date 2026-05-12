<script setup lang="ts">
import { ref, watch } from 'vue'

import type { ConfirmationDecision, ConfirmationRequestRead, TrustScope } from '../api/types'

const props = defineProps<{
  confirmation: ConfirmationRequestRead | null
  busy: boolean
}>()

const emit = defineEmits<{
  decide: [
    decision: ConfirmationDecision,
    payload: { reason?: string; revisedCommand?: string; trustScope?: TrustScope },
  ]
}>()

const reason = ref('')
const revisedCommand = ref('')
const trustScope = ref<TrustScope>('none')

watch(
  () => props.confirmation?.id,
  (nextId) => {
    if (!nextId) {
      return
    }
    reason.value = ''
    revisedCommand.value = props.confirmation?.proposed_command ?? ''
    trustScope.value = 'none'
  },
)

function submit(decision: ConfirmationDecision): void {
  emit('decide', decision, {
    reason: reason.value || undefined,
    revisedCommand: decision === 'revise' ? revisedCommand.value : undefined,
    trustScope: decision === 'approve' ? trustScope.value : 'none',
  })
}

const riskClass = (risk: string) => {
  if (risk === 'high' || risk === 'critical') return 'risk-high'
  if (risk === 'medium') return 'risk-medium'
  return 'risk-low'
}
</script>

<template>
  <Teleport to="body">
    <Transition name="drawer">
      <div v-if="confirmation" class="drawer-backdrop" role="dialog" aria-modal="true">
        <div class="drawer-panel">
          <!-- Header -->
          <div class="drawer-header">
            <div class="drawer-header__left">
              <span class="drawer-eyebrow">Approval Required</span>
              <h3 class="drawer-title">
                <span class="drawer-tool-icon">⚙</span>
                {{ confirmation.tool_name }}
              </h3>
            </div>
            <span class="risk-badge" :class="riskClass(confirmation.risk_category)">
              {{ confirmation.risk_category }}
            </span>
          </div>

          <!-- Proposed command -->
          <div class="drawer-section">
            <div class="section-label">Proposed command</div>
            <div class="code-block">
              <pre>{{ confirmation.proposed_command }}</pre>
            </div>
          </div>

          <!-- Fields -->
          <div class="drawer-fields">
            <label class="field">
              <span class="field-label">Reason / rejection note</span>
              <textarea
                v-model="reason"
                rows="2"
                placeholder="Optional note for the agent…"
              />
            </label>
            <label class="field">
              <span class="field-label">Revised command (for revise action)</span>
              <textarea
                v-model="revisedCommand"
                rows="2"
                placeholder="Provide a safer alternative command…"
              />
            </label>
          </div>

          <!-- Trust rule -->
          <label class="field field-trust">
            <span class="field-label">Trust rule</span>
            <select v-model="trustScope">
              <option value="none">Ask every time</option>
              <option value="category">Trust this category for the session</option>
              <option value="session">Always trust this session</option>
            </select>
          </label>

          <!-- Actions -->
          <div class="drawer-actions">
            <button
              type="button"
              class="btn btn-reject"
              :disabled="busy"
              @click="submit('reject')"
            >
              Reject
            </button>
            <button
              type="button"
              class="btn btn-revise"
              :disabled="busy || !revisedCommand.trim()"
              @click="submit('revise')"
            >
              Revise
            </button>
            <button
              type="button"
              class="btn btn-approve"
              :disabled="busy"
              @click="submit('approve')"
            >
              <span v-if="busy">Running…</span>
              <span v-else>Approve &amp; Run</span>
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.drawer-backdrop {
  position: fixed;
  inset: 0;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  padding: 16px;
  background: rgba(1, 4, 9, 0.72);
  backdrop-filter: blur(4px);
  z-index: 50;
}

.drawer-panel {
  width: min(100%, 860px);
  background: var(--bg-overlay);
  border: 1px solid var(--border);
  border-radius: var(--radius-xl) var(--radius-xl) var(--radius-lg) var(--radius-lg);
  box-shadow: var(--shadow-lg);
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 18px 20px 20px;
}

/* Transitions */
.drawer-enter-active,
.drawer-leave-active {
  transition: opacity 0.2s ease, transform 0.25s ease;
}

.drawer-enter-from,
.drawer-leave-to {
  opacity: 0;
  transform: translateY(24px);
}

/* Header */
.drawer-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}

.drawer-header__left {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.drawer-eyebrow {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--warning);
}

.drawer-title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--text);
  display: flex;
  align-items: center;
  gap: 6px;
}

.drawer-tool-icon {
  font-size: 14px;
  opacity: 0.7;
}

/* Risk badge */
.risk-badge {
  padding: 3px 10px;
  border-radius: var(--radius-sm);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.risk-low {
  background: var(--success-soft);
  border: 1px solid rgba(63, 185, 80, 0.3);
  color: var(--success);
}

.risk-medium {
  background: var(--warning-soft);
  border: 1px solid rgba(210, 153, 34, 0.3);
  color: var(--warning);
}

.risk-high {
  background: var(--danger-soft);
  border: 1px solid rgba(248, 81, 73, 0.3);
  color: var(--danger);
}

/* Section label */
.section-label {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--text-disabled);
  margin-bottom: 6px;
}

/* Code block */
.code-block {
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  background: #010409;
  padding: 10px 14px;
}

.code-block pre {
  font-family: var(--mono);
  font-size: 13px;
  line-height: 1.6;
  color: #adbac7;
  max-height: 160px;
  overflow-y: auto;
}

/* Fields */
.drawer-fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.field-label {
  font-size: 12px;
  font-weight: 500;
  color: var(--text-muted);
}

.field textarea,
.field select,
.field-trust select {
  font: inherit;
  font-size: 13px;
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: 8px 10px;
  background: var(--bg-input);
  color: var(--text);
  resize: none;
  transition: border-color 0.15s;
}

.field textarea:focus,
.field select:focus,
.field-trust select:focus {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.field-trust {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

/* Actions */
.drawer-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
  flex-wrap: wrap;
  padding-top: 4px;
  border-top: 1px solid var(--border-subtle);
}

.btn {
  padding: 7px 16px;
  border-radius: var(--radius-md);
  border: 1px solid transparent;
  font-size: 13px;
  font-weight: 600;
  transition: background 0.15s, border-color 0.15s, opacity 0.15s;
}

.btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.btn-reject {
  background: var(--danger-soft);
  border-color: rgba(248, 81, 73, 0.3);
  color: var(--danger);
}

.btn-reject:hover:not(:disabled) {
  background: rgba(248, 81, 73, 0.2);
}

.btn-revise {
  background: var(--bg-panel);
  border-color: var(--border);
  color: var(--text-muted);
}

.btn-revise:hover:not(:disabled) {
  border-color: var(--text-muted);
  color: var(--text);
}

.btn-approve {
  background: var(--success);
  border-color: var(--success);
  color: #040d06;
}

.btn-approve:hover:not(:disabled) {
  background: #45c254;
}

@media (max-width: 600px) {
  .drawer-fields {
    grid-template-columns: 1fr;
  }

  .drawer-actions {
    justify-content: stretch;
  }

  .btn {
    flex: 1;
    text-align: center;
  }
}
</style>
