<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

import type { MessageRead } from '../api/types'

const props = defineProps<{
  messages: MessageRead[]
  streamingText: string
}>()

function extractCommand(message: MessageRead): string | null {
  const argumentsPayload = message.metadata_json.arguments
  if (argumentsPayload && typeof argumentsPayload === 'object' && 'command' in argumentsPayload) {
    const command = (argumentsPayload as Record<string, unknown>).command
    return typeof command === 'string' ? command : null
  }

  return null
}

function parseToolResult(message: MessageRead): Record<string, unknown> | null {
  if (message.kind !== 'tool_result' || !message.content) {
    return null
  }

  try {
    return JSON.parse(message.content) as Record<string, unknown>
  } catch {
    return null
  }
}

const hasMessages = computed(() => props.messages.length > 0 || props.streamingText.length > 0)

// Auto-scroll to bottom when messages change
const timelineEl = ref<HTMLElement | null>(null)
watch(
  () => [props.messages.length, props.streamingText],
  async () => {
    await nextTick()
    if (timelineEl.value) {
      timelineEl.value.scrollTop = timelineEl.value.scrollHeight
    }
  },
)
</script>

<template>
  <div class="timeline" ref="timelineEl">
    <div v-if="!hasMessages" class="timeline-empty">
      <div class="empty-icon">
        <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden="true">
          <rect x="4" y="6" width="24" height="3" rx="1.5" fill="currentColor" opacity=".3" />
          <rect x="4" y="13" width="18" height="3" rx="1.5" fill="currentColor" opacity=".2" />
          <rect x="4" y="20" width="21" height="3" rx="1.5" fill="currentColor" opacity=".15" />
        </svg>
      </div>
      <p class="empty-title">Ready for instructions</p>
      <p class="empty-hint">Ask the agent to inspect files, explain a failure, or propose a shell command. Every tool call pauses for your approval.</p>
    </div>

    <template v-for="message in messages" :key="message.id">
      <!-- User message -->
      <div v-if="message.role === 'user'" class="row row-user">
        <div class="bubble bubble-user">
          <p class="bubble-text">{{ message.content }}</p>
        </div>
      </div>

      <!-- Assistant text -->
      <div v-else-if="message.kind === 'assistant'" class="row row-assistant">
        <div class="avatar">A</div>
        <div class="bubble bubble-assistant">
          <p class="bubble-text">{{ message.content }}</p>
        </div>
      </div>

      <!-- Tool call -->
      <div v-else-if="message.kind === 'tool_call'" class="row row-tool">
        <div class="tool-block">
          <div class="tool-block__header">
            <span class="tool-badge">tool call</span>
            <span class="tool-name">{{ message.tool_name }}</span>
          </div>
          <pre class="tool-block__code">{{ extractCommand(message) ?? message.content }}</pre>
        </div>
      </div>

      <!-- Tool result -->
      <div v-else-if="message.kind === 'tool_result'" class="row row-tool">
        <div class="tool-block" :class="{ 'tool-block--error': parseToolResult(message)?.status === 'error' }">
          <div class="tool-block__header">
            <span class="tool-badge tool-badge--result">result</span>
            <span class="tool-result-status" :class="`status-${parseToolResult(message)?.status}`">
              {{ parseToolResult(message)?.status ?? 'output' }}
            </span>
            <span v-if="parseToolResult(message)?.command" class="tool-result-cmd">
              {{ parseToolResult(message)?.command }}
            </span>
          </div>
          <template v-if="parseToolResult(message)">
            <pre v-if="parseToolResult(message)?.stdout" class="tool-block__code">{{ parseToolResult(message)?.stdout }}</pre>
            <pre v-if="parseToolResult(message)?.stderr" class="tool-block__code tool-block__stderr">{{ parseToolResult(message)?.stderr }}</pre>
          </template>
          <pre v-else class="tool-block__code">{{ message.content }}</pre>
        </div>
      </div>

      <!-- Fallback -->
      <div v-else class="row row-assistant">
        <div class="avatar">A</div>
        <div class="bubble bubble-assistant">
          <pre class="bubble-text">{{ message.content }}</pre>
        </div>
      </div>
    </template>

    <!-- Streaming indicator -->
    <div v-if="streamingText" class="row row-assistant">
      <div class="avatar avatar--pulse">A</div>
      <div class="bubble bubble-assistant bubble-streaming">
        <p class="bubble-text">{{ streamingText }}<span class="cursor" /></p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.timeline {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* Empty state */
.timeline-empty {
  margin: auto;
  max-width: 360px;
  text-align: center;
  color: var(--text-disabled);
  padding: 40px 0;
}

.empty-icon {
  color: var(--text-disabled);
  margin-bottom: 16px;
}

.empty-title {
  margin: 0 0 8px;
  font-size: 15px;
  font-weight: 600;
  color: var(--text-muted);
}

.empty-hint {
  margin: 0;
  font-size: 13px;
  line-height: 1.7;
  color: var(--text-disabled);
}

/* Message rows */
.row {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}

.row-user {
  justify-content: flex-end;
}

.row-tool {
  justify-content: flex-start;
}

/* Avatar */
.avatar {
  width: 28px;
  height: 28px;
  min-width: 28px;
  border-radius: var(--radius-sm);
  background: var(--accent-soft);
  border: 1px solid rgba(47, 129, 247, 0.3);
  color: var(--accent);
  font-size: 12px;
  font-weight: 700;
  display: grid;
  place-items: center;
  user-select: none;
}

.avatar--pulse {
  animation: pulse 1.2s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

/* Bubbles */
.bubble {
  max-width: 680px;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border);
  padding: 10px 14px;
}

.bubble-user {
  background: #1c2d4a;
  border-color: rgba(47, 129, 247, 0.25);
  border-bottom-right-radius: var(--radius-sm);
}

.bubble-assistant {
  background: var(--bg-panel);
  border-bottom-left-radius: var(--radius-sm);
}

.bubble-streaming {
  border-color: rgba(47, 129, 247, 0.3);
}

.bubble-text {
  margin: 0;
  font-size: 14px;
  line-height: 1.65;
  white-space: pre-wrap;
  color: var(--text);
}

/* Streaming cursor */
.cursor {
  display: inline-block;
  width: 2px;
  height: 1em;
  background: var(--accent);
  margin-left: 2px;
  vertical-align: text-bottom;
  animation: blink 0.9s step-end infinite;
}

@keyframes blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0; }
}

