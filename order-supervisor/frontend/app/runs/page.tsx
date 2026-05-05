'use client'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { runsApi, type Run } from '@/lib/api'
import { formatDistanceToNow, format } from 'date-fns'
import { Play, Clock, Activity, Moon, CheckCircle } from 'lucide-react'

function StatusBadge({ status }: { status: string }) {
  const icons: Record<string, any> = {
    active: Activity,
    sleeping: Moon,
    completed: CheckCircle,
    interrupted: Clock,
  }
  const Icon = icons[status] || Activity
  return (
    <span className="flex items-center gap-1.5">
      <span className={`status-dot status-${status}`} />
      <span className="font-mono text-xs capitalize">{status}</span>
    </span>
  )
}

export default function RunsPage() {
  const [runs, setRuns] = useState<Run[]>([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('all')

  const load = async () => {
    try { setRuns(await runsApi.list()) } catch { }
    setLoading(false)
  }

  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t) }, [])

  const filtered = filter === 'all' ? runs : runs.filter(r => r.status === filter)

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-mono font-semibold text-text">Runs</h1>
          <p className="text-muted text-sm font-mono mt-1">// Active and completed workflow runs</p>
        </div>
        <Link
          href="/runs/new"
          className="flex items-center gap-2 px-4 py-2 bg-accent hover:bg-accent-dim rounded-lg text-white text-sm font-mono transition-colors"
        >
          <Play size={14} /> New Run
        </Link>
      </div>

      {/* Filters */}
      <div className="flex gap-2">
        {['all', 'active', 'sleeping', 'completed', 'interrupted', 'terminated'].map(f => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`px-3 py-1 rounded text-xs font-mono transition-colors ${
              filter === f ? 'bg-accent/20 text-accent border border-accent/30' : 'text-muted hover:text-text border border-border'
            }`}
          >
            {f} {f !== 'all' && `(${runs.filter(r => r.status === f).length})`}
          </button>
        ))}
      </div>

      {/* Table */}
      <div className="bg-panel border border-border rounded-lg overflow-hidden">
        <table className="w-full">
          <thead>
            <tr className="border-b border-border">
              {['Status', 'Order ID', 'Activities', 'Started', 'Next Wakeup', ''].map(h => (
                <th key={h} className="px-4 py-3 text-left text-xs font-mono text-muted">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {loading ? (
              <tr><td colSpan={6} className="px-4 py-8 text-center text-muted text-sm font-mono">Loading...</td></tr>
            ) : filtered.length === 0 ? (
              <tr><td colSpan={6} className="px-4 py-8 text-center text-muted text-sm font-mono">No runs found</td></tr>
            ) : filtered.map(run => (
              <tr key={run.id} className="hover:bg-border/20 transition-colors">
                <td className="px-4 py-3"><StatusBadge status={run.status} /></td>
                <td className="px-4 py-3 font-mono text-sm text-text">#{run.order_id}</td>
                <td className="px-4 py-3 font-mono text-sm text-text-dim">{run.activities?.length ?? 0}</td>
                <td className="px-4 py-3 font-mono text-xs text-muted">
                  {formatDistanceToNow(new Date(run.created_at), { addSuffix: true })}
                </td>
                <td className="px-4 py-3 font-mono text-xs text-accent">
                  {run.next_wakeup_at && run.status === 'sleeping'
                    ? formatDistanceToNow(new Date(run.next_wakeup_at), { addSuffix: true })
                    : '—'}
                </td>
                <td className="px-4 py-3">
                  <Link
                    href={`/runs/${run.id}`}
                    className="text-xs font-mono text-accent hover:underline"
                  >
                    View →
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
