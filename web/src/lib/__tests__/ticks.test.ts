import { describe, expect, it } from 'vitest'
import { niceTicks } from '@/components/charts'

describe('niceTicks', () => {
  it('always reaches the largest value', () => {
    const t = niceTicks(0, 815)
    expect(t[0]).toBe(0)
    expect(t[t.length - 1]).toBeGreaterThanOrEqual(815)
  })
  it('uses round steps', () => {
    expect(niceTicks(0, 100)).toEqual([0, 25, 50, 75, 100])
  })
  it('starts at or below the smallest value', () => {
    const t = niceTicks(2.1, 2.9)
    expect(t[0]).toBeLessThanOrEqual(2.1)
    expect(t[t.length - 1]).toBeGreaterThanOrEqual(2.9)
  })
})
