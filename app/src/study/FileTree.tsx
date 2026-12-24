// Repository explorer, like the one in Cursor. Folders open and close, and
// the folders above the open file are opened automatically. Once the answer is shown, files the agent
// read are coloured, with a dot on their folders, and those folders are opened (both tools).
import { ChevronDown, ChevronRight } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { ScrollArea } from '@/components/ui/scroll-area'
import { FileIcon } from './FileIcon'

type Node = { name: string; path: string; children?: Node[] }

function buildTree(paths: string[]): Node[] {
  const root: Node = { name: '', path: '', children: [] }
  for (const p of paths) {
    let cur = root
    const parts = p.split('/')
    parts.forEach((part, i) => {
      const path = parts.slice(0, i + 1).join('/')
      const isFile = i === parts.length - 1
      let next = cur.children!.find((c) => c.name === part && !!c.children === !isFile)
      if (!next) {
        next = isFile ? { name: part, path } : { name: part, path, children: [] }
        cur.children!.push(next)
      }
      cur = next
    })
  }
  const sort = (nodes: Node[]) => {
    nodes.sort((a, b) => (!!b.children === !!a.children ? a.name.localeCompare(b.name) : a.children ? -1 : 1))
    nodes.forEach((n) => n.children && sort(n.children))
  }
  sort(root.children!)
  return root.children!
}

export function FileTree({ repo, files, openFile, explored, onOpen }: {
  repo: string
  files: string[]
  openFile: string
  explored?: Set<string>
  onOpen: (file: string) => void
}) {
  const tree = useMemo(() => buildTree(files), [files])
  const [expanded, setExpanded] = useState<Set<string>>(new Set())

  useEffect(() => {
    if (!openFile) return
    const parts = openFile.split('/')
    setExpanded((prev) => {
      const next = new Set(prev)
      for (let i = 1; i < parts.length; i++) next.add(parts.slice(0, i).join('/'))
      return next
    })
  }, [openFile])

  // Folders that hold a file the agent read.
  const exploredDirs = useMemo(() => {
    const out = new Set<string>()
    for (const f of explored ?? []) {
      const parts = f.split('/')
      for (let i = 1; i < parts.length; i++) out.add(parts.slice(0, i).join('/'))
    }
    return out
  }, [explored])
  useEffect(() => {
    if (exploredDirs.size) setExpanded((prev) => new Set([...prev, ...exploredDirs]))
  }, [exploredDirs])

  const toggle = (path: string) =>
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(path)) next.delete(path)
      else next.add(path)
      return next
    })

  const render = (nodes: Node[], depth: number): React.ReactNode =>
    nodes.map((n) => {
      const pad = { paddingLeft: 8 + depth * 12 }
      if (n.children) {
        const open = expanded.has(n.path)
        return (
          <div key={n.path}>
            <button type="button" style={pad} onClick={() => toggle(n.path)}
              className="flex w-full items-center gap-1 py-0.5 pr-2 text-left hover:bg-fg/5">
              {open ? <ChevronDown className="size-3.5 shrink-0" /> : <ChevronRight className="size-3.5 shrink-0" />}
              <span className="truncate">{n.name}</span>
              {exploredDirs.has(n.path) && <span className="ml-auto size-1.5 shrink-0 rounded-full bg-[var(--c-link)]" />}
            </button>
            {open && render(n.children, depth + 1)}
          </div>
        )
      }
      const active = n.path === openFile
      const read = explored?.has(n.path)
      return (
        <button key={n.path} type="button" style={pad} onClick={() => onOpen(n.path)} title={read ? 'Read by the agent' : undefined}
          className={`flex w-full items-center gap-1.5 py-0.5 pr-2 text-left ${active ? 'bg-fg/10 text-fg' : 'hover:bg-fg/5'}`}>
          <FileIcon path={n.path} className="ml-[14px]" />
          <span className={`truncate ${read ? 'text-[var(--c-link)]' : ''}`}>{n.name}</span>
          {read && <span className="ml-auto size-1.5 shrink-0 rounded-full bg-[var(--c-link)]" />}
        </button>
      )
    })

  return (
    <div className="flex h-full flex-col bg-[var(--c-bg)] text-[13px] text-[var(--c-text-2)]">
      <div className="flex items-center px-3 py-2 text-[11px] font-semibold tracking-wider text-neutral-500 uppercase">
        {repo}
        {!!explored?.size && (
          <span className="ml-auto flex items-center gap-1 font-normal tracking-normal normal-case">
            <span className="size-1.5 rounded-full bg-[var(--c-link)]" /> read by the agent
          </span>
        )}
      </div>
      <ScrollArea className="min-h-0 flex-1">
        <div className="pb-4">{render(tree, 0)}</div>
      </ScrollArea>
    </div>
  )
}
