import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { apiBaseUrl, createSession, fetchSessionHistory, fetchSessions } from '../api/http'
import type {
  ConfirmationDecision,
  MessageRead,
  ServerEvent,
  SessionHistoryRead,
  SessionRead,
  TrustScope,
} from '../api/types'

type ConnectionState = 'idle' | 'connecting' | 'connected' | 'disconnected'

function upsertById<T extends { id: string }>(items: T[], nextItem: T): T[] {
  const index = items.findIndex((item) => item.id === nextItem.id)
  if (index === -1) {
    return [...items, nextItem]
  }

  const next = items.slice()
  next[index] = nextItem
  return next
}

function sortSessions(items: SessionRead[]): SessionRead[] {
  return [...items].sort((left, right) => right.updated_at.localeCompare(left.updated_at))
}

function toWebSocketUrl(sessionId: string): string {
  const url = new URL(apiBaseUrl)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  url.pathname = `/ws/sessions/${sessionId}`
  url.search = ''
  return url.toString()
}

function createDraftMessage(sessionId: string, content: string): MessageRead {
  const now = new Date().toISOString()
  return {
    id: `draft-${crypto.randomUUID()}`,
    session_id: sessionId,
    sequence: Number.MAX_SAFE_INTEGER,
    role: 'user',
    kind: 'user',
    content,
    tool_name: null,
    tool_call_id: null,
    metadata_json: { optimistic: true },
    created_at: now,
  }
}

