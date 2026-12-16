'use client'

import { useMutation, useQueryClient } from '@tanstack/react-query'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { Wordmark } from '@/components/wordmark'
import { api } from '@/lib/api'
import { LANG_LABEL, ROLE_LABEL } from '@/lib/format'
import { useDemoUsers } from '@/lib/queries'
import type { Me } from '@/lib/types'
import { Button } from '@/shared/ui/button'
import { Notice, Skeleton, Tag } from '@/shared/ui/feedback'

const GROUPS: { title: string, roles: string[] }[] = [
  { title: 'Leadership and programme leads', roles: ['leadership', 'programme_lead', 'admin'] },
  { title: 'Field staff', roles: ['brp', 'crp'] },
  { title: 'Schools', roles: ['head_teacher', 'teacher'] },
]

/** "Programme lead - Karnataka (STEP, ...)" -> "Karnataka (STEP, ...)" */
const describe = (u: Me) => u.demo_label.split(' - ').slice(1).join(', ') || u.scope_label

export default function LoginPage() {
  const router = useRouter()
  const qc = useQueryClient()
  const users = useDemoUsers()
  const login = useMutation({
    mutationFn: (id: number) => api<{ user: Me }>('/auth/demo-login', { method: 'POST', json: { user_id: id } }),
    onSuccess: () => {
      qc.clear()
      router.push('/dashboard')
    },
  })

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <aside className="on-board bg-board-deep px-6 py-8 text-board-ink sm:px-10 lg:min-h-screen lg:py-12">
        <Link href="/" className="rounded" aria-label="Awaaz home"><Wordmark /></Link>
        <div className="mt-10 max-w-md lg:mt-24">
          <h1 className="stretch-semi text-2xl font-bold">Sign in to the demo</h1>
          <p className="mt-4 text-base text-board-muted">
            Pick a person to sign in as. Each one sees only their own programmes and their own area, the same way real logins will work.
          </p>
          <p className="mt-4 text-sm text-board-muted">
            The schools and people are made up. Nothing here is real school data.
          </p>
        </div>
      </aside>

      <main id="main" className="px-4 py-8 sm:px-10 lg:py-12">
        <div className="max-w-2xl">
          <div className="flex items-center gap-3">
            <h2 className="text-lg">Demo users</h2>
            <Tag tone="sample">Sample data</Tag>
          </div>

          {users.error && (
            <Notice tone="bad" className="mt-6" title="The Awaaz API is not answering" action={<Button variant="secondary" size="sm" onClick={() => users.refetch()}>Try again</Button>}>
              Check that the API is running, then try again.
            </Notice>
          )}
          {login.error && <Notice tone="bad" className="mt-6" title="Sign-in failed">{(login.error as Error).message}</Notice>}

          {users.isLoading && (
            <div className="mt-6 space-y-3" aria-label="Loading demo users">
              {[0, 1, 2, 3].map(i => <Skeleton key={i} className="h-16" />)}
            </div>
          )}

          {users.data && GROUPS.map((g) => {
            const list = users.data.filter(u => g.roles.includes(u.role))
            if (!list.length)
              return null
            return (
              <section key={g.title} className="mt-8" aria-labelledby={`g-${g.roles[0]}`}>
                <h3 id={`g-${g.roles[0]}`} className="text-sm font-semibold text-muted">{g.title}</h3>
                <ul className="mt-2 divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface">
                  {list.map(u => (
                    <li key={u.id}>
                      <button
                        type="button"
                        onClick={() => login.mutate(u.id)}
                        disabled={login.isPending}
                        className="flex w-full items-center gap-4 px-4 py-3.5 text-left hover:bg-paper focus-visible:-outline-offset-2 disabled:opacity-60"
                      >
                        <span className="min-w-0 flex-1">
                          <span className="block font-semibold">
                            {ROLE_LABEL[u.role] ?? u.role}
                            <span className="sr-only">: </span>
                          </span>
                          <span className="block text-sm text-muted">{describe(u)}</span>
                        </span>
                        <span lang={u.language} className="shrink-0 text-sm text-muted">{LANG_LABEL[u.language]}</span>
                        {login.isPending && login.variables === u.id && <span className="text-xs text-muted">Signing in…</span>}
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}
        </div>
      </main>
    </div>
  )
}
