import { describe, expect, it } from 'vitest'
import { periodRange } from '../period'

const today = new Date(2026, 11, 8) // 8 Dec 2026, local time

describe('periodRange', () => {
  it('counts today in the last 30 days', () => {
    expect(periodRange('30d', today)).toEqual({ from: '2026-11-09', to: '2026-12-08' })
  })
  it('crosses month and year ends for 90 days', () => {
    expect(periodRange('90d', today)).toEqual({ from: '2026-09-10', to: '2026-12-08' })
  })
  it('starts this month on the 1st', () => {
    expect(periodRange('month', today)).toEqual({ from: '2026-12-01', to: '2026-12-08' })
  })
})
