import type { ReactNode } from 'react'
import { Ellipsis, Loader2 } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'

export function RowActions({ name, busy, children }: { name: string; busy?: boolean; children: ReactNode }) {
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <Button type="button" variant="ghost" size="icon" className="size-8 shrink-0 text-muted-foreground data-[state=open]:bg-accent"
          title="更多操作" aria-label={`${name} 的更多操作`} disabled={busy}>
          {busy ? <Loader2 className="motion-safe:animate-spin" /> : <Ellipsis />}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" collisionPadding={8} className="min-w-40 data-[state=closed]:!animate-none">
        {children}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
