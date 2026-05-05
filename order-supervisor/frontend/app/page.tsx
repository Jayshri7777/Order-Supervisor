'use client'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { runsApi, supervisorsApi, type Run, type Supervisor } from '@/lib/api'
import { Activity, Cpu, Moon, Play, CheckCircle, XCircle, AlertCircle, Clock } from 'lucide-react'
import { formatDistanceToNow } from 'date-fns'

function StatusBadge({ status }: { status: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className={`status-dot status-${status}`} />
      <span className="font-mono text-xs text-text-dim capitalize">{status}</span>
    </span>
  )
}

function StatCard({ label, value, icon: Icon, color }: {
  label: string; value: number; icon: any; color: string
}) {
  return (
    <div className="bg-panel border border-border rounded-lg p-4 flex items-center gap-4">
      <div className={`w-10 h-10 rounded-lg flex items-center justify-center ${color}`}>
        <Icon size={20} />
      </div>
      <div>
        <p className="text-2xl font-mono font-semibold text-text">{value}</p>
        <p className="text-xs text-muted font-mono">{label}</p>
      </div>
    </div>
  )
}

export default function DashboardPage() {
  const [runs, setRuns] = useState<Run[]>([])
  const [supervisors, setSupervisors] = useState<Supervisor[]>([])
  const [loading, setLoading] = useState(true)

  const load = async () => {
    try {
      const [r, s] = await Promise.all([runsApi.list(), supervisorsApi.list()])
      setRuns(r)
      setSupervisors(s)
    } catch (e) { /* backend not running */ }
    setLoading(false)
  }

  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t) }, [])

  const active = runs.filter(r => r.status === 'active').length
  const sleeping = runs.filter(r => r.status === 'sleeping').length
  const completed = runs.filter(r => r.status === 'completed').length
  const interrupted = runs.filter(r => ['interrupted', 'error'].includes(r.status)).length

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-mono font-semibold text-text">Dashboard</h1>
          <p className="text-muted text-sm font-mono mt-1">// AI-supervised order lifecycle management</p>
        </div>
        <Link
          href="/runs/new"
          className="flex items-center gap-2 px-4 py-2 bg-accent hover:bg-accent-dim rounded-lg text-white text-sm font-mono transition-colors"
        >
          <Play size={14} /> New Run
        </Link>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <StatCard label="Active" value={active} icon={Activity} color="bg-success/10 text-success" />
        <StatCard label="Sleeping" value={sleeping} icon={Moon} color="bg-accent/10 text-accent" />
        <StatCard label="Completed" value={completed} icon={CheckCircle} color="bg-muted/10 text-muted" />
        <StatCard label="Issues" value={interrupted} icon={AlertCircle} color="bg-danger/10 text-danger" />
      </div>

      <div className="grid md:grid-cols-3 gap-4">
        {/* Recent Runs */}
        <div className="md:col-span-2 bg-panel border border-border rounded-lg">
          <div className="px-4 py-3 border-b border-border flex items-center justify-between">
            <h2 className="font-mono text-sm font-semibold text-text">Recent Runs</h2>
            <Link href="/runs" className="text-accent text-xs font-mono hover:underline">View all →</Link>
          </div>
          <div className="divide-y divide-border">
            {loading ? (
              <p className="px-4 py-6 text-muted text-sm font-mono text-center">Loading...</p>
            ) : runs.length === 0 ? (
              <div className="px-4 py-8 text-center">
                <p className="text-muted text-sm font-mono">No runs yet</p>
                <Link href="/runs/new" className="text-accent text-xs font-mono hover:underline mt-1 block">
                  Start your first run →
                </Link>
              </div>
            ) : runs.slice(0, 8).map(run => (
              <Link key={run.id} href={`/runs/${run.id}`}
                className="px-4 py-3 flex items-center justify-between hover:bg-border/30 transition-colors group"
              >
                <div className="flex items-center gap-3">
                  <StatusBadge status={run.status} />
                  <div>
                    <p className="font-mono text-sm text-text group-hover:text-accent transition-colors">
                      Order #{run.order_id}
                    </p>
                    <p className="text-xs text-muted font-mono">
                      {run.activities?.length ?? 0} activities
                    </p>
                  </div>
                </div>
                <div className="text-right">
                  <p className="text-xs text-muted font-mono">
                    {formatDistanceToNow(new Date(run.created_at), { addSuffix: true })}
                  </p>
                  {run.next_wakeup_at && run.status === 'sleeping' && (
                    <p className="text-xs text-accent font-mono flex items-center gap-1 justify-end mt-0.5">
                      <Clock size={10} /> wakes {formatDistanceToNow(new Date(run.next_wakeup_at), { addSuffix: true })}
                    </p>
                  )}
                </div>
              </Link>
            ))}
          </div>
        </div>

        {/* Supervisors panel */}
        <div className="bg-panel border border-border rounded-lg">
          <div className="px-4 py-3 border-b border-border flex items-center justify-between">
            <h2 className="font-mono text-sm font-semibold text-text">Supervisors</h2>
            <Link href="/supervisors" className="text-accent text-xs font-mono hover:underline">Manage →</Link>
          </div>
          <div className="divide-y divide-border">
            {supervisors.slice(0, 5).map(s => {
              const runCount = runs.filter(r => r.supervisor_id === s.id).length
              return (
                <div key={s.id} className="px-4 py-3">
                  <div className="flex items-center gap-2 mb-1">
                    <Cpu size={12} className="text-accent" />
                    <p className="font-mono text-sm text-text">{s.name}</p>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className={`text-xs font-mono px-1.5 py-0.5 rounded border ${
                      s.wake_aggressiveness === 'high' ? 'border-danger/30 text-danger bg-danger/5' :
                      s.wake_aggressiveness === 'low' ? 'border-muted/30 text-muted bg-muted/5' :
                      'border-accent/30 text-accent bg-accent/5'
                    }`}>
                      {s.wake_aggressiveness}
                    </span>
                    <span className="text-xs text-muted font-mono">{runCount} runs</span>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </div>

      {/* Info panel */}
      <div className="bg-panel border border-border rounded-lg px-4 py-3">
        <p className="font-mono text-xs text-muted">
          <span className="text-accent">SYSTEM</span> · Temporal workflow engine connected · 
          Auto-refresh every 5s · {runs.length} total runs · {supervisors.length} supervisor configs
        </p>
      </div>
    </div>
  )
}
