'use client'

import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { api, qs } from './api'
import type { AreaOption, Dashboard, Features, Geography, InviteInfo, Lang, Me, Nav, ReportDetail, ReportRow, School, Senders, Suggestion, Summary, SummaryItem, TeamMember, TeamOptions, Template } from './types'

/** All server reads in one place, so pages only deal with UI. */

export const useMe = () => useQuery({ queryKey: ['me'], queryFn: () => api<Me>('/auth/me') })

export const useNav = () => useQuery({ queryKey: ['nav'], queryFn: () => api<Nav>('/programmes') })

export const useGeography = (programme: string) => useQuery({
  queryKey: ['geo', programme],
  queryFn: () => api<Geography>(`/geography${qs({ programme })}`),
})

export const useDashboard = (programme: string, view: string, filters: { block?: string, cluster?: string, from: string, to: string }) => useQuery({
  queryKey: ['dashboard', programme, view, filters],
  queryFn: () => api<Dashboard>(`/dashboard/${programme}/${view}${qs(filters)}`),
  // keep the last render on screen while a new slice loads (no layout jump)
  placeholderData: keepPreviousData,
})

export const useTemplates = (programme: string, lang: Lang) => useQuery({
  queryKey: ['templates', programme, lang],
  queryFn: () => api<Template[]>(`/templates${qs({ programme, lang })}`),
  enabled: !!programme,
})

export const useSenders = (programme: string, enabled: boolean) => useQuery({
  queryKey: ['senders', programme],
  queryFn: () => api<Senders>(`/templates/senders${qs({ programme })}`),
  enabled: enabled && !!programme,
})

export const useSchools = (programme: string) => useQuery({
  queryKey: ['schools', programme],
  queryFn: () => api<School[]>(`/schools${qs({ programme, limit: '200' })}`),
  enabled: !!programme,
})

// 404 when the API has demo sign-in off: no retry, the login page just leaves the list out.
export const useDemoUsers = () => useQuery({ queryKey: ['demo-users'], queryFn: () => api<Me[]>('/auth/demo-users'), retry: false })

export const useFeatures = () => useQuery({
  queryKey: ['features'],
  queryFn: () => api<Features>('/system/features'),
  staleTime: 5 * 60_000,
})

/** Reports from schools in the person's area, e.g. those waiting for review. */
export const useAreaReports = (filters: { status?: string, programme?: string }, enabled = true) => useQuery({
  queryKey: ['area-reports', filters],
  queryFn: () => api<ReportRow[]>(`/submissions${qs({ mine: 'false', limit: '100', ...filters })}`),
  enabled,
})

export const useReport = (id: number, lang?: Lang) => useQuery({
  queryKey: ['report', id, lang],
  queryFn: () => api<ReportDetail>(`/submissions/${id}${qs({ lang })}`),
})

export const useSuggestions = (programme: string) => useQuery({
  queryKey: ['ask-suggestions', programme],
  queryFn: () => api<{ ai: boolean, suggestions: Suggestion[] }>(`/ask/suggestions${qs({ programme })}`),
  enabled: !!programme,
  staleTime: 5 * 60_000,
})

export const useSummaries = () => useQuery({ queryKey: ['summaries'], queryFn: () => api<SummaryItem[]>('/summaries') })

export const useSummary = (id: number) => useQuery({ queryKey: ['summary', id], queryFn: () => api<Summary>(`/summaries/${id}`) })

// ---- team (admins and programme leads)
export const useTeamOptions = (enabled: boolean) => useQuery({
  queryKey: ['team', 'options'],
  queryFn: () => api<TeamOptions>('/team/options'),
  enabled,
})
export const useTeamMembers = (programme: string, q: string, limit: number) => useQuery({
  queryKey: ['team', 'members', programme, q, limit],
  queryFn: () => api<{ total: number, members: TeamMember[] }>(`/team/members${qs({ programme, q, limit: String(limit) })}`),
  enabled: !!programme,
  placeholderData: keepPreviousData,
})
export const useTeamInvites = (programme: string) => useQuery({
  queryKey: ['team', 'invites', programme],
  queryFn: () => api<InviteInfo[]>(`/team/invites${qs({ programme })}`),
  enabled: !!programme,
})
export const useAreas = (level: string, programme: string, q: string) => useQuery({
  queryKey: ['team', 'areas', level, programme, q],
  queryFn: () => api<AreaOption[]>(`/team/areas${qs({ level, programme, q })}`),
  enabled: !!programme && !!level && level !== 'all',
  placeholderData: keepPreviousData,
})
