'use client'

import { useMutation, useQueryClient } from '@tanstack/react-query'
import Link from 'next/link'
import { usePathname, useSearchParams } from 'next/navigation'
import { useEffect, useState } from 'react'
import { AppShell } from '@/components/app-shell'
import { api } from '@/lib/api'
import { LANG_LABEL, ROLE_LABEL, shortDate } from '@/lib/format'
import { useAreas, useMe, useTeamInvites, useTeamMembers, useTeamOptions } from '@/lib/queries'
import type { InviteInfo, InviteResult, Lang, TeamMember, TeamOptions } from '@/lib/types'
import { Button, ButtonLink } from '@/shared/ui/button'
import { cn } from '@/shared/ui/cn'
import { Notice, Skeleton, Tag, type Tone } from '@/shared/ui/feedback'
import { CheckGroup, Field, SelectField, TextInput } from '@/shared/ui/field'

const LEVEL_LABEL: Record<string, string> = { state: 'State', district: 'District', block: 'Block', cluster: 'Cluster', school: 'School' }
const MEMBER_STATUS: Record<TeamMember['status'], { label: string, tone: Tone }> = {
  active: { label: 'Signs in', tone: 'good' },
  invited: { label: 'Invite sent', tone: 'warn' },
  not_signed_up: { label: 'Not invited yet', tone: 'neutral' },
  inactive: { label: 'Removed', tone: 'neutral' },
}

/** The link someone opens to set their PIN, and what to send with it. */
type SharedLink = { name: string, url: string, kind: 'join' | 'reset', programmes: string[] }

const toLink = (r: InviteResult): SharedLink | null => r.invite && r.token
  ? { name: r.invite.name, url: `${window.location.origin}/join/${r.token}`, kind: r.invite.kind, programmes: r.invite.programmes.map(p => p.name) }
  : null

function LinkPanel({ link, days, onDone }: { link: SharedLink, days: number, onDone: () => void }) {
  const [copied, setCopied] = useState(false)
  const first = link.name.split(' ')[0]
  const message = link.kind === 'reset'
    ? `Hello ${first}, open this link on your phone to set a new Awaaz PIN: ${link.url}`
    : `Hello ${first}, you are invited to Awaaz for ${link.programmes.join(' and ')}. Open this link on your phone to set your PIN: ${link.url}`
  return (
    <section aria-labelledby="link-title" className="space-y-4 rounded-lg border border-line bg-surface p-5">
      <h2 id="link-title" className="text-lg">{link.kind === 'reset' ? `New PIN link for ${link.name}` : `Invite link for ${link.name}`}</h2>
      <p className="text-sm text-muted">
        {`It works once, for ${days} days. Whoever opens it can set the PIN, so send it only to ${first}.`}
      </p>
      <div className="space-y-1.5">
        <label htmlFor="invite-link" className="block text-sm font-semibold">Link</label>
        <TextInput id="invite-link" readOnly value={link.url} onFocus={e => e.currentTarget.select()} className="text-sm" />
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <ButtonLink href={`https://wa.me/?text=${encodeURIComponent(message)}`} target="_blank" rel="noopener noreferrer">
          Share on WhatsApp
        </ButtonLink>
        <Button
          variant="secondary"
          onClick={async () => {
            await navigator.clipboard.writeText(message)
            setCopied(true)
          }}
        >
          {copied ? 'Copied' : 'Copy message'}
        </Button>
        <Button variant="quiet" onClick={onDone}>Done</Button>
      </div>
      <p aria-live="polite" className="sr-only">{copied ? 'Message with the link copied' : ''}</p>
    </section>
  )
}

