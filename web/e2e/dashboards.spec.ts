import { expect, test } from '@playwright/test'
import { expectNoSeriousA11yIssues, signInAs } from './helpers'

test.beforeEach(async ({ page }) => {
  await page.goto('/')
})

const TABS: [string, string, string][] = [
  ['step', 'Indicators', 'Indicators by block'],
  ['step', 'Cluster & CRP visits', 'CRP visits by block'],
  ['step', 'STEM labs', 'STEM labs by block'],
  ['pbl', 'Sessions', 'Sessions by block'],
  ['pbl', 'BRP visits & observations', 'BRP visits by block'],
  ['pbl', 'Assessments', 'Assessments by block'],
  ['shikshagraha', 'Districts', 'Districts at a glance'],
]

test('every programme tab has its own view', async ({ page }) => {
  test.setTimeout(90_000)
  await signInAs(page, 'Leadership')
  for (const [programme, tab, table] of TABS) {
    await page.goto(`/dashboard/${programme}/overview`)
    await page.getByRole('navigation', { name: /views/i }).getByRole('link', { name: tab, exact: true }).click()
    await expect(page.getByRole('heading', { name: table })).toBeVisible()
    await expect(page.locator('section[aria-labelledby^="chart-"]')).toHaveCount(2)
    await expect(page.getByRole('heading', { name: /to follow up|that are stuck/ })).toBeVisible()
    await expect(page.getByText('No report type feeds this view')).toHaveCount(0)
  }
  await page.waitForLoadState('networkidle')
  await expectNoSeriousA11yIssues(page)
})

test('leadership drills from block to cluster to school, and Back climbs out', async ({ page }) => {
  await signInAs(page, 'Leadership')
  await page.goto('/dashboard/step/cluster_visits')
  await page.getByRole('button', { name: 'Show only Block G' }).click()
  await expect(page).toHaveURL(/\?block=/)
  await expect(page.getByRole('heading', { name: 'Clusters in Block G' })).toBeVisible()
  await expect(page.getByLabel('Cluster', { exact: true })).toBeVisible()

  await page.getByRole('button', { name: 'Show only Cluster G1' }).click()
  await expect(page).toHaveURL(/cluster=/)
  const table = page.getByRole('table')
  await expect(page.getByRole('heading', { name: 'Schools in Cluster G1' })).toBeVisible()
  await expect(table).toContainText('Govt. Higher Primary School G1-01')
  await expect(table.getByRole('button')).toHaveCount(0) // schools are the last level
  await expect(page.getByText(/Cluster G1 only\./)).toBeVisible()

  await page.goBack()
  await expect(page.getByRole('heading', { name: 'Clusters in Block G' })).toBeVisible()
  await page.getByLabel('Block', { exact: true }).selectOption({ label: 'All blocks' })
  await expect(page.getByRole('heading', { name: 'CRP visits by block' })).toBeVisible()
})

test('a school to follow up opens the report that raised it', async ({ page }) => {
  await signInAs(page, 'Leadership')
  await page.goto('/dashboard/step/stem_labs')
  const list = page.locator('section[aria-labelledby="follow-up-title"]')
  await expect(list.getByRole('heading', { name: 'Labs to follow up' })).toBeVisible()
  const first = list.getByRole('listitem').first()
  await expect(first).toContainText('Equipment problem:')
  const school = await first.getByRole('link').textContent()
  await first.getByRole('link').click()
  await expect(page).toHaveURL(/\/reports\/\d+$/)
  await expect(page.getByRole('heading', { level: 1 })).toContainText(school!)
  await expect(page.getByText('Equipment working').first()).toBeVisible()
})

test('a BRP starts at the clusters of their block', async ({ page }) => {
  await signInAs(page, 'BRP - Block A')
  await page.goto('/dashboard/pbl/brp_visits')
  await expect(page.getByRole('heading', { name: 'Clusters in Block A' })).toBeVisible()
  await expect(page.getByLabel('Block', { exact: true })).toHaveCount(0)
  await page.getByLabel('Cluster', { exact: true }).selectOption({ label: 'Cluster A2' })
  await expect(page.getByRole('heading', { name: 'Schools in Cluster A2' })).toBeVisible()
  const places = await page.locator('section[aria-labelledby="follow-up-title"] li').allTextContents()
  expect(places.length).toBeGreaterThan(0)
  expect(places.every(t => t.includes('Cluster A2, Block A'))).toBe(true)
})

test('the signed-in app links back to the home page', async ({ page }) => {
  await signInAs(page, 'Leadership')
  await page.goto('/dashboard/all/overview')
  await expect(page.getByRole('heading', { name: 'Reports by month' })).toBeVisible()
  await page.getByRole('navigation', { name: 'About Awaaz' }).getByRole('link', { name: 'Awaaz home page' }).click()
  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Report a school visit by speaking')
})

test('a programme with no reports yet says so, instead of showing zeros', async ({ page }) => {
  await signInAs(page, 'Leadership')
  // The e2e database has sample reports, so answer as a programme that has just been set up.
  await page.route('**/api/v1/dashboard/step/cluster_visits**', async (route) => {
    const d = await (await route.fetch()).json()
    await route.fulfill({ json: { ...d, has_reports: false, latest: [], attention: null } })
  })
  await page.goto('/dashboard/step/cluster_visits')
  await expect(page.getByText('No reports yet')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Waiting for the first report' })).toBeVisible()
  await expect(page.getByText('CRP school visit', { exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Add a report' })).toHaveAttribute('href', '/report')
  // no zeros, red "needs support" rows or filters for something that has not started
  await expect(page.getByRole('group', { name: 'Filters' })).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'CRP visits by block' })).toHaveCount(0)
  // the other tabs are still there to move between
  await expect(page.getByRole('navigation', { name: /views/i }).getByRole('link', { name: 'STEM labs' })).toBeVisible()
  await expectNoSeriousA11yIssues(page)
})
