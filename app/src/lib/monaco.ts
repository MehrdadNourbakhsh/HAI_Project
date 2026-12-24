// Monaco set up to look like Cursor. Monaco is bundled with the app (no CDN),
// and syntax colouring uses Shiki's TextMate grammars with Cursor's original
// Anysphere Dark theme (MIT licence, see anysphere-dark.LICENSE.txt), so the
// colours match Cursor rather than Monaco's simpler built-in colouring.
import { loader } from '@monaco-editor/react'
import { shikiToMonaco } from '@shikijs/monaco'
import * as monaco from 'monaco-editor/editor/editor.api'
import editorWorker from 'monaco-editor/editor/editor.worker?worker'
import { createHighlighterCore } from 'shiki/core'
import { createJavaScriptRegexEngine } from 'shiki/engine/javascript'
import anysphere from './anysphere-dark.json'
import { THEME } from './theme'

self.MonacoEnvironment = { getWorker: () => new editorWorker() }
loader.config({ monaco })

// VS Code's Light+ for the light look.
export const EDITOR_THEME = THEME === 'light' ? 'light-plus' : 'anysphere-dark'
// VS Code's default editor fonts (Consolas on Windows, Menlo on macOS, Droid Sans Mono on Linux).
export const EDITOR_FONT = "Consolas, Menlo, Monaco, 'Droid Sans Mono', 'Courier New', monospace"
export const EDITOR_FONT_SIZE = 14
export const LANGUAGES = ['python', 'markdown', 'rst', 'toml', 'yaml', 'ini', 'sql', 'shellscript',
  'javascript', 'html', 'css', 'json'] as const

// Monaco does not pass a parent rule's colour down to a rule that only sets
// a font style (for example keyword.control.flow.python, which is italic in
// the theme), so those tokens would lose their colour. Copy the colour of the
// closest parent scope into such rules.
type Rule = { scope?: string | string[]; settings: { foreground?: string; fontStyle?: string } }
function withInheritedColours(theme: { tokenColors: Rule[] }) {
  const colour = new Map<string, string>()
  for (const r of theme.tokenColors) {
    const scopes = Array.isArray(r.scope) ? r.scope : (r.scope ?? '').split(',')
    for (const s of scopes) if (r.settings.foreground && s.trim()) colour.set(s.trim(), r.settings.foreground)
  }
  const parent = (scope: string) => {
    for (let parts = scope.split('.'); parts.length; parts.pop()) {
      const c = colour.get(parts.join('.'))
      if (c) return c
    }
    return undefined
  }
  const tokenColors = theme.tokenColors.flatMap((r) => {
    if (r.settings.foreground) return [r]
    const scopes = Array.isArray(r.scope) ? r.scope : (r.scope ?? '').split(',')
    return scopes.map((s) => s.trim()).filter(Boolean).map((s) => ({
      scope: s, settings: { ...r.settings, foreground: parent(s.split('.').slice(0, -1).join('.')) },
    }))
  })
  return { ...theme, tokenColors }
}

let ready: Promise<void> | null = null

export function ensureMonaco() {
  ready ??= (async () => {
    const highlighter = await createHighlighterCore({
      themes: [withInheritedColours(anysphere as never) as never, import('shiki/themes/light-plus.mjs')],
      langs: [
        import('shiki/langs/python.mjs'), import('shiki/langs/markdown.mjs'), import('shiki/langs/rst.mjs'),
        import('shiki/langs/toml.mjs'), import('shiki/langs/yaml.mjs'), import('shiki/langs/ini.mjs'),
        import('shiki/langs/sql.mjs'), import('shiki/langs/shellscript.mjs'), import('shiki/langs/javascript.mjs'),
        import('shiki/langs/html.mjs'), import('shiki/langs/css.mjs'), import('shiki/langs/json.mjs'),
      ],
      engine: createJavaScriptRegexEngine(),
    })
    for (const id of LANGUAGES) monaco.languages.register({ id })
    shikiToMonaco(highlighter, monaco as unknown as Parameters<typeof shikiToMonaco>[1])
    // Monaco measures character widths once. If it measures before the web
    // font has loaded, clicks and selections land in the wrong column, so wait
    // for the font and measure again once every font is ready.
    await document.fonts.load(`${EDITOR_FONT_SIZE}px ${EDITOR_FONT}`).catch(() => {})
    monaco.editor.remeasureFonts()
    document.fonts.ready.then(() => monaco.editor.remeasureFonts())
  })()
  return ready
}
