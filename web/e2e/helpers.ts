import AxeBuilder from '@axe-core/playwright'
import { expect, type Page } from '@playwright/test'

type DemoUser = { id: number, demo_label: string }

/** Sign in as the demo user whose label contains `label`, the same way the login page does. */
export async function signInAs(page: Page, label: string) {
  const base = new URL(page.url() === 'about:blank' ? 'http://localhost:3217' : page.url()).origin
  const users = await (await page.request.get(`${base}/api/v1/auth/demo-users`)).json() as DemoUser[]
  const user = users.find(u => u.demo_label.includes(label))
  if (!user)
    throw new Error(`No demo user labelled ${label}`)
  const res = await page.request.post(`${base}/api/v1/auth/demo-login`, { data: { user_id: user.id }, headers: { Origin: base } })
  expect(res.ok()).toBeTruthy()
}

/** WCAG 2.2 A/AA checks. Serious and critical problems fail the test. */
export async function expectNoSeriousA11yIssues(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze()
  const bad = results.violations.filter(v => v.impact === 'serious' || v.impact === 'critical')
  expect(bad.map(v => `${v.id}: ${v.help} (${v.nodes.length}) at ${v.nodes.map(n => `${n.target.join(' ')}: ${n.failureSummary ?? ''} ${n.html.slice(0, 160)}`).join('; ')}`)).toEqual([])
}
