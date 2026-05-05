'use client'
import { useEffect, useState, useCallback } from 'react'
import { useParams } from 'next/navigation'
import { runsApi, type Run, type Activity } from '@/lib/api'
import { formatDistanceToNow, format } from 'date-fns'
import {
  Activity as ActivityIcon, Moon, Play, Square, Pause, RotateCcw,
  Send, MessageSquare, Zap, Brain, Clock, CheckCircle, AlertTriangle,
  ChevronDown, ChevronRight, Info, FileText
} from 'lucide-react'

const EVENT_TYPES = [
  'order_created', 'payment_confirmed', 'payment_failed',
  'shipment_created', 'shipment_delayed', 'delivered',
  'refund_requested', 'customer_message_received', 'no_update_for_n_hours',
]

function StatusBadge({ status }: { status: string }) {
  return (
    <span className="flex items-center gap-2 px-3 py-1.5 bg-panel border border-border rounded-lg">
      <span className={`status-dot status-${status}`} />
      <span className="font-mono text-sm capitalize text-text">{status}</span>
    </span>
  )
}

function ActivityIcon2({ type, action }: { type: string; action?: string | null }) {
  if (type === 'agent_action') return <Zap size={14} className="text-success" />
  if (type === 'agent_reasoning') return <Brain size={14} className="text-purple-400" />
  if (type === 'wake_decision') return <Play size={14} className="text-warning" />
  if (type === 'sleep_decision') return <Moon size={14} className="text-blue-400" />
  if (type === 'instruction') return <MessageSquare size={14} className="text-pink-400" />
  if (type === 'final_output') return <CheckCircle size={14} className="text-yellow-400" />
  return <ActivityIcon size={14} className="text-accent" />
}

function ActivityCard({ activity }: { activity: Activity }) {
  const [expanded, setExpanded] = useState(false)
  const c = activity.content

  const title = () => {
    if (activity.activity_type === 'event') return `Event: ${c.event_type || c.message}`
    if (activity.activity_type === 'agent_action') return `Action: ${activity.action_name}`
    if (activity.activity_type === 'agent_reasoning') return `Agent Reasoning (trigger: ${c.trigger})`
    if (activity.activity_type === 'wake_decision') return `Wake Decision: ${c.should_wake ? '⬆ Wake agent' : '⬇ Stay asleep'}`
    if (activity.activity_type === 'sleep_decision') return `Sleep: ${c.message}`
    if (activity.activity_type === 'instruction') return `Instruction Added`
    if (activity.activity_type === 'final_output') return `Final Summary`
    return activity.activity_type
  }

  const preview = () => {
    if (c.message) return c.message
    if (c.reasoning) return c.reasoning.slice(0, 120) + '...'
    if (c.note) return c.note
    if (c.summary) return c.summary
    if (c.instruction) return c.instruction
    return null
  }

  return (
    <div className={`activity-${activity.activity_type} bg-surface/50 rounded-r-lg pl-3 pr-3 py-2.5 mb-2 cursor-pointer hover:bg-surface transition-colors`}
      onClick={() => setExpanded(!expanded)}>
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2 flex-1 min-w-0">
          <ActivityIcon2 type={activity.activity_type} action={activity.action_name} />
          <span className="font-mono text-xs text-text truncate">{title()}</span>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span className="font-mono text-xs text-muted">
            {format(new Date(activity.created_at), 'HH:mm:ss')}
          </span>
          {expanded ? <ChevronDown size={12} className="text-muted" /> : <ChevronRight size={12} className="text-muted" />}
        </div>
      </div>
      {!expanded && preview() && (
        <p className="font-mono text-xs text-muted mt-1 ml-5 truncate">{preview()}</p>
      )}
      {expanded && (
        <div className="mt-2 ml-5">
          <pre className="text-xs font-mono text-text-dim bg-surface rounded p-2 overflow-x-auto whitespace-pre-wrap">
            {JSON.stringify(activity.content, null, 2)}
          </pre>
        </div>
      )}
    </div>
  )
}