/* Tool blocks */
.tool-block {
  width: min(100%, 680px);
  border-radius: var(--radius-lg);
  border: 1px solid var(--border);
  background: #0d1117;
  overflow: hidden;
}

.tool-block--error {
  border-color: rgba(248, 81, 73, 0.3);
}

.tool-block__header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 12px;
  background: var(--bg-panel);
  border-bottom: 1px solid var(--border);
  font-size: 12px;
}

.tool-badge {
  padding: 1px 6px;
  border-radius: var(--radius-sm);
  background: var(--accent-soft);
  border: 1px solid rgba(47, 129, 247, 0.3);
  color: var(--accent);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.tool-badge--result {
  background: var(--success-soft);
  border-color: rgba(63, 185, 80, 0.3);
  color: var(--success);
}

.tool-name {
  font-family: var(--mono);
  color: var(--text);
  font-weight: 600;
}

.tool-result-status {
  font-family: var(--mono);
  font-weight: 600;
}

.status-success { color: var(--success); }
.status-error { color: var(--danger); }

.tool-result-cmd {
  font-family: var(--mono);
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tool-block__code {
  padding: 10px 14px;
  font-family: var(--mono);
  font-size: 12.5px;
  line-height: 1.6;
  color: #adbac7;
  max-height: 320px;
  overflow-y: auto;
}

.tool-block__stderr {
  color: var(--danger);
  border-top: 1px solid rgba(248, 81, 73, 0.2);
}
</style>
