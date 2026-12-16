import { expect, test } from '@playwright/test'
import { expectNoSeriousA11yIssues } from './helpers'

test('landing page explains the product and opens the demo', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Report a school visit by speaking, in Hindi, Kannada, Telugu or English.')
  await expect(page.locator('blockquote[lang="kn"]')).toBeVisible()
  await expect(page.getByText('Works in the demo')).toHaveCount(1)
  await page.getByRole('banner').getByRole('link', { name: 'Open the demo' }).click()
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Sign in to the demo')
})

test('security headers and a script nonce are sent', async ({ page }) => {
  const res = await page.goto('/')
  const h = res!.headers()
  expect(h['content-security-policy']).toContain("frame-ancestors 'none'")
  expect(h['content-security-policy']).toMatch(/script-src 'self' 'nonce-[^']+'/)
  expect(h['x-content-type-options']).toBe('nosniff')
  expect(h['x-frame-options']).toBe('DENY')
})

test('privacy page is reachable from the footer', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('contentinfo').getByRole('link', { name: 'Privacy' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Privacy')
  await expect(page.getByText('awaaz_session')).toBeVisible()
})

test('unknown pages show a helpful 404', async ({ page }) => {
  const res = await page.goto('/no-such-page')
  expect(res!.status()).toBe(404)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('This page does not exist')
})

test('robots keep signed-in pages out of search', async ({ request }) => {
  const txt = await (await request.get('/robots.txt')).text()
  expect(txt).toContain('Disallow: /dashboard')
  expect(txt).toContain('Sitemap:')
})

test('signed-in pages send visitors to sign in', async ({ page }) => {
  await page.goto('/dashboard/pbl/overview')
  await expect(page).toHaveURL(/\/login$/)
})

for (const path of ['/', '/privacy', '/login']) {
  test(`no serious accessibility problems on ${path}`, async ({ page }) => {
    await page.goto(path)
    await page.waitForLoadState('networkidle')
    await expectNoSeriousA11yIssues(page)
  })
}
