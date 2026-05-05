'use client'
import { useEffect, useState } from 'react'
import { supervisorsApi, type Supervisor } from '@/lib/api'
import { Cpu, Plus, CheckSquare, Clock, Zap } from 'lucide-react'

const ALL_ACTIONS = [
  'message_fulfillment_team',
  'message_payments_team',
  'message_logistics_team',
  'message_customer',
  'create_internal_note',
]

function SupervisorCard({ s }: { s: Supervisor }) {
  const colors = {
    high: 'border-danger/40 text-danger',
    moderate: 'border-accent/40 text-accent',
    low: 'border-muted/40 text-muted',
  }
  return (
    <div className="bg-panel border border-border rounded-lg p-4 hover:border-accent/30 transition-colors">
      <div className="flex items-start justify-between mb-3">
        <div className="flex items-center gap-2">
          <Cpu size={16} className="text-accent" />
          <h3 className="font-mono font-semibold text-text">{s.name}</h3>
        </div>
        <span className={`text-xs font-mono px-2 py-0.5 rounded border ${colors[s.wake_aggressiveness as keyof typeof colors] || colors.moderate}`}>
          {s.wake_aggressiveness}
        </span>
      </div>
      <p className="text-xs text-muted font-mono mb-3 line-clamp-2">{s.base_instruction.slice(0, 120)}...</p>
      <div className="flex items-center gap-4 text-xs font-mono text-muted">
        <span className="flex items-center gap-1"><Clock size={10} /> {s.wake_up_interval_minutes}m intervals</span>
        <span className="flex items-center gap-1"><CheckSquare size={10} /> {s.available_actions.length} actions</span>
      </div>
    </div>
  )
}

export default function SupervisorsPage() {
  const [supervisors, setSupervisors] = useState<Supervisor[]>([])
  const [showForm, setShowForm] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState({
    name: '',
    base_instruction: '',
    available_actions: [...ALL_ACTIONS],
    wake_up_interval_minutes: '60',
    wake_aggressiveness: 'moderate',
    model: 'claude-sonnet-4-20250514',
  })

  const load = async () => {
    try { setSupervisors(await supervisorsApi.list()) }
    catch { }
    setLoading(false)
  }

  useEffect(() => { load() }, [])

  const handleCreate = async () => {
    if (!form.name || !form.base_instruction) return
    setSaving(true)
    try {
      await supervisorsApi.create(form)
      await load()
      setShowForm(false)
      setForm({ name: '', base_instruction: '', available_actions: [...ALL_ACTIONS], wake_up_interval_minutes: '60', wake_aggressiveness: 'moderate', model: 'claude-sonnet-4-20250514' })
    } catch (e: any) { alert(e.message) }
    setSaving(false)
  }

  const toggleAction = (a: string) => {
    setForm(f => ({
      ...f,
      available_actions: f.available_actions.includes(a)
        ? f.available_actions.filter(x => x !== a)
        : [...f.available_actions, a]
    }))
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-mono font-semibold text-text">Supervisors</h1>
          <p className="text-muted text-sm font-mono mt-1">// Configure AI supervisor templates</p>
        </div>
        <button
          onClick={() => setShowForm(!showForm)}
          className="flex items-center gap-2 px-4 py-2 bg-accent hover:bg-accent-dim rounded-lg text-white text-sm font-mono transition-colors"
        >
          <Plus size={14} /> New Supervisor
        </button>
      </div>

      {/* Create form */}
      {showForm && (
        <div className="bg-panel border border-accent/30 rounded-lg p-6 animate-slide-up">
          <h2 className="font-mono font-semibold text-text mb-4 flex items-center gap-2">
            <Plus size={16} className="text-accent" /> Create Supervisor
          </h2>
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-mono text-muted mb-1">NAME</label>
              <input
                className="w-full bg-surface border border-border rounded px-3 py-2 text-sm font-mono text-text focus:outline-none focus:border-accent"
                placeholder="e.g. VIP Order Supervisor"
                value={form.name}
                onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
              />
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">BASE INSTRUCTION</label>
              <textarea
                className="w-full bg-surface border border-border rounded px-3 py-2 text-sm font-mono text-text focus:outline-none focus:border-accent h-32 resize-none"
                placeholder="Instructions for the AI supervisor..."
                value={form.base_instruction}
                onChange={e => setForm(f => ({ ...f, base_instruction: e.target.value }))}
              />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-mono text-muted mb-1">WAKE INTERVAL (minutes)</label>
                <select
                  className="w-full bg-surface border border-border rounded px-3 py-2 text-sm font-mono text-text focus:outline-none focus:border-accent"
                  value={form.wake_up_interval_minutes}
                  onChange={e => setForm(f => ({ ...f, wake_up_interval_minutes: e.target.value }))}
                >
                  {['15', '30', '60', '120', '240', '480'].map(v => (
                    <option key={v} value={v}>{v} minutes</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-mono text-muted mb-1">WAKE AGGRESSIVENESS</label>
                <select
                  className="w-full bg-surface border border-border rounded px-3 py-2 text-sm font-mono text-text focus:outline-none focus:border-accent"
                  value={form.wake_aggressiveness}
                  onChange={e => setForm(f => ({ ...f, wake_aggressiveness: e.target.value }))}
                >
                  <option value="low">Low — only urgent events</option>
                  <option value="moderate">Moderate — balanced</option>
                  <option value="high">High — wake on all events</option>
                </select>
              </div>
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-2">AVAILABLE ACTIONS</label>
              <div className="flex flex-wrap gap-2">
                {ALL_ACTIONS.map(a => (
                  <button
                    key={a}
                    onClick={() => toggleAction(a)}
                    className={`px-3 py-1 rounded border text-xs font-mono transition-colors ${
                      form.available_actions.includes(a)
                        ? 'border-accent/50 bg-accent/10 text-accent'
                        : 'border-border text-muted hover:border-muted/50'
                    }`}
                  >
                    {a}
                  </button>
                ))}
              </div>
            </div>
            <div className="flex gap-3">
              <button
                onClick={handleCreate}
                disabled={saving}
                className="px-4 py-2 bg-accent hover:bg-accent-dim rounded text-white text-sm font-mono transition-colors disabled:opacity-50"
              >
                {saving ? 'Creating...' : 'Create Supervisor'}
              </button>
              <button
                onClick={() => setShowForm(false)}
                className="px-4 py-2 border border-border hover:border-muted/50 rounded text-muted text-sm font-mono transition-colors"
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Grid */}
      {loading ? (
        <p className="text-muted text-sm font-mono">Loading...</p>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {supervisors.map(s => <SupervisorCard key={s.id} s={s} />)}
        </div>
      )}
    </div>
  )
}
