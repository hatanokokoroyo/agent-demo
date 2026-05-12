export interface SessionRead {
  id: string
  title: string
  model: string
  status: string
  working_directory: string
  environment_json: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface SessionListResponse {
  items: SessionRead[]
}

export interface SessionCreateRequest {
  title?: string | null
  model?: string
  working_directory?: string | null
  environment_json?: Record<string, unknown>
}

export interface MessageRead {
  id: string
  session_id: string
  sequence: number
  role: string
  kind: string
  content: string | null
  tool_name?: string | null
  tool_call_id?: string | null
  metadata_json: Record<string, unknown>
  created_at: string
}

export interface ConfirmationRequestRead {
  id: string
  session_id: string
  message_id?: string | null
  tool_call_id?: string | null
  tool_name: string
  proposed_command?: string | null
  proposed_args_json: Record<string, unknown>
  risk_category: string
  status: string
  decision?: string | null
  decision_reason?: string | null
  revised_command?: string | null
  approval_basis?: string | null
  created_at: string
  resolved_at?: string | null
}

export interface CommandExecutionRead {
  id: string
  confirmation_request_id?: string | null
  session_id: string
  command: string
  cwd_before: string
  cwd_after: string
  stdout: string
  stderr: string
  exit_code?: number | null
  timed_out: boolean
  truncated: boolean
  duration_ms: number
  created_at: string
}

export interface TrustRuleRead {
  id: string
  session_id: string
  scope: string
  risk_category?: string | null
  tool_name?: string | null
  created_at: string
}

export interface SessionHistoryRead {
  session: SessionRead
  messages: MessageRead[]
  confirmation_requests: ConfirmationRequestRead[]
  command_executions: CommandExecutionRead[]
  trust_rules: TrustRuleRead[]
  pending_confirmation?: ConfirmationRequestRead | null
}

export type TrustScope = 'none' | 'session' | 'category'
export type ConfirmationDecision = 'approve' | 'reject' | 'revise'

export type ServerEvent =
  | { type: 'session_snapshot'; session: SessionRead }
  | { type: 'history_snapshot'; history: SessionHistoryRead }
  | { type: 'assistant_delta'; delta: string }
  | { type: 'assistant_message'; message: MessageRead }
  | { type: 'assistant_stream_paused'; confirmation_id: string; tool_call_id: string }
  | {
      type: 'tool_call_detected'
      tool_call_id: string
      tool_name: string
      arguments: Record<string, unknown>
      command?: string | null
    }
  | { type: 'confirmation_requested'; confirmation: ConfirmationRequestRead }
  | { type: 'confirmation_resolved'; confirmation: ConfirmationRequestRead }
  | { type: 'tool_result'; message: MessageRead; execution?: CommandExecutionRead | null }
  | { type: 'error'; message: string }
  | { type: 'pong' }
