'use client'

import { useMutation, useQueryClient } from '@tanstack/react-query'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useState } from 'react'
import { Wordmark } from '@/components/wordmark'
import { api } from '@/lib/api'
import { LANG_LABEL, ROLE_LABEL } from '@/lib/format'
import { useDemoUsers } from '@/lib/queries'
import type { Me } from '@/lib/types'
import { Button } from '@/shared/ui/button'
import { Notice, Skeleton, Tag } from '@/shared/ui/feedback'
import { Field, TextInput } from '@/shared/ui/field'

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
  const [phone, setPhone] = useState('')
  const [pin, setPin] = useState('')
  const done = () => {
    qc.clear()
    router.push('/dashboard')
  }
  const signIn = useMutation({
    mutationFn: () => api<{ user: Me }>('/auth/login', { method: 'POST', json: { phone, pin } }),
    onSuccess: done,
  })
  const demo = useMutation({
    mutationFn: (id: number) => api<{ user: Me }>('/auth/demo-login', { method: 'POST', json: { user_id: id } }),
    onSuccess: done,
  })
  // The demo list is there only when the API has demo sign-in on (it answers 404 otherwise).
  const demoOn = !!users.data?.length

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <aside className="on-board bg-board-deep px-6 py-8 text-board-ink sm:px-10 lg:min-h-screen lg:py-12">
        <Link href="/" className="rounded" aria-label="Awaaz home"><Wordmark /></Link>
        <div className="mt-10 max-w-md lg:mt-24">
          <h1 className="stretch-semi text-2xl font-bold">Sign in to Awaaz</h1>
          <p className="mt-4 text-base text-board-muted">
            Use your phone number and the PIN you set from your invite link.
          </p>
          <p className="mt-4 text-sm text-board-muted">
            New to Awaaz? Your programme lead sends you an invite link. Forgot your PIN? Ask them for a new link.
          </p>
        </div>
      </aside>

      <main id="main" className="px-4 py-8 sm:px-10 lg:py-12">
        <div className="max-w-2xl">
          <form
            className="max-w-sm space-y-5"
            aria-labelledby="pin-title"
            onSubmit={(e) => {
              e.preventDefault()
              signIn.mutate()
            }}
          >
            <h2 id="pin-title" className="text-lg">Phone and PIN</h2>
            <Field label="Phone number" hint="Your 10-digit mobile number" required>
              {({ id, describedBy }) => (
                <TextInput
                  id={id}
                  aria-describedby={describedBy}
                  type="tel"
                  inputMode="tel"
                  autoComplete="tel-national"
                  required
                  value={phone}
                  onChange={e => setPhone(e.target.value)}
                />
              )}
            </Field>
            <Field label="PIN" hint="6 digits" required>
              {({ id, describedBy }) => (
                <TextInput
                  id={id}
                  aria-describedby={describedBy}
                  type="password"
                  inputMode="numeric"
                  autoComplete="current-password"
                  pattern="\d{6}"
                  maxLength={6}
                  required
                  value={pin}
                  onChange={e => setPin(e.target.value.replace(/\D/g, ''))}
                  className="tracking-[0.3em]"
                />
              )}
            </Field>
            {signIn.error && <Notice tone="bad" title="Could not sign in">{(signIn.error as Error).message}</Notice>}
            <Button type="submit" busy={signIn.isPending} className="w-full sm:w-auto">Sign in</Button>
          </form>

          {users.isLoading && (
            <div className="mt-12 space-y-3" aria-label="Loading demo users">
              {[0, 1, 2].map(i => <Skeleton key={i} className="h-16" />)}
            </div>
          )}

          {demoOn && (
            <section className="mt-12 border-t border-line pt-8" aria-labelledby="demo-title">
              <div className="flex items-center gap-3">
                <h2 id="demo-title" className="text-lg">Or try the demo as someone</h2>
                <Tag tone="sample">Sample data</Tag>
              </div>
              <p className="mt-2 text-sm text-muted">
                Each person sees only their own programmes and area. The schools and people are made up.
              </p>
              {demo.error && <Notice tone="bad" className="mt-6" title="Sign-in failed">{(demo.error as Error).message}</Notice>}
              {GROUPS.map((g) => {
                const list = users.data!.filter(u => g.roles.includes(u.role))
                if (!list.length)
                  return null
                return (
                  <section key={g.title} className="mt-6" aria-labelledby={`g-${g.roles[0]}`}>
                    <h3 id={`g-${g.roles[0]}`} className="text-sm font-semibold text-muted">{g.title}</h3>
                    <ul className="mt-2 divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface">
                      {list.map(u => (
                        <li key={u.id}>
                          <button
                            type="button"
                            onClick={() => demo.mutate(u.id)}
                            disabled={demo.isPending}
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
                            {demo.isPending && demo.variables === u.id && <span className="text-xs text-muted">Signing in…</span>}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </section>
                )
              })}
            </section>
          )}
        </div>
      </main>
    </div>
  )
}
