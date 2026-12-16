import { describe, expect, it } from 'vitest'
import { isActive } from '../flow'

describe('isActive (mirrors the server flow engine)', () => {
  it('always shows a field with no condition', () => {
    expect(isActive({ show_if: undefined }, {})).toBe(true)
  })

  it('hides a follow-up until its trigger is answered', () => {
    const f = { show_if: { field: 'lab_used', op: '==', value: true } } as const
    expect(isActive(f, {})).toBe(false)
    expect(isActive(f, { lab_used: '' })).toBe(false)
    expect(isActive(f, { lab_used: false })).toBe(false)
    expect(isActive(f, { lab_used: true })).toBe(true)
  })

  it('compares numbers for ordering operators', () => {
    const f = { show_if: { field: 'score', op: '<', value: 2 } } as const
    expect(isActive(f, { score: 1 })).toBe(true)
    expect(isActive(f, { score: '1' })).toBe(true)
    expect(isActive(f, { score: 3 })).toBe(false)
  })
})
