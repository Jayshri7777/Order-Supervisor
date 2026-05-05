'use client'
import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { supervisorsApi, runsApi, type Supervisor } from '@/lib/api'
import { Play, Package } from 'lucide-react'

const EVENT_TYPES = [
  'order_created', 'payment_confirmed', 'payment_failed',
  'shipment_created', 'shipment_delayed', 'delivered',
  'refund_requested', 'customer_message_received',
]

const SAMPLE_ORDERS = [
  { id: 'ORD-2024-001', customer: 'Alice Johnson', items: ['Laptop Pro 16"', 'USB Hub'], total: 2499.99, priority: 'high' },
  { id: 'ORD-2024-002', customer: 'Bob Smith', items: ['Wireless Mouse', 'Keyboard'], total: 149.99, priority: 'normal' },
  { id: 'ORD-2024-003', customer: 'Carol White', items: ['4K Monitor'], total: 899.99, priority: 'normal' },
]

export default function NewRunPage() {
  const router = useRouter()
  const [supervisors, setSupervisors] = useState<Supervisor[]>([])
  const [selectedSupervisor, setSelectedSupervisor] = useState('')
  const [orderId, setOrderId] = useState('')
  const [customOrderId, setCustomOrderId] = useState('')
  const [selectedSample, setSelectedSample] = useState<typeof SAMPLE_ORDERS[0] | null>(null)
  const [loading, setLoading] = useState(true)
  const [starting, setStarting] = useState(false)

  useEffect(() => {
    supervisorsApi.list().then(s => {
      setSupervisors(s)
      if (s.length > 0) setSelectedSupervisor(s[0].id)
      setLoading(false)
    }).catch(() => setLoading(false))
  }, [])

  const handleStart = async () => {
    const oid = customOrderId || selectedSample?.id
    if (!selectedSupervisor || !oid) return
    setStarting(true)
    try {
      const context = selectedSample ? {
        customer: selectedSample.customer,
        items: selectedSample.items,
        total: selectedSample.total,
        priority: selectedSample.priority,
        order_id: oid,
      } : { order_id: oid }

      const run = await runsApi.create({
        supervisor_id: selectedSupervisor,
        order_id: oid,
        order_context: context,
      })
      router.push(`/runs/${run.id}`)
    } catch (e: any) {
      alert(`Failed to start run: ${e.message}`)
    }
    setStarting(false)
  }

  if (loading) return <p className="text-muted text-sm font-mono">Loading...</p>

  return (
    <div className="max-w-2xl space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-mono font-semibold text-text">New Run</h1>
        <p className="text-muted text-sm font-mono mt-1">// Start a Temporal workflow for an order</p>
      </div>

      {/* Supervisor selection */}
      <div className="bg-panel border border-border rounded-lg p-5">
        <h2 className="font-mono text-sm font-semibold text-text mb-4">1. Select Supervisor</h2>
        <div className="space-y-2">
          {supervisors.map(s => (
            <label
              key={s.id}
              className={`flex items-start gap-3 p-3 rounded border cursor-pointer transition-colors ${
                selectedSupervisor === s.id
                  ? 'border-accent/50 bg-accent/5'
                  : 'border-border hover:border-muted/50'
              }`}
            >
              <input
                type="radio"
                name="supervisor"
                value={s.id}
                checked={selectedSupervisor === s.id}
                onChange={() => setSelectedSupervisor(s.id)}
                className="mt-0.5 accent-indigo-500"
              />
              <div>
                <p className="font-mono text-sm text-text">{s.name}</p>
                <p className="text-xs text-muted font-mono mt-0.5">
                  {s.wake_aggressiveness} aggressiveness · {s.wake_up_interval_minutes}m wake interval
                </p>
              </div>
            </label>
          ))}
        </div>
      </div>

      {/* Order selection */}
      <div className="bg-panel border border-border rounded-lg p-5">
        <h2 className="font-mono text-sm font-semibold text-text mb-4">2. Select or Enter Order</h2>

        <div className="space-y-2 mb-4">
          {SAMPLE_ORDERS.map(order => (
            <label
              key={order.id}
              className={`flex items-start gap-3 p-3 rounded border cursor-pointer transition-colors ${
                selectedSample?.id === order.id
                  ? 'border-accent/50 bg-accent/5'
                  : 'border-border hover:border-muted/50'
              }`}
            >
              <input
                type="radio"
                name="order"
                checked={selectedSample?.id === order.id}
                onChange={() => { setSelectedSample(order); setCustomOrderId('') }}
                className="mt-0.5 accent-indigo-500"
              />
              <div className="flex-1">
                <div className="flex items-center justify-between">
                  <p className="font-mono text-sm text-text">{order.id}</p>
                  <span className={`text-xs font-mono px-1.5 py-0.5 rounded border ${
                    order.priority === 'high' ? 'border-danger/30 text-danger' : 'border-muted/30 text-muted'
                  }`}>{order.priority}</span>
                </div>
                <p className="text-xs text-muted font-mono">{order.customer} · {order.items.join(', ')} · ${order.total}</p>
              </div>
            </label>
          ))}
        </div>

        <div className="flex items-center gap-2 mb-2">
          <div className="flex-1 h-px bg-border" />
          <span className="text-xs text-muted font-mono">or enter custom</span>
          <div className="flex-1 h-px bg-border" />
        </div>
        <input
          className="w-full bg-surface border border-border rounded px-3 py-2 text-sm font-mono text-text focus:outline-none focus:border-accent"
          placeholder="e.g. ORD-2024-999"
          value={customOrderId}
          onChange={e => { setCustomOrderId(e.target.value); setSelectedSample(null) }}
        />
      </div>

      {/* Start button */}
      <button
        onClick={handleStart}
        disabled={starting || (!selectedSample && !customOrderId) || !selectedSupervisor}
        className="flex items-center gap-2 px-6 py-3 bg-accent hover:bg-accent-dim rounded-lg text-white font-mono transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
      >
        <Play size={16} />
        {starting ? 'Starting Workflow...' : 'Start Order Run'}
      </button>
    </div>
  )
}