function InviteForm({ options, programme, onLink, onAdded }:
{ options: TeamOptions, programme: string, onLink: (l: SharedLink) => void, onAdded: (m: TeamMember) => void }) {
  const qc = useQueryClient()
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [role, setRole] = useState(options.roles[0]?.role ?? '')
  const levels = options.roles.find(r => r.role === role)?.levels ?? []
  const [chosenLevel, setLevel] = useState('')
  const level = levels.includes(chosenLevel) ? chosenLevel : levels[0] ?? ''
  const [search, setSearch] = useState('')
  const [area, setArea] = useState('')
  const [programmes, setProgrammes] = useState<string[]>([programme])
  const [language, setLanguage] = useState<Lang>('en')
  const areas = useAreas(level, programme, level === 'school' ? search : '')
  useEffect(() => setProgrammes(p => (p.includes(programme) ? p : [programme])), [programme])
  // Keep the chosen area valid when the list changes.
  const list = areas.data ?? []
  const areaCode = level === 'all' ? '' : list.some(a => a.code === area) ? area : list[0]?.code ?? ''

  const create = useMutation({
    mutationFn: () => api<InviteResult>('/team/invites', {
      method: 'POST',
      json: { name, phone, role, scope_level: level, scope_code: areaCode, programmes, language },
    }),
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ['team'] })
      setName('')
      setPhone('')
      const link = toLink(r)
      if (link)
        onLink(link)
      else if (r.added)
        onAdded(r.added)
    },
  })

  return (
    <form
      className="space-y-4"
      aria-labelledby="invite-title"
      onSubmit={(e) => {
        e.preventDefault()
        create.mutate()
      }}
    >
      <h2 id="invite-title" className="text-lg">Invite someone</h2>
      <Field label="Name" required>
        {({ id, describedBy }) => <TextInput id={id} aria-describedby={describedBy} required autoComplete="off" value={name} onChange={e => setName(e.target.value)} />}
      </Field>
      <Field label="Phone number" hint="The 10-digit mobile number they will sign in with" required>
        {({ id, describedBy }) => (
          <TextInput id={id} aria-describedby={describedBy} required type="tel" inputMode="tel" autoComplete="off" value={phone} onChange={e => setPhone(e.target.value)} />
        )}
      </Field>
      <SelectField label="Role" value={role} onChange={e => setRole(e.target.value)}>
        {options.roles.map(r => <option key={r.role} value={r.role}>{ROLE_LABEL[r.role] ?? r.role}</option>)}
      </SelectField>
      {levels.length > 1 && (
        <SelectField label="Looks after a" value={level} onChange={e => setLevel(e.target.value)}>
          {levels.map(l => <option key={l} value={l}>{LEVEL_LABEL[l] ?? l}</option>)}
        </SelectField>
      )}
      {level === 'school' && (
        <Field label="Find the school" hint="Type part of the school's name or code">
          {({ id, describedBy }) => <TextInput id={id} aria-describedby={describedBy} type="search" value={search} onChange={e => setSearch(e.target.value)} />}
        </Field>
      )}
      {level !== 'all' && (
        <SelectField label={LEVEL_LABEL[level] ?? 'Area'} value={areaCode} onChange={e => setArea(e.target.value)} disabled={!list.length}>
          {!list.length && <option value="">{areas.isLoading ? 'Loading…' : 'Nothing found'}</option>}
          {list.map(a => <option key={a.code} value={a.code}>{a.within ? `${a.name}, ${a.within}` : a.name}</option>)}
        </SelectField>
      )}
      {options.programmes.length > 1 && (
        <CheckGroup
          legend="Programmes"
          label="Programmes"
          required
          options={options.programmes.map(p => ({ value: p.code, label: p.name }))}
          value={programmes}
          onChange={v => setProgrammes(v as string[])}
        />
      )}
      <SelectField label="Language they prefer" value={language} onChange={e => setLanguage(e.target.value as Lang)}>
        {options.languages.map(l => <option key={l} value={l} lang={l}>{LANG_LABEL[l]}</option>)}
      </SelectField>
      {create.error && <Notice tone="bad" title="No invite was made">{(create.error as Error).message}</Notice>}
      <Button type="submit" busy={create.isPending} disabled={(level !== 'all' && !areaCode) || !programmes.length}>Create invite link</Button>
    </form>
  )
}