export const useAgentStore = defineStore('agent', () => {
  const sessions = ref<SessionRead[]>([])
  const history = ref<SessionHistoryRead | null>(null)
  const activeSessionId = ref<string | null>(null)
  const connectionState = ref<ConnectionState>('idle')
  const streamingText = ref('')
  const errorMessage = ref<string | null>(null)
  const isLoadingHistory = ref(false)
  const isSubmittingConfirmation = ref(false)
  const currentModel = ref('deepseek-chat')

  let socket: WebSocket | null = null
  let reconnectHandle: number | null = null

  const activeSession = computed(() => history.value?.session ?? null)
  const pendingConfirmation = computed(() => history.value?.pending_confirmation ?? null)

  function clearReconnect(): void {
    if (reconnectHandle !== null) {
      window.clearTimeout(reconnectHandle)
      reconnectHandle = null
    }
  }

  function disconnectSocket(): void {
    clearReconnect()
    if (!socket) {
      return
    }

    const current = socket
    socket = null
    current.onclose = null
    current.close()
    connectionState.value = 'idle'
  }

  function updateSessionRecord(session: SessionRead): void {
    sessions.value = sortSessions(upsertById(sessions.value, session))
    if (history.value?.session.id === session.id) {
      history.value = {
        ...history.value,
        session,
      }
    }
  }

  function applyHistory(nextHistory: SessionHistoryRead): void {
    history.value = nextHistory
    activeSessionId.value = nextHistory.session.id
    currentModel.value = nextHistory.session.model
    updateSessionRecord(nextHistory.session)
    streamingText.value = ''
  }

  function scheduleReconnect(sessionId: string): void {
    clearReconnect()
    reconnectHandle = window.setTimeout(() => {
      void connectSocket(sessionId, true)
    }, 1500)
  }

  async function waitForSocketOpen(): Promise<void> {
    if (!socket) {
      throw new Error('WebSocket is not connected.')
    }
    if (socket.readyState === WebSocket.OPEN) {
      return
    }

    await new Promise<void>((resolve, reject) => {
      if (!socket) {
        reject(new Error('WebSocket is not connected.'))
        return
      }

      const activeSocket = socket
      const cleanup = () => {
        activeSocket.removeEventListener('open', handleOpen)
        activeSocket.removeEventListener('error', handleError)
      }

      const handleOpen = () => {
        cleanup()
        resolve()
      }

      const handleError = () => {
        cleanup()
        reject(new Error('WebSocket connection failed.'))
      }

      activeSocket.addEventListener('open', handleOpen)
      activeSocket.addEventListener('error', handleError, { once: true })
    })
  }

  async function connectSocket(sessionId: string, isReconnect = false): Promise<void> {
    if (socket && activeSessionId.value === sessionId && socket.readyState <= WebSocket.OPEN) {
      return
    }

    disconnectSocket()
    activeSessionId.value = sessionId
    connectionState.value = 'connecting'

    const nextSocket = new WebSocket(toWebSocketUrl(sessionId))
    socket = nextSocket

    nextSocket.onopen = () => {
      connectionState.value = 'connected'
      clearReconnect()
    }

    nextSocket.onmessage = (event) => {
      const payload = JSON.parse(String(event.data)) as ServerEvent
      handleSocketEvent(payload)
    }

    nextSocket.onerror = () => {
      errorMessage.value = 'WebSocket connection failed.'
    }

    nextSocket.onclose = () => {
      if (socket === nextSocket) {
        socket = null
        connectionState.value = 'disconnected'
        if (isReconnect || activeSessionId.value === sessionId) {
          scheduleReconnect(sessionId)
        }
      }
    }
  }

  function handleSocketEvent(event: ServerEvent): void {
    switch (event.type) {
      case 'session_snapshot':
        updateSessionRecord(event.session)
        if (history.value?.session.id === event.session.id) {
          history.value = {
            ...history.value,
            session: event.session,
          }
        }
        return
      case 'history_snapshot':
        applyHistory(event.history)
        return
      case 'assistant_delta':
        streamingText.value += event.delta
        return
      case 'assistant_message':
        streamingText.value = ''
        if (history.value) {
          history.value = {
            ...history.value,
            messages: upsertById(history.value.messages, event.message),
          }
        }
        return
      case 'confirmation_requested':
        if (history.value) {
          history.value = {
            ...history.value,
            confirmation_requests: upsertById(history.value.confirmation_requests, event.confirmation),
            pending_confirmation: event.confirmation,
          }
        }
        return
      case 'confirmation_resolved':
        isSubmittingConfirmation.value = false
        if (history.value) {
          history.value = {
            ...history.value,
            confirmation_requests: upsertById(history.value.confirmation_requests, event.confirmation),
            pending_confirmation:
              history.value.pending_confirmation?.id === event.confirmation.id
                ? null
                : history.value.pending_confirmation,
          }
        }
        return
      case 'tool_result':
        streamingText.value = ''
        if (history.value) {
          history.value = {
            ...history.value,
            messages: upsertById(history.value.messages, event.message),
            command_executions: event.execution
              ? upsertById(history.value.command_executions, event.execution)
              : history.value.command_executions,
          }
        }
        return
      case 'error':
        isSubmittingConfirmation.value = false
        errorMessage.value = event.message
        return
      default:
        return
    }
  }

  async function loadSessions(): Promise<void> {
    const response = await fetchSessions()
    sessions.value = sortSessions(response.items)
  }

  async function openSession(sessionId: string): Promise<void> {
    isLoadingHistory.value = true
    errorMessage.value = null
    try {
      const nextHistory = await fetchSessionHistory(sessionId)
      applyHistory(nextHistory)
      await connectSocket(sessionId)
    } finally {
      isLoadingHistory.value = false
    }
  }

  async function createAndOpenSession(title?: string): Promise<string> {
    const created = await createSession({
      title: title ?? 'New Session',
      model: currentModel.value,
    })
    updateSessionRecord(created)
    await openSession(created.id)
    return created.id
  }

  async function sendUserMessage(content: string): Promise<void> {
    const trimmed = content.trim()
    if (!trimmed) {
      return
    }

    errorMessage.value = null
    let sessionId = activeSessionId.value
    if (!sessionId) {
      sessionId = await createAndOpenSession()
    }

    if (history.value?.session.id === sessionId) {
      history.value = {
        ...history.value,
        messages: [...history.value.messages, createDraftMessage(sessionId, trimmed)],
      }
    }

    await connectSocket(sessionId)
    await waitForSocketOpen()
    streamingText.value = ''
    socket?.send(
      JSON.stringify({
        type: 'user_message',
        content: trimmed,
        model: currentModel.value,
      }),
    )
  }

  async function submitConfirmation(
    decision: ConfirmationDecision,
    payload: { reason?: string; revisedCommand?: string; trustScope?: TrustScope },
  ): Promise<void> {
    if (!pendingConfirmation.value) {
      return
    }

    await waitForSocketOpen()
    isSubmittingConfirmation.value = true
    socket?.send(
      JSON.stringify({
        type: 'confirmation_decision',
        confirmationId: pendingConfirmation.value.id,
        decision,
        reason: payload.reason,
        revisedCommand: payload.revisedCommand,
        trustScope: payload.trustScope ?? 'none',
      }),
    )
  }

  function clearError(): void {
    errorMessage.value = null
  }

  return {
    sessions,
    history,
    activeSessionId,
    activeSession,
    pendingConfirmation,
    connectionState,
    streamingText,
    errorMessage,
    isLoadingHistory,
    isSubmittingConfirmation,
    currentModel,
    loadSessions,
    openSession,
    createAndOpenSession,
    sendUserMessage,
    submitConfirmation,
    clearError,
    disconnectSocket,
  }
})
