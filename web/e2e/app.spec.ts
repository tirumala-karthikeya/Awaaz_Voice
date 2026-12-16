import { expect, test } from '@playwright/test'
import { expectNoSeriousA11yIssues, signInAs } from './helpers'

test.beforeEach(async ({ page }) => {
  await page.goto('/')
})

test('a BRP sees only their own block', async ({ page }) => {
  await signInAs(page, 'BRP - Block A')
  await page.goto('/dashboard')
  // Two programmes, so they start on the combined view; open PBL.
  await expect(page).toHaveURL(/\/dashboard\/all\/overview$/)
  await page.getByRole('navigation', { name: 'Programmes' }).getByRole('link', { name: 'PBL' }).click()
  await expect(page).toHaveURL(/\/dashboard\/pbl\/overview$/)
  await expect(page.getByRole('banner')).toContainText('Block A')
  await expect(page.getByRole('table')).toBeVisible()
  await expect(page.getByRole('table')).not.toContainText('Block B')
})

test('leadership moves between programmes, views and periods', async ({ page }) => {
  await signInAs(page, 'Leadership')
  await page.goto('/dashboard')
  await expect(page.getByRole('heading', { level: 1 })).toBeAttached()
  await page.getByRole('navigation', { name: 'Programmes' }).getByRole('link', { name: 'STEP' }).click()
  await expect(page).toHaveURL(/\/dashboard\/step\/overview/)
  await page.getByRole('navigation', { name: /views/i }).getByRole('link', { name: /Improvement projects/ }).click()
  await expect(page).toHaveURL(/\/dashboard\/step\/mip/)
  await expect(page.getByText('Projects schools are working on')).toBeVisible()

  const footer = page.getByText(/^Showing /)
  const before = await footer.textContent()
  await page.getByLabel('Period').selectOption({ label: 'Last 30 days' })
  await expect(footer).not.toHaveText(before!)
  await expect(page).toHaveTitle('STEP: Improvement projects | Awaaz')
  await page.waitForLoadState('networkidle')
  await expectNoSeriousA11yIssues(page)
})

test('a chart can be read as a table', async ({ page }) => {
  await signInAs(page, 'Leadership')
  await page.goto('/dashboard/pbl/overview')
  const toggle = page.getByRole('button', { name: 'Show table' }).first()
  await toggle.click()
  await expect(page.getByRole('button', { name: 'Show chart' }).first()).toHaveAttribute('aria-pressed', 'true')
})

test('a CRP saves a visit report; follow-up questions appear only when they apply', async ({ page }) => {
  await signInAs(page, 'CRP - Cluster G1')
  await page.goto('/report')
  await page.getByText('CRP school visit', { exact: true }).click()
  await page.locator('#school').selectOption({ index: 1 })
  await page.getByLabel('Questions in').selectOption('en')
  await page.getByText('Fill the form').click()

  const form = page.locator('form[lang="en"]')
  await expect(form.getByLabel(/Observation score/)).toHaveCount(0)
  await form.getByLabel(/Classrooms observed/).fill('3')
  await expect(form.getByLabel(/Observation score/)).toBeVisible()
  await form.getByLabel(/Observation score/).fill('3')

  await expect(form.getByLabel(/Agreed next steps/)).toHaveCount(0)
  await form.getByRole('group', { name: /Discussion with head teacher/ }).getByText('Yes').click()
  await form.getByLabel(/Agreed next steps/).fill('Start a daily reading period')

  await expectNoSeriousA11yIssues(page)
  await form.getByRole('button', { name: 'Save report' }).click()
  await expect(page.getByText('Report saved')).toBeVisible()
})

test('missing answers are explained next to each question', async ({ page }) => {
  await signInAs(page, 'CRP - Cluster G1')
  await page.goto('/report')
  await page.getByText('CRP school visit', { exact: true }).click()
  await page.locator('#school').selectOption({ index: 1 })
  await page.getByLabel('Questions in').selectOption('en')
  await page.getByText('Fill the form').click()
  await page.getByRole('button', { name: 'Save report' }).click()
  await expect(page.getByRole('alert').filter({ hasText: 'questions need an answer' })).toBeVisible()
  await expect(page.getByLabel(/Classrooms observed/)).toHaveAttribute('aria-invalid', 'true')
})

test('a Telugu-speaking CRP gets the questions in Telugu and saves a report', async ({ page }) => {
  await signInAs(page, 'CRP - Cluster G2')
  await page.goto('/report')
  await page.getByText('CRP school visit', { exact: true }).click()
  await page.locator('#school').selectOption({ index: 1 })
  await expect(page.getByLabel('Questions in')).toHaveValue('te')
  await page.getByText('Fill the form').click()

  const form = page.locator('form[lang="te"]')
  await form.getByLabel(/చూసిన తరగతులు/).fill('2')
  await form.getByLabel(/పరిశీలన స్కోరు/).fill('3')
  await form.getByRole('group', { name: /ప్రధానోపాధ్యాయులతో చర్చ/ }).getByText('కాదు').click()
  await expect(form.getByLabel(/అంగీకరించిన తదుపరి చర్యలు/)).toHaveCount(0)
  await expectNoSeriousA11yIssues(page)
  await form.getByRole('button', { name: 'నివేదిక సేవ్ చేయండి' }).click()
  await expect(page.getByText('Report saved')).toBeVisible()
})

test('Sign out ends the session and opens the home page', async ({ page }) => {
  await signInAs(page, 'Leadership')
  await page.goto('/dashboard/pbl/overview')
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Report a school visit by speaking')
  await page.goto('/dashboard')
  await expect(page).toHaveURL(/\/login/)
})
