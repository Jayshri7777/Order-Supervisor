const BASE = '/api'

export type Supervisor = {
  id: string
  name: string
  base_instruction: string
  available_actions: string[]
  wake_up_interval_minutes: string
  wake_aggressiveness: string
  model: string
  created_at: string
}

export type Activity = {
  id: string
  run_id: string
  activity_type: string
  action_name: string | null
  content: Record<string, any>
  created_at: string
}

export type Run = {
  id: string
  supervisor_id: string
  order_id: string
  order_context: Record<string, any>
  status: string
  temporal_workflow_id: string | null
  memory_summary: string
  next_wakeup_at: string | null
  extra_instructions: string[]
  final_summary: string | null
  final_actions: string[] | null
  final_learnings: string | null
  final_feedback: string | null
  created_at: string
  updated_at: string
  completed_at: string | null
  activities: Activity[]
}

async function api<T>(path: string, opts?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'API error')
  }
  return res.json()
}

export const supervisorsApi = {
  list: () => api<Supervisor[]>('/supervisors'),
  get: (id: string) => api<Supervisor>(`/supervisors/${id}`),
  create: (data: Partial<Supervisor>) =>
    api<Supervisor>('/supervisors', { method: 'POST', body: JSON.stringify(data) }),
  templates: () => api<Supervisor[]>('/supervisors/templates'),
}

export const runsApi = {
  list: () => api<Run[]>('/runs'),
  get: (id: string) => api<Run>(`/runs/${id}`),
  create: (data: { supervisor_id: string; order_id: string; order_context: Record<string, any> }) =>
    api<Run>('/runs', { method: 'POST', body: JSON.stringify(data) }),
  injectEvent: (id: string, event_type: string, payload: Record<string, any> = {}) =>
    api(`/runs/${id}/events`, { method: 'POST', body: JSON.stringify({ event_type, payload }) }),
  addInstruction: (id: string, instruction: string) =>
    api(`/runs/${id}/instructions`, { method: 'POST', body: JSON.stringify({ instruction }) }),
  interrupt: (id: string, reason = 'manual') =>
    api(`/runs/${id}/interrupt`, { method: 'POST', body: JSON.stringify({ reason }) }),
  resume: (id: string) =>
    api(`/runs/${id}/resume`, { method: 'POST', body: JSON.stringify({}) }),
  terminate: (id: string, reason = 'manual_termination') =>
    api(`/runs/${id}/terminate`, { method: 'POST', body: JSON.stringify({ reason }) }),
  workflowState: (id: string) =>
    api<{ state: Record<string, any>; temporal_status: string }>(`/runs/${id}/workflow-state`),
}
