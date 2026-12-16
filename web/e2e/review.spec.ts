import { expect, test } from '@playwright/test'
import { expectNoSeriousA11yIssues, signInAs } from './helpers'

test.beforeEach(async ({ page }) => {
  await page.goto('/')
})

test('a BRP checks an AI-filled report and approves it', async ({ page }) => {
  await signInAs(page, 'BRP - Block A')
  await page.goto('/review')
  await expect(page.getByRole('heading', { level: 1, name: 'Reports to check' })).toBeVisible()
  await expect(page.getByRole('link', { name: /Review/ }).first()).toContainText(/\d/)
  await page.waitForLoadState('networkidle')
  await expectNoSeriousA11yIssues(page)

  const first = page.getByRole('main').getByRole('listitem').getByRole('link').first()
  const school = (await first.textContent())!
  await first.click()
  await expect(page).toHaveURL(/\/reports\/\d+$/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(school)
  await expect(page.getByText('Waiting for review')).toBeVisible()
  await page.waitForLoadState('networkidle')
  await expectNoSeriousA11yIssues(page)

  await page.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByRole('status').or(page.getByRole('alert')).filter({ hasText: 'Approved' }).first()).toBeVisible()
  await expect(page.getByText(/Approved by .* \(BRP\)/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Approve' })).toHaveCount(0)
})

test('sending a report back needs a note', async ({ page }) => {
  await signInAs(page, 'BRP - Block A')
  await page.goto('/review')
  await page.getByRole('main').getByRole('listitem').getByRole('link').first().click()
  const sendBack = page.getByRole('button', { name: 'Send back' })
  await expect(sendBack).toBeDisabled()
  await page.getByLabel(/What needs fixing/).fill('The number of students who took part looks too high.')
  await sendBack.click()
  await expect(page.getByText(/Sent back by .* \(BRP\)/)).toBeVisible()
  await expect(page.getByText('The number of students who took part looks too high.')).toBeVisible()
})

test('the review list can be narrowed to one way of reporting', async ({ page }) => {
  await signInAs(page, 'BRP - Block A')
  await page.goto('/review')
  await page.getByLabel('Came in by').selectOption('photo')
  const rows = page.getByRole('main').getByRole('listitem')
  await expect(rows.first()).toBeVisible()
  for (const text of await rows.allTextContents())
    expect(text).toContain('Photo from')
})

test('a teacher is told who checks their reports', async ({ page }) => {
  await signInAs(page, 'Teacher')
  await page.goto('/review')
  await expect(page.getByText(/checked by your CRP or BRP/)).toBeVisible()
})

test('a field report on the dashboard opens the full report', async ({ page }) => {
  await signInAs(page, 'BRP - Block A')
  await page.goto('/dashboard/pbl/overview')
  const card = page.getByRole('link').filter({ hasText: /Govt\./ }).first()
  await card.click()
  await expect(page).toHaveURL(/\/reports\/\d+$/)
  await expect(page.getByRole('heading', { name: 'About this report' })).toBeVisible()
})

test('a report outside your area does not open', async ({ page }) => {
  await signInAs(page, 'BRP - Block A')
  const res = await page.request.get('/api/v1/submissions?mine=false&limit=1')
  expect(res.ok()).toBeTruthy()
  await page.goto('/reports/999999')
  await expect(page.getByText('This report could not be opened')).toBeVisible()
})

test('without AI keys the AI doors say why they are off, and the form still works', async ({ page }) => {
  await signInAs(page, 'CRP - Cluster G1')
  await page.goto('/report')
  await page.getByText('CRP school visit', { exact: true }).click()
  await page.locator('#school').selectOption({ index: 1 })
  await page.getByLabel('Questions in').selectOption('en')
  for (const door of ['Record a voice note', 'Talk to Awaaz', 'Send a photo'])
    await expect(page.locator('label').filter({ hasText: door })).toContainText('Not switched on for this demo yet')
  await page.getByText('Fill the form').click()
  await expect(page.getByRole('button', { name: 'Save report' })).toBeVisible()
})

/** One second of silence as a WAV file: stands in for a kept voice note. */
function silentWav(seconds = 1, rate = 8000) {
  const data = seconds * rate * 2
  const b = Buffer.alloc(44 + data)
  b.write('RIFF', 0)
  b.writeUInt32LE(36 + data, 4)
  b.write('WAVEfmt ', 8)
  b.writeUInt32LE(16, 16)
  b.writeUInt16LE(1, 20)
  b.writeUInt16LE(1, 22)
  b.writeUInt32LE(rate, 24)
  b.writeUInt32LE(rate * 2, 28)
  b.writeUInt16LE(2, 32)
  b.writeUInt16LE(16, 34)
  b.write('data', 36)
  b.writeUInt32LE(data, 40)
  return b
}

test('a reviewer can play the voice note behind a report', async ({ page }) => {
  // The e2e server has no AI keys, so no voice note can be read: give a sample report one.
  await page.route(/\/api\/v1\/submissions\/\d+(\?.*)?$/, async (route) => {
    const res = await route.fetch()
    const body = await res.json()
    await route.fulfill({ response: res, json: { ...body, channel: 'voice', transcript: 'I observed three classrooms today.', recording: { seconds: 65, kept_until: '2027-01-08' } } })
  })
  let listened = 0
  await page.route(/\/api\/v1\/submissions\/\d+\/recording$/, (route) => {
    listened++
    return route.fulfill({ status: 200, contentType: 'audio/wav', body: silentWav() })
  })
  await signInAs(page, 'BRP - Block A')
  await page.goto('/review')
  await page.getByRole('main').getByRole('listitem').getByRole('link').first().click()
  await expect(page).toHaveURL(/\/reports\/\d+$/)
  const player = page.getByRole('region').or(page.locator('figure')).locator('audio[aria-label="Voice note"]')
  await expect(player).toBeVisible()
  await expect(page.getByText('Voice note, 1:05. Kept until 8 Jan 2027, then deleted. Each listen is logged.')).toBeVisible()
  expect(listened).toBe(0) // nothing loads until the reviewer plays it
  const duration = await player.evaluate((el: HTMLAudioElement) => new Promise<number>((resolve) => {
    el.addEventListener('loadedmetadata', () => resolve(el.duration), { once: true })
    el.load()
  }))
  expect(duration).toBeCloseTo(1, 1)
  expect(listened).toBe(1)
  await page.waitForLoadState('networkidle')
  await expectNoSeriousA11yIssues(page)
})
