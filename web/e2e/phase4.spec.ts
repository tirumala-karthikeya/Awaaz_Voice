import { expect, test } from '@playwright/test'
import { expectNoSeriousA11yIssues, signInAs } from './helpers'

test.beforeEach(async ({ page }) => {
  await page.goto('/')
})

test('a suggested question is answered without the AI, and typing is switched off', async ({ page }) => {
  await signInAs(page, 'Programme lead - Bihar')
  await page.goto('/ask?programme=pbl')
  await expect(page.getByRole('heading', { name: 'Ask about your programmes' })).toBeVisible()

  // No AI key in tests: the question box says why it is off.
  await expect(page.getByLabel('Your question')).toBeDisabled()
  await expect(page.getByText(/suggested questions below work without it/)).toBeVisible()

  await page.getByRole('button', { name: 'Which blocks have the fewest schools running PBL?' }).click()
  const answer = page.getByRole('article').first()
  await expect(answer).toContainText(/is lowest on/)
  await expect(answer.getByRole('table')).toBeVisible()
  await expect(answer).toContainText('How this was answered')
  await expect(answer.getByText('AI picked the measure')).toHaveCount(0)

  await page.getByRole('button', { name: 'Which schools need a BRP follow-up?' }).click()
  await expect(page.getByRole('article')).toHaveCount(2)
  await expect(page.getByRole('article').first().getByRole('heading', { name: /to follow up/ })).toBeVisible()

  await page.getByRole('article').first().getByRole('link', { name: 'Open this on the dashboard' }).click()
  await expect(page).toHaveURL(/\/dashboard\/pbl\/brp_visits/)
  await page.goBack()
  await page.waitForLoadState('networkidle')
  await expectNoSeriousA11yIssues(page)
})

test('the dashboard links to Ask for its programme', async ({ page }) => {
  await signInAs(page, 'Leadership')
  await page.goto('/dashboard/step/overview')
  await page.getByRole('link', { name: 'Ask a question' }).click()
  await expect(page).toHaveURL(/\/ask\?programme=step/)
  await expect(page.getByRole('button', { name: 'Which STEM labs need follow-up?' })).toBeVisible()
})

test('a BRP drafts a summary, edits it, checks it and deletes it', async ({ page }) => {
  await signInAs(page, 'BRP - Block A')
  await page.goto('/summaries')
  await expect(page.getByRole('heading', { name: 'Draft a summary' })).toBeVisible()
  await page.getByLabel('Period').selectOption({ label: 'Last 90 days' })
  await page.getByRole('button', { name: 'Draft a summary' }).click()

  await expect(page).toHaveURL(/\/summaries\/\d+/)
  await expect(page.getByRole('heading', { level: 1 })).toContainText('PBL summary, Block A')
  await expect(page.getByText(/Written from the dashboard figures/).first()).toBeVisible()
  await expect(page.getByText('Sample data').first()).toBeVisible()

  // Edit the first section.
  const edit = page.getByRole('button', { name: /^Edit / }).first()
  await edit.click()
  const box = page.getByRole('textbox').first()
  await box.fill('Sessions ran in most schools this period.\n- Checked with the cluster team.')
  await page.getByRole('button', { name: 'Save section' }).click()
  await expect(page.getByText('Checked with the cluster team.')).toBeVisible()

  // The markdown download carries the edit.
  const md = await page.request.get(page.url().replace('/summaries/', '/api/v1/summaries/') + '/markdown')
  expect(md.ok()).toBeTruthy()
  expect(await md.text()).toContain('Checked with the cluster team.')

  await page.getByRole('button', { name: 'Mark as checked' }).click()
  await expect(page.getByRole('button', { name: 'Edit again' })).toBeVisible()
  await expect(page.getByRole('button', { name: /^Edit (?!again)/ })).toHaveCount(0)
  await page.waitForLoadState('networkidle')
  await expectNoSeriousA11yIssues(page)

  await page.goto('/summaries')
  await expect(page.getByRole('link', { name: /PBL summary, Block A/ }).first()).toBeVisible()
  await expect(page.getByText('Checked', { exact: true }).first()).toBeVisible()
  // Let the draft button finish fading in from disabled before checking contrast.
  await expect(page.getByRole('button', { name: 'Draft a summary' })).toBeEnabled()
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(300)
  await expectNoSeriousA11yIssues(page)

  await page.getByRole('link', { name: /PBL summary, Block A/ }).first().click()
  page.once('dialog', d => void d.accept())
  await page.getByRole('button', { name: 'Delete summary' }).click()
  await expect(page).toHaveURL(/\/summaries$/)
})

test('a teacher sees Ask but not Summaries, and cannot draft one', async ({ page }) => {
  await signInAs(page, 'Head teacher - one PBL school')
  await page.goto('/ask')
  const nav = page.getByRole('navigation', { name: 'Main' })
  await expect(nav.getByRole('link', { name: 'Ask' })).toBeVisible()
  await expect(nav.getByRole('link', { name: 'Summaries' })).toHaveCount(0)
  const res = await page.request.post('/api/v1/summaries', { data: { programme: 'pbl', period: '30d', area: '' }, headers: { Origin: new URL(page.url()).origin } })
  expect(res.status()).toBe(403)
})

