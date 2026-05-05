'use client'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { Activity, Cpu, LayoutDashboard } from 'lucide-react'

export default function Nav() {
  const path = usePathname()
  const links = [
    { href: '/', label: 'Dashboard', icon: LayoutDashboard },
    { href: '/supervisors', label: 'Supervisors', icon: Cpu },
    { href: '/runs', label: 'Runs', icon: Activity },
  ]

  return (
    <nav className="border-b border-border bg-panel/80 backdrop-blur-sm sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 h-14 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-7 h-7 rounded bg-accent flex items-center justify-center">
            <span className="text-white text-xs font-bold font-mono">OS</span>
          </div>
          <span className="font-mono font-semibold text-text text-sm tracking-wider">
            ORDER SUPERVISOR
          </span>
          <span className="text-muted text-xs font-mono hidden sm:block">// Temporal × AI</span>
        </div>

        <div className="flex items-center gap-1">
          {links.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              className={`flex items-center gap-2 px-3 py-1.5 rounded text-sm font-mono transition-all ${
                path === href
                  ? 'bg-accent/20 text-accent border border-accent/30'
                  : 'text-muted hover:text-text hover:bg-border/50'
              }`}
            >
              <Icon size={14} />
              {label}
            </Link>
          ))}
        </div>
      </div>
    </nav>
  )
}