function PendingInvites({ programme, onLink }: { programme: string, onLink: (l: SharedLink) => void }) {
  const qc = useQueryClient()
  const invites = useTeamInvites(programme)
  const renew = useMutation({
    mutationFn: (id: number) => api<InviteResult>(`/team/invites/${id}/renew`, { method: 'POST' }),
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ['team'] })
      const link = toLink(r)
      if (link)
        onLink(link)
    },
  })
  const cancel = useMutation({
    mutationFn: (id: number) => api<null>(`/team/invites/${id}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['team'] }),
  })
  const rows = invites.data ?? []
  if (!invites.isLoading && !rows.length)
    return null
  return (
    <section aria-labelledby="pending-title" className="space-y-3">
      <h2 id="pending-title" className="text-lg">Waiting to join</h2>
      {(renew.error || cancel.error) && <Notice tone="bad" title="That did not work">{((renew.error || cancel.error) as Error).message}</Notice>}
      {invites.isLoading && <Skeleton className="h-16" />}
      <ul className="divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface">
        {rows.map((i: InviteInfo) => (
          <li key={i.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
            <div className="min-w-0 flex-1">
              <p className="font-semibold">{i.name}</p>
              <p className="text-sm text-muted">{`${ROLE_LABEL[i.role] ?? i.role}, ${i.area}`}</p>
              <p className="text-xs text-muted">
                {i.kind === 'reset' ? 'PIN reset link' : `Invited by ${i.invited_by}`}
                {i.status === 'expired' ? ', link expired' : `, link works until ${shortDate(i.expires_at.slice(0, 10), true)}`}
              </p>
            </div>
            {i.status === 'expired' && <Tag tone="warn">Expired</Tag>}
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" busy={renew.isPending && renew.variables === i.id} onClick={() => renew.mutate(i.id!)}>
                New link
                <span className="sr-only">{` for ${i.name}`}</span>
              </Button>
              <Button size="sm" variant="quiet" busy={cancel.isPending && cancel.variables === i.id} onClick={() => cancel.mutate(i.id!)}>
                Cancel
                <span className="sr-only">{` the invite for ${i.name}`}</span>
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Members({ programme, programmeName, onLink }: { programme: string, programmeName: string, onLink: (l: SharedLink) => void }) {
  const qc = useQueryClient()
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  useEffect(() => {
    const t = setTimeout(() => setQuery(q.trim()), 300)
    return () => clearTimeout(t)
  }, [q])
  // 25 at a time: a programme can have hundreds of people from the IMIS staff list.
  const [limit, setLimit] = useState(25)
  useEffect(() => setLimit(25), [programme, query])
  const members = useTeamMembers(programme, query, limit)
  const [confirm, setConfirm] = useState<number | null>(null)
  const reset = useMutation({
    mutationFn: (id: number) => api<InviteResult>(`/team/members/${id}/reset-link`, { method: 'POST' }),
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ['team'] })
      const link = toLink(r)
      if (link)
        onLink(link)
    },
  })
  const remove = useMutation({
    mutationFn: (id: number) => api<TeamMember>(`/team/members/${id}/programmes/${programme}`, { method: 'DELETE' }),
    onSuccess: () => {
      setConfirm(null)
      void qc.invalidateQueries({ queryKey: ['team'] })
    },
  })
  const data = members.data
  return (
    <section aria-labelledby="people-title" className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id="people-title" className="text-lg">
          People in
          {' '}
          {programmeName}
          {data && <span className="ml-2 text-sm font-normal text-muted">{data.total.toLocaleString('en-IN')}</span>}
        </h2>
        <div className="w-full sm:w-64">
          <Field label="Search by name or phone">
            {({ id, describedBy }) => <TextInput id={id} aria-describedby={describedBy} type="search" value={q} onChange={e => setQ(e.target.value)} className="h-10" />}
          </Field>
        </div>
      </div>
      {(reset.error || remove.error) && <Notice tone="bad" title="That did not work">{((reset.error || remove.error) as Error).message}</Notice>}
      {members.isLoading && <Skeleton className="h-40" />}
      {data && !data.members.length && <p className="text-sm text-muted">{query ? 'Nobody matches that search.' : 'Nobody here yet. Invite your team with the form.'}</p>}
      {data && data.members.length > 0 && (
        <ul aria-busy={members.isFetching || undefined} className="divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface">
          {data.members.map((m) => {
            const s = MEMBER_STATUS[m.status]
            return (
              <li key={m.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className="font-semibold">{m.name}</p>
                  <p className="text-sm text-muted">{`${ROLE_LABEL[m.role] ?? m.role}, ${m.area}${m.phone ? `, ${m.phone}` : ''}`}</p>
                </div>
                <Tag tone={s.tone}>{s.label}</Tag>
                {m.status === 'active' && (
                  <div className="flex gap-2">
                    <Button size="sm" variant="secondary" busy={reset.isPending && reset.variables === m.id} onClick={() => reset.mutate(m.id)}>
                      Reset PIN
                      <span className="sr-only">{` for ${m.name}`}</span>
                    </Button>
                    {confirm === m.id
                      ? (
                          <Button size="sm" variant="secondary" className="border-bad text-bad hover:border-bad" busy={remove.isPending} onClick={() => remove.mutate(m.id)}>
                            {`Remove from ${programmeName}`}
                          </Button>
                        )
                      : (
                          <Button size="sm" variant="quiet" onClick={() => setConfirm(m.id)}>
                            Remove
                            <span className="sr-only">{` ${m.name} from ${programmeName}`}</span>
                          </Button>
                        )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {data && data.total > data.members.length && (
        <div className="flex flex-wrap items-center gap-4">
          <Button variant="secondary" size="sm" busy={members.isFetching} onClick={() => setLimit(l => l + 50)}>Show more</Button>
          <p className="text-sm text-muted">{`Showing ${data.members.length} of ${data.total.toLocaleString('en-IN')}. Or search to find someone.`}</p>
        </div>
      )}
    </section>
  )
}

export default function TeamPage() {
  const { data: me, isLoading: meLoading } = useMe()
  const allowed = !!me?.can_manage_team
  const options = useTeamOptions(allowed)
  const search = useSearchParams()
  const pathname = usePathname()
  const programmes = options.data?.programmes ?? []
  const asked = search.get('programme') ?? ''
  const programme = programmes.some(p => p.code === asked) ? asked : programmes[0]?.code ?? ''
  const programmeName = programmes.find(p => p.code === programme)?.name ?? ''
  const [link, setLink] = useState<SharedLink | null>(null)
  const [added, setAdded] = useState<TeamMember | null>(null)
  const showLink = (l: SharedLink) => {
    setAdded(null)
    setLink(l)
  }

  const board = (
    <div className="space-y-4">
      {programmes.length > 1 && (
        <nav aria-label="Programmes" className="tabs-scroll -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
          <ul className="flex min-w-max gap-6 border-b border-board-line">
            {programmes.map(p => (
              <li key={p.code}>
                <Link
                  href={`${pathname}?programme=${p.code}`}
                  aria-current={p.code === programme ? 'page' : undefined}
                  className={cn('-mb-px block border-b-[3px] py-2.5 text-sm font-semibold', p.code === programme ? 'border-chalk text-board-ink' : 'border-transparent text-board-muted hover:text-board-ink')}
                >
                  {p.name}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      )}
      <h1 className="stretch-semi text-2xl font-bold text-board-ink">Team</h1>
      <p className="max-w-prose text-board-muted">
        Invite people, send a new link when someone forgets their PIN, and take people out when they leave.
      </p>
    </div>
  )

  if (!meLoading && !allowed) {
    return (
      <AppShell board={<h1 className="stretch-semi text-2xl font-bold text-board-ink">Team</h1>}>
        <Notice title="Only admins and programme leads look after teams">Ask your programme lead if someone needs an invite.</Notice>
      </AppShell>
    )
  }

  return (
    <AppShell board={board}>
      {options.error && <Notice tone="bad" title="The team could not load">{(options.error as Error).message}</Notice>}
      {(meLoading || options.isLoading) && <Skeleton className="h-64" />}
      {options.data && programme && (
        <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.5fr)]">
          <div className="space-y-4">
            {link
              ? <LinkPanel link={link} days={options.data.invite_days} onDone={() => setLink(null)} />
              : (
                  <section className="rounded-lg border border-line bg-surface p-5">
                    <InviteForm options={options.data} programme={programme} onLink={showLink} onAdded={setAdded} />
                  </section>
                )}
            {added && (
              <Notice tone="good" title={`${added.name} already signs in to Awaaz`}>
                {`No link needed: they now have ${programmeName} too, and will see it next time they open Awaaz.`}
              </Notice>
            )}
          </div>
          <div className="space-y-8">
            <PendingInvites programme={programme} onLink={showLink} />
            <Members programme={programme} programmeName={programmeName} onLink={showLink} />
          </div>
        </div>
      )}
    </AppShell>
  )
}
