import { describe, expect, it } from 'vitest'
import { humanize, reportByline, shortDate } from '../format'

describe('shortDate', () => {
  it('writes day before month', () => {
    expect(shortDate('2026-12-08')).toBe('8 Dec')
    expect(shortDate('2026-12-08', true)).toBe('8 Dec 2026')
  })
  it('leaves anything else alone', () => {
    expect(shortDate('soon')).toBe('soon')
  })
})

describe('reportByline', () => {
  it('reads as a sentence with the right article', () => {
    expect(reportByline({ channel: 'voice', role: 'teacher', block: 'Block F' })).toBe('Voice note from a teacher in Block F')
    expect(reportByline({ channel: 'form', role: 'crp', block: '' })).toBe('Form from a CRP')
    expect(reportByline({ channel: 'call', role: 'admin', block: 'Block A' })).toBe('AI call from an admin in Block A')
  })
})

describe('humanize', () => {
  it('shows answers as people read them', () => {
    expect(humanize(true)).toBe('Yes')
    expect(humanize(false)).toBe('No')
    expect(humanize('not_started')).toBe('Not started')
    expect(humanize(['maths', 'science_lab'])).toBe('Maths, Science lab')
    expect(humanize(3)).toBe('3')
  })
})

describe('fieldAnswer', () => {
  it('formats dates and uses the form’s own words for choices', async () => {
    const { fieldAnswer } = await import('../format')
    expect(fieldAnswer({ type: 'date' }, '2026-12-08')).toBe('8 Dec 2026')
    expect(fieldAnswer({ type: 'choice', option_texts: { science: 'विज्ञान' } }, 'science')).toBe('विज्ञान')
    expect(fieldAnswer({ type: 'multi_choice', option_texts: { a: 'One' } }, ['a', 'b_c'])).toBe('One, B c')
    expect(fieldAnswer({ type: 'boolean' }, true)).toBe('Yes')
    expect(fieldAnswer({ type: 'text' }, '')).toBe('—')
  })
})

describe('dayHeading', () => {
  it('says Today and Yesterday, then the date', async () => {
    const { dayHeading } = await import('../format')
    const now = new Date(2026, 11, 8, 10)
    expect(dayHeading('2026-12-08', now)).toBe('Today')
    expect(dayHeading('2026-12-07', now)).toBe('Yesterday')
    expect(dayHeading('2026-12-06', now)).toBe('6 Dec')
    expect(dayHeading('2025-12-06', now)).toBe('6 Dec 2025')
  })
})