test('a teacher can ask about their own school', async ({ page }) => {
  await signInAs(page, 'Teacher - PBL only')
  await page.goto('/ask')
  await page.getByRole('button', { name: 'What is the average PBL assessment score?' }).click()
  await expect(page.getByRole('article').first()).toContainText('How this was answered')
  await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Summaries' })).toHaveCount(0)
})

test('the corner Ask panel answers on any page and keeps the conversation', async ({ page }) => {
  await signInAs(page, 'Leadership')
  await page.goto('/dashboard/pbl/overview')
  const launcher = page.locator('button[aria-haspopup="dialog"]', { hasText: 'Ask' })
  await launcher.click()
  const panel = page.getByRole('dialog', { name: /Ask about/ })
  await expect(panel).toBeVisible()
  // It starts on the programme of the dashboard you are on.
  await expect(panel.getByLabel('Programme')).toHaveValue('pbl')
  await expect(panel.getByLabel('Your question')).toBeDisabled()

  await panel.getByRole('button', { name: 'Which blocks have the fewest schools running PBL?' }).click()
  await expect(panel).toContainText(/is lowest on/)
  await expect(panel.getByRole('table')).toBeVisible()
  await expect(panel.getByRole('link', { name: 'Open this on the dashboard' })).toBeVisible()
  await page.waitForTimeout(300)
  await expectNoSeriousA11yIssues(page)

  await page.keyboard.press('Escape')
  await expect(panel).toHaveCount(0)
  await expect(launcher).toBeFocused()

  // Moving to another dashboard keeps the conversation and follows the programme.
  await page.getByRole('navigation', { name: 'Programmes' }).getByRole('link', { name: 'STEP', exact: true }).click()
  await expect(page).toHaveURL(/\/dashboard\/step\//)
  await launcher.click()
  await expect(panel).toContainText(/is lowest on/)
  await expect(panel.getByLabel('Programme')).toHaveValue('step')
})

test('the corner Ask panel stays out of the way on Ask and the report form', async ({ page }) => {
  await signInAs(page, 'Leadership')
  for (const path of ['/ask', '/report']) {
    await page.goto(path)
    await page.waitForLoadState('networkidle')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expect(page.locator('button[aria-haspopup="dialog"]', { hasText: 'Ask' })).toHaveCount(0)
  }
})

test('leadership is told who sends reports and can try as one of them', async ({ page }) => {
  await signInAs(page, 'Leadership')
  await page.goto('/report')
  await page.getByText('STEP', { exact: true }).click()
  await expect(page.getByText(/Leadership does not send reports in STEP/)).toBeVisible()
  await expect(page.getByRole('heading', { name: 'School' })).toHaveCount(0)
  await page.waitForLoadState('networkidle')
  await expectNoSeriousA11yIssues(page)
  await page.getByRole('button', { name: /CRP - Cluster G1/ }).click()
  await expect(page).toHaveURL(/\/report\?programme=step/)
  await expect(page.getByRole('heading', { name: 'How do you want to send it?' })).toBeVisible()
  await expect(page.getByRole('radio', { name: /Fill the form/ })).toBeVisible()
})

test('the corner Ask panel offers a voice call when it is set up, and says why one cannot start', async ({ page }) => {
  // The e2e server has no LiveKit, so pretend the live call is set up and the server then refuses it.
  await page.route('**/api/v1/system/features', async (route) => {
    const res = await route.fetch()
    const on = { en: true, hi: true, kn: true, te: true }
    await route.fulfill({ response: res, json: { ...(await res.json()), ask_ai: true, ask_call: on } })
  })
  await page.route('**/api/v1/calls/ask', route => route.fulfill({
    status: 503,
    json: { detail: 'The live call is not set up on this server yet. Type your question instead.' },
  }))
  await signInAs(page, 'Leadership')
  await page.goto('/dashboard/step/overview')
  await page.locator('button[aria-haspopup="dialog"]', { hasText: 'Ask' }).click()
  const panel = page.getByRole('dialog', { name: /Ask about/ })
  const talk = panel.getByRole('button', { name: 'Talk' })
  await expect(talk).toBeVisible()
  await expect(panel.getByLabel('Your question')).toBeEnabled()
  await page.waitForTimeout(300)
  await expectNoSeriousA11yIssues(page)
  await talk.click()
  await expect(panel.getByRole('alert')).toHaveText(/not set up on this server yet/)
  await expect(talk).toBeVisible() // back to idle: try again or type
})

test('the corner Ask panel has no Talk button without the live call', async ({ page }) => {
  await signInAs(page, 'Leadership')
  await page.goto('/dashboard/step/overview')
  await page.locator('button[aria-haspopup="dialog"]', { hasText: 'Ask' }).click()
  await expect(page.getByRole('dialog', { name: /Ask about/ }).getByLabel('Your question')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Talk' })).toHaveCount(0)
})
