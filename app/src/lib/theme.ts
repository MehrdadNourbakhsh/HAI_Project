// Dark (like Cursor) or light look. The study runs dark. ?theme=light gives a light version for presenting.
export type Theme = 'dark' | 'light'
export const THEME: Theme = new URLSearchParams(location.search).get('theme') === 'light' ? 'light' : 'dark'
// index.html starts with class="dark" (so the dark look shows at once). The light look removes it, because
// shadcn's colours and every dark: style follow that class.
document.documentElement.classList.toggle('dark', THEME === 'dark')
document.documentElement.classList.toggle('theme-light', THEME === 'light')
