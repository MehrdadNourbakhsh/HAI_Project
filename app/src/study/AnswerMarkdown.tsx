// The agent's answer, rendered from markdown. File references such as
// peewee.py:8076 are clickable and open the code at those lines. Code fences
// use the shadcn code block.
import { memo, useEffect, useMemo, useRef } from 'react'
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { CodeBlock, CodeBlockContent, CodeBlockLine } from '@/components/ui/code-block'
import { useHighlightedCode } from '@/hooks/use-highlighted-code'
import type { Range } from '@/lib/data'
import { linkCitations, parseCite } from './cites'

const PLUGINS = [remarkGfm]

function Snippet({ code, language }: { code: string; language: string }) {
  const lines = useHighlightedCode(code, language || 'text')
  return (
    <CodeBlock size="sm" className="my-2">
      <CodeBlockContent>
        {lines.map((line, i) => <CodeBlockLine key={i}>{line}</CodeBlockLine>)}
      </CodeBlockContent>
    </CodeBlock>
  )
}

export const AnswerMarkdown = memo(function AnswerMarkdown({ text, files, preferred, onCite }: {
  text: string
  files: Record<string, string>
  preferred: Set<string>
  onCite: (range: Range) => void
}) {
  // Keep the latest click handler without rebuilding the renderers.
  const citeRef = useRef(onCite)
  useEffect(() => { citeRef.current = onCite })

  const components = useMemo<Components>(() => {
    const citeButton = (label: string, range: Range, mono: boolean) => (
      <button type="button" onClick={() => citeRef.current(range)}
        className={`cursor-pointer rounded px-1 text-sky-300 underline decoration-sky-300/40 underline-offset-2 hover:bg-sky-400/10 ${mono ? 'font-mono text-[0.85em]' : ''}`}>
        {label}
      </button>
    )
    return {
      a({ href, children }) {
        if (href?.startsWith('#cite=')) {
          const label = decodeURIComponent(href.slice(6))
          const range = parseCite(label, files, preferred)
          return range ? citeButton(label, range, false) : <span>{children}</span>
        }
        return <span>{children}</span>
      },
      code({ className, children }) {
        const value = String(children ?? '')
        const block = /language-/.test(className ?? '') || value.includes('\n')
        if (block) {
          const lang = /language-(\w+)/.exec(className ?? '')?.[1] ?? ''
          return <Snippet code={value} language={lang} />
        }
        const range = parseCite(value, files, preferred)
        return range ? citeButton(value, range, true) : <code>{children}</code>
      },
      pre({ children }) {
        return <>{children}</>
      },
    }
  }, [files, preferred])

  const markdown = useMemo(() => linkCitations(text), [text])

  return (
    <div className="answer text-[13.5px] leading-relaxed text-neutral-200">
      <Markdown remarkPlugins={PLUGINS} components={components}>{markdown}</Markdown>
    </div>
  )
})