export default function RunDetailPage() {
  const { id } = useParams<{ id: string }>()
  const [run, setRun] = useState<Run | null>(null)
  const [loading, setLoading] = useState(true)
  const [eventType, setEventType] = useState(EVENT_TYPES[0])
  const [eventPayload, setEventPayload] = useState('{}')
  const [instruction, setInstruction] = useState('')
  const [sendingEvent, setSendingEvent] = useState(false)
  const [sendingInstruction, setSendingInstruction] = useState(false)
  const [actTab, setActTab] = useState<'timeline' | 'memory' | 'final'>('timeline')
  const [actionWorking, setActionWorking] = useState(false)
  const [wfState, setWfState] = useState<any>(null)

  const load = useCallback(async () => {
    try {
      const r = await runsApi.get(id)
      setRun(r)
    } catch { }
    setLoading(false)
  }, [id])

  useEffect(() => {
    load()
    const t = setInterval(load, 4000)
    return () => clearInterval(t)
  }, [load])

  const handleSendEvent = async () => {
    if (!run) return
    setSendingEvent(true)
    try {
      let payload = {}
      try { payload = JSON.parse(eventPayload) } catch { }
      await runsApi.injectEvent(run.id, eventType, payload)
      setTimeout(load, 1000)
    } catch (e: any) { alert(e.message) }
    setSendingEvent(false)
  }

  const handleAddInstruction = async () => {
    if (!run || !instruction.trim()) return
    setSendingInstruction(true)
    try {
      await runsApi.addInstruction(run.id, instruction)
      setInstruction('')
      setTimeout(load, 1000)
    } catch (e: any) { alert(e.message) }
    setSendingInstruction(false)
  }

  const handleAction = async (action: 'interrupt' | 'resume' | 'terminate') => {
    if (!run) return
    setActionWorking(true)
    try {
      if (action === 'interrupt') await runsApi.interrupt(run.id, 'manual_pause')
      else if (action === 'resume') await runsApi.resume(run.id)
      else await runsApi.terminate(run.id, 'manual_termination')
      setTimeout(load, 1000)
    } catch (e: any) { alert(e.message) }
    setActionWorking(false)
  }

  if (loading) return <p className="text-muted text-sm font-mono">Loading...</p>
  if (!run) return <p className="text-danger text-sm font-mono">Run not found</p>

  const isLive = ['active', 'sleeping', 'interrupted'].includes(run.status)
  const activities = run.activities || []
  const agentActions = activities.filter(a => a.activity_type === 'agent_action')
  const events = activities.filter(a => a.activity_type === 'event')

  return (
    <div className="space-y-4 animate-fade-in">
      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-mono font-semibold text-text">
            Order #{run.order_id}
          </h1>
          <p className="text-muted text-xs font-mono mt-1">
            run/{run.id.slice(0, 8)}... · started {formatDistanceToNow(new Date(run.created_at), { addSuffix: true })}
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <StatusBadge status={run.status} />
          {isLive && run.status !== 'interrupted' && (
            <button onClick={() => handleAction('interrupt')} disabled={actionWorking}
              className="flex items-center gap-1.5 px-3 py-1.5 border border-warning/30 text-warning hover:bg-warning/10 rounded text-xs font-mono transition-colors disabled:opacity-50">
              <Pause size={12} /> Interrupt
            </button>
          )}
          {run.status === 'interrupted' && (
            <button onClick={() => handleAction('resume')} disabled={actionWorking}
              className="flex items-center gap-1.5 px-3 py-1.5 border border-success/30 text-success hover:bg-success/10 rounded text-xs font-mono transition-colors disabled:opacity-50">
              <RotateCcw size={12} /> Resume
            </button>
          )}
          {isLive && (
            <button onClick={() => handleAction('terminate')} disabled={actionWorking}
              className="flex items-center gap-1.5 px-3 py-1.5 border border-danger/30 text-danger hover:bg-danger/10 rounded text-xs font-mono transition-colors disabled:opacity-50">
              <Square size={12} /> Terminate
            </button>
          )}
        </div>
      </div>

      {/* Stats row */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[
          { label: 'Total Activities', value: activities.length },
          { label: 'Events Received', value: events.length },
          { label: 'Actions Taken', value: agentActions.length },
          { label: 'Instructions', value: run.extra_instructions?.length ?? 0 },
        ].map(({ label, value }) => (
          <div key={label} className="bg-panel border border-border rounded-lg p-3 text-center">
            <p className="text-xl font-mono font-semibold text-text">{value}</p>
            <p className="text-xs text-muted font-mono mt-0.5">{label}</p>
          </div>
        ))}
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        {/* Timeline + Memory + Final */}
        <div className="lg:col-span-2 bg-panel border border-border rounded-lg">
          <div className="flex border-b border-border">
            {(['timeline', 'memory', 'final'] as const).map(tab => (
              <button
                key={tab}
                onClick={() => setActTab(tab)}
                className={`px-4 py-3 text-xs font-mono capitalize transition-colors ${
                  actTab === tab
                    ? 'border-b-2 border-accent text-accent'
                    : 'text-muted hover:text-text'
                }`}
              >
                {tab === 'timeline' ? `Timeline (${activities.length})` : tab === 'memory' ? 'Memory' : 'Final Output'}
              </button>
            ))}
          </div>

          <div className="p-4 max-h-[520px] overflow-y-auto">
            {actTab === 'timeline' && (
              <div>
                {activities.length === 0
                  ? <p className="text-muted text-sm font-mono text-center py-8">No activities yet...</p>
                  : [...activities].reverse().map(a => <ActivityCard key={a.id} activity={a} />)
                }
              </div>
            )}

            {actTab === 'memory' && (
              <div>
                <div className="mb-3 flex items-center gap-2">
                  <Brain size={14} className="text-accent" />
                  <span className="font-mono text-xs text-muted">Compact memory summary (updated by agent)</span>
                </div>
                {run.memory_summary ? (
                  <p className="font-mono text-sm text-text bg-surface rounded-lg p-4 leading-relaxed">
                    {run.memory_summary}
                  </p>
                ) : (
                  <p className="text-muted text-sm font-mono">No memory yet — agent hasn't run</p>
                )}
                {run.next_wakeup_at && run.status === 'sleeping' && (
                  <div className="mt-4 flex items-center gap-2 text-accent text-xs font-mono">
                    <Clock size={12} />
                    Next scheduled wakeup: {formatDistanceToNow(new Date(run.next_wakeup_at), { addSuffix: true })}
                  </div>
                )}
                {run.extra_instructions?.length > 0 && (
                  <div className="mt-4">
                    <p className="font-mono text-xs text-muted mb-2">EXTRA INSTRUCTIONS</p>
                    {run.extra_instructions.map((i, idx) => (
                      <div key={idx} className="font-mono text-xs text-pink-400 bg-pink-400/5 border border-pink-400/20 rounded p-2 mb-1">
                        {i}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {actTab === 'final' && (
              <div>
                {!run.final_summary ? (
                  <div className="text-center py-8">
                    <FileText size={24} className="text-muted mx-auto mb-2" />
                    <p className="text-muted text-sm font-mono">Final output appears when workflow completes</p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {[
                      { label: 'Summary', value: run.final_summary },
                      { label: 'Learnings', value: run.final_learnings },
                      { label: 'Feedback', value: run.final_feedback },
                    ].map(({ label, value }) => value && (
                      <div key={label}>
                        <p className="font-mono text-xs text-muted mb-1">{label.toUpperCase()}</p>
                        <p className="font-mono text-sm text-text bg-surface rounded p-3 leading-relaxed">{value}</p>
                      </div>
                    ))}
                    {run.final_actions && run.final_actions.length > 0 && (
                      <div>
                        <p className="font-mono text-xs text-muted mb-1">IMPORTANT ACTIONS</p>
                        <ul className="space-y-1">
                          {run.final_actions.map((a, i) => (
                            <li key={i} className="font-mono text-xs text-success flex items-center gap-2">
                              <CheckCircle size={10} /> {a}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Controls sidebar */}
        <div className="space-y-4">
          {/* Order context */}
          <div className="bg-panel border border-border rounded-lg p-4">
            <h3 className="font-mono text-xs text-muted mb-3 flex items-center gap-1.5">
              <Info size={12} /> ORDER CONTEXT
            </h3>
            <div className="space-y-1.5">
              {Object.entries(run.order_context).map(([k, v]) => (
                <div key={k} className="flex justify-between text-xs font-mono">
                  <span className="text-muted">{k}</span>
                  <span className="text-text">{String(v)}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Inject Event */}
          {isLive && (
            <div className="bg-panel border border-border rounded-lg p-4">
              <h3 className="font-mono text-xs text-muted mb-3 flex items-center gap-1.5">
                <Zap size={12} /> INJECT EVENT
              </h3>
              <select
                className="w-full bg-surface border border-border rounded px-2 py-1.5 text-xs font-mono text-text focus:outline-none focus:border-accent mb-2"
                value={eventType}
                onChange={e => setEventType(e.target.value)}
              >
                {EVENT_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
              </select>
              <textarea
                className="w-full bg-surface border border-border rounded px-2 py-1.5 text-xs font-mono text-text focus:outline-none focus:border-accent h-16 resize-none mb-2"
                placeholder='{"key": "value"}'
                value={eventPayload}
                onChange={e => setEventPayload(e.target.value)}
              />
              <button
                onClick={handleSendEvent}
                disabled={sendingEvent}
                className="w-full flex items-center justify-center gap-1.5 px-3 py-2 bg-accent/10 hover:bg-accent/20 border border-accent/30 text-accent rounded text-xs font-mono transition-colors disabled:opacity-50"
              >
                <Send size={12} /> {sendingEvent ? 'Sending...' : 'Send Event'}
              </button>
            </div>
          )}

          {/* Add Instruction */}
          {isLive && (
            <div className="bg-panel border border-border rounded-lg p-4">
              <h3 className="font-mono text-xs text-muted mb-3 flex items-center gap-1.5">
                <MessageSquare size={12} /> ADD INSTRUCTION
              </h3>
              <textarea
                className="w-full bg-surface border border-border rounded px-2 py-1.5 text-xs font-mono text-text focus:outline-none focus:border-accent h-20 resize-none mb-2"
                placeholder="e.g. If shipment is delayed, escalate immediately."
                value={instruction}
                onChange={e => setInstruction(e.target.value)}
              />
              <button
                onClick={handleAddInstruction}
                disabled={sendingInstruction || !instruction.trim()}
                className="w-full flex items-center justify-center gap-1.5 px-3 py-2 bg-pink-400/10 hover:bg-pink-400/20 border border-pink-400/30 text-pink-400 rounded text-xs font-mono transition-colors disabled:opacity-50"
              >
                <MessageSquare size={12} /> {sendingInstruction ? 'Adding...' : 'Add Instruction'}
              </button>
            </div>
          )}

          {/* Workflow info */}
          <div className="bg-panel border border-border rounded-lg p-4">
            <h3 className="font-mono text-xs text-muted mb-3">WORKFLOW</h3>
            <div className="space-y-1.5 text-xs font-mono">
              <div className="flex justify-between">
                <span className="text-muted">Temporal ID</span>
                <span className="text-text truncate max-w-[150px]" title={run.temporal_workflow_id || ''}>
                  {run.temporal_workflow_id?.slice(0, 20)}...
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted">Created</span>
                <span className="text-text">{format(new Date(run.created_at), 'MMM d, HH:mm')}</span>
              </div>
              {run.completed_at && (
                <div className="flex justify-between">
                  <span className="text-muted">Completed</span>
                  <span className="text-text">{format(new Date(run.completed_at), 'MMM d, HH:mm')}</span>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
