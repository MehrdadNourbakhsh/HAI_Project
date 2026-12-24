// File icons from the Seti icon theme, the default file icon theme in the
// Cursor and VS Code explorer. The font and the mapping are copied unchanged
// from VS Code's built-in theme-seti extension (MIT licence, see seti/).
// Icons are chosen the way VS Code does: exact file name, then extension
// (longest first), then the language of the file, then the default icon.
import theme from './seti/vs-seti-icon-theme.json'

type Def = { fontCharacter: string; fontColor?: string }
const defs = theme.iconDefinitions as Record<string, Def>
const byName = theme.fileNames as Record<string, string>
const byExt = theme.fileExtensions as Record<string, string>
const byLang = theme.languageIds as Record<string, string>

// Language of a file by its name or extension, for the languages VS Code ships with.
const langByName: Record<string, string> = {
  dockerfile: 'dockerfile', containerfile: 'dockerfile', makefile: 'makefile', gnumakefile: 'makefile',
  '.gitignore': 'ignore', '.dockerignore': 'ignore', '.npmignore': 'ignore', '.eslintignore': 'ignore',
  'docker-compose.yml': 'dockercompose', 'docker-compose.yaml': 'dockercompose', 'compose.yml': 'dockercompose',
  'compose.yaml': 'dockercompose', '.env': 'dotenv',
}
const langByExt: Record<string, string> = {
  py: 'python', pyi: 'python', pyw: 'python', gyp: 'python', md: 'markdown', markdown: 'markdown',
  json: 'json', jsonc: 'jsonc', jsonl: 'jsonl', yml: 'yaml', yaml: 'yaml', sh: 'shellscript', bash: 'shellscript',
  zsh: 'shellscript', mk: 'makefile', dockerfile: 'dockerfile', html: 'html', htm: 'html', css: 'css',
  scss: 'scss', sass: 'sass', less: 'less', js: 'javascript', mjs: 'javascript', cjs: 'javascript',
  jsx: 'javascriptreact', ts: 'typescript', mts: 'typescript', cts: 'typescript', tsx: 'typescriptreact',
  xml: 'xml', xsd: 'xml', bat: 'bat', cmd: 'bat', ps1: 'powershell', sql: 'sql', properties: 'properties',
  tex: 'latex', r: 'r', rs: 'rust', go: 'go', java: 'java', c: 'c', h: 'c', cpp: 'cpp', cc: 'cpp',
  hpp: 'cpp', rb: 'ruby', php: 'php', lua: 'lua', pl: 'perl', env: 'dotenv',
}

export function fileIcon(path: string): { char: string; color: string } {
  const name = (path.split('/').pop() ?? path).toLowerCase()
  let id = byName[name]
  if (!id) {
    const parts = name.split('.')
    for (let i = 1; i < parts.length && !id; i++) id = byExt[parts.slice(i).join('.')]
  }
  if (!id) {
    const lang = langByName[name] ?? langByExt[name.includes('.') ? name.split('.').pop()! : '']
    if (lang) id = byLang[lang]
  }
  const def = defs[id ?? theme.file] ?? defs[theme.file]
  const hex = def.fontCharacter.replace('\\', '')
  return { char: String.fromCharCode(parseInt(hex, 16)), color: def.fontColor ?? '#d4d7d6' }
}
