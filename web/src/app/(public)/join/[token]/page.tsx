'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import Link from 'next/link'
import { useParams, useRouter } from 'next/navigation'
import { useState } from 'react'
import { Wordmark } from '@/components/wordmark'
import { api } from '@/lib/api'
import { ROLE_LABEL } from '@/lib/format'
import type { InviteInfo, Me } from '@/lib/types'
import { Button, ButtonLink } from '@/shared/ui/button'
import { Notice } from '@/shared/ui/feedback'
import { Field, TextInput } from '@/shared/ui/field'
import { VoiceLoader } from '@/shared/ui/voice-loader'

/** "as a CRP", "as a head teacher", "as an admin", "in the leadership team" */
function asRole(role: string, label: string) {
  if (role === 'leadership')
    return 'in the leadership team'
  const word = label === label.toUpperCase() ? label : label.toLowerCase()
  return `as ${/^[aeiou]/i.test(word) && word !== word.toUpperCase() ? 'an' : 'a'} ${word}`
}

const list = (names: string[]) => names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names.at(-1)}` : names[0] ?? ''

export default function JoinPage() {
  const { token } = useParams<{ token: string }>()
  const router = useRouter()
  const qc = useQueryClient()
  const invite = useQuery({
    queryKey: ['invite', token],
    queryFn: () => api<InviteInfo>(`/auth/invite/${encodeURIComponent(token)}`),
    retry: false,
  })
  const [pin, setPin] = useState('')
  const [again, setAgain] = useState('')
  const [mismatch, setMismatch] = useState(false)
  const accept = useMutation({
    mutationFn: () => api<{ user: Me }>(`/auth/invite/${encodeURIComponent(token)}/accept`, { method: 'POST', json: { pin } }),
    onSuccess: () => {
      qc.clear()
      router.push('/dashboard')
    },
  })

  const inv = invite.data
  const reset = inv?.kind === 'reset'
  const role = inv ? (ROLE_LABEL[inv.role] ?? inv.role) : ''

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <aside className="on-board bg-board-deep px-6 py-8 text-board-ink sm:px-10 lg:min-h-screen lg:py-12">
        <Link href="/" className="rounded" aria-label="Awaaz home"><Wordmark /></Link>
        <div className="mt-10 max-w-md lg:mt-24">
          {inv
            ? (
                <>
                  <h1 className="stretch-semi text-2xl font-bold">{reset ? `Set a new PIN, ${inv.name}` : `Welcome to Awaaz, ${inv.name}`}</h1>
                  <p className="mt-4 text-base text-board-muted">
                    {reset
                      ? `${inv.invited_by} sent you this link to set a new PIN. Your old PIN stops working, and any other phone signed in as you is signed out.`
                      : `${inv.invited_by} invited you to ${list(inv.programmes.map(p => p.name))} ${asRole(inv.role, role)} for ${inv.area}.`}
                  </p>
                  <p className="mt-4 text-sm text-board-muted">
                    {`You will sign in with your phone number (${inv.phone}) and the PIN you choose here.`}
                  </p>
                </>
              )
            : <h1 className="stretch-semi text-2xl font-bold">{invite.isLoading ? 'Opening your invite' : 'This link does not work'}</h1>}
        </div>
      </aside>

      <main id="main" className="px-4 py-8 sm:px-10 lg:py-12">
        <div className="max-w-sm">
          {invite.isLoading && <VoiceLoader label="Opening your invite" showLabel />}
          {invite.error && (
            <div className="space-y-6">
              <Notice tone="bad" title="This link cannot be used">{(invite.error as Error).message}</Notice>
              <ButtonLink href="/login" variant="secondary">Go to sign in</ButtonLink>
            </div>
          )}
          {inv && (
            <form
              className="space-y-5"
              aria-labelledby="set-pin-title"
              onSubmit={(e) => {
                e.preventDefault()
                setMismatch(pin !== again)
                if (pin === again)
                  accept.mutate()
              }}
            >
              <h2 id="set-pin-title" className="text-lg">{reset ? 'Choose a new PIN' : 'Choose your PIN'}</h2>
              <Field label="PIN" hint="6 digits. Avoid repeats and runs like 111111 or 123456." required>
                {({ id, describedBy }) => (
                  <TextInput
                    id={id}
                    aria-describedby={describedBy}
                    type="password"
                    inputMode="numeric"
                    autoComplete="new-password"
                    pattern="\d{6}"
                    maxLength={6}
                    required
                    value={pin}
                    onChange={e => setPin(e.target.value.replace(/\D/g, ''))}
                    className="tracking-[0.3em]"
                  />
                )}
              </Field>
              <Field label="PIN again" error={mismatch ? 'The two PINs are different. Type the same 6 digits twice.' : undefined} required>
                {({ id, describedBy }) => (
                  <TextInput
                    id={id}
                    aria-describedby={describedBy}
                    aria-invalid={mismatch || undefined}
                    type="password"
                    inputMode="numeric"
                    autoComplete="new-password"
                    pattern="\d{6}"
                    maxLength={6}
                    required
                    value={again}
                    onChange={(e) => {
                      setAgain(e.target.value.replace(/\D/g, ''))
                      setMismatch(false)
                    }}
                    className="tracking-[0.3em]"
                  />
                )}
              </Field>
              {accept.error && <Notice tone="bad" title="The PIN was not set">{(accept.error as Error).message}</Notice>}
              <Button type="submit" busy={accept.isPending} className="w-full sm:w-auto">
                {reset ? 'Set new PIN and sign in' : 'Set PIN and sign in'}
              </Button>
            </form>
          )}
        </div>
      </main>
    </div>
  )
}
