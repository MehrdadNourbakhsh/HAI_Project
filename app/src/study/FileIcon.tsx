import { fileIcon } from '@/lib/fileIcons'

// One Seti file icon, sized like the icons in Cursor's explorer.
export function FileIcon({ path, className = '' }: { path: string; className?: string }) {
  const { char, color } = fileIcon(path)
  return (
    <span aria-hidden className={`seti-icon inline-flex w-4 shrink-0 items-center justify-center ${className}`} style={{ color }}>
      {char}
    </span>
  )
}
