// The left side bar, like VS Code and Cursor. Two views, the file explorer and project search.
// Ctrl+Shift+F (Cmd+Shift+F on a Mac) opens the search view and puts the cursor in the search box.
import { Files, Search } from 'lucide-react'
import { useEffect, type ReactNode } from 'react'

export type SidebarTab = 'explorer' | 'search'

export function Sidebar({ tab, onTab, onSearchShortcut, explorer, search }: {
  tab: SidebarTab
  onTab: (tab: SidebarTab) => void
  onSearchShortcut: () => void
  explorer: ReactNode
  search: ReactNode
}) {
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === 'f') {
        e.preventDefault()
        onSearchShortcut()
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [onSearchShortcut])

  const button = (t: SidebarTab, label: string, icon: ReactNode) => (
    <button type="button" title={label} aria-label={label} aria-pressed={tab === t} onClick={() => onTab(t)}
      className={`flex h-9 flex-1 cursor-pointer items-center justify-center gap-1.5 border-b-2 text-[11px] font-semibold tracking-wider uppercase ${
        tab === t ? 'border-sky-400 text-[var(--c-text-strong)]' : 'border-transparent text-neutral-500 hover:text-neutral-300'}`}>
      {icon} {label}
    </button>
  )

  return (
    <div className="flex h-full flex-col bg-[var(--c-bg)]">
      <div className="flex shrink-0 border-b border-[var(--c-line)]">
        {button('explorer', 'Files', <Files className="size-3.5" />)}
        {button('search', 'Search', <Search className="size-3.5" />)}
      </div>
      <div className="min-h-0 flex-1">
        <div className={tab === 'explorer' ? 'h-full' : 'hidden'}>{explorer}</div>
        <div className={tab === 'search' ? 'h-full' : 'hidden'}>{search}</div>
      </div>
    </div>
  )
}
