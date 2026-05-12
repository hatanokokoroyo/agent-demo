<script setup lang="ts">
import { ref } from 'vue'

const props = defineProps<{
  disabled: boolean
  statusText: string
}>()

const emit = defineEmits<{
  submit: [content: string]
}>()

const draft = ref('')

function send(): void {
  const value = draft.value.trim()
  if (!value) {
    return
  }

  emit('submit', value)
  draft.value = ''
}

function handleKeydown(event: KeyboardEvent): void {
  if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
    event.preventDefault()
    send()
  }
}
</script>

<template>
  <div class="composer">
    <div class="composer-inner" :class="{ 'composer-inner--disabled': disabled }">
      <textarea
        v-model="draft"
        class="composer-input"
        :disabled="disabled"
        placeholder="Send a message to the agent…"
        rows="3"
        @keydown="handleKeydown"
      />
      <div class="composer-footer">
        <span class="composer-status">{{ statusText }}</span>
        <div class="composer-actions">
          <span class="composer-hint">⌘↵ to send</span>
          <button
            type="button"
            class="btn-send"
            :disabled="disabled || !draft.trim()"
            @click="send"
          >
            <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
              <path d="M1 7h12M8 2l5 5-5 5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            Send
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.composer {
  padding: 0 16px 16px;
  flex-shrink: 0;
}

.composer-inner {
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  transition: border-color 0.15s;
  overflow: hidden;
}

.composer-inner:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.composer-inner--disabled {
  opacity: 0.6;
}

.composer-input {
  width: 100%;
  resize: none;
  border: none;
  outline: none;
  background: transparent;
  color: var(--text);
  padding: 12px 14px;
  font-size: 14px;
  line-height: 1.6;
  min-height: 80px;
}

.composer-input::placeholder {
  color: var(--text-disabled);
}

.composer-input:disabled {
  cursor: not-allowed;
}

.composer-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  border-top: 1px solid var(--border-subtle);
  gap: 8px;
}

.composer-status {
  font-size: 12px;
  color: var(--text-disabled);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.composer-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.composer-hint {
  font-size: 11px;
  color: var(--text-disabled);
}

.btn-send {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: var(--radius-md);
  border: 1px solid var(--accent);
  background: var(--accent);
  color: #fff;
  font-size: 13px;
  font-weight: 600;
  transition: background 0.15s, border-color 0.15s;
}

.btn-send:hover:not(:disabled) {
  background: var(--accent-hover);
  border-color: var(--accent-hover);
}

.btn-send:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
</style>
