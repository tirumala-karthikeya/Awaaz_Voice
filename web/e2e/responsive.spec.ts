import { expect, test } from '@playwright/test'
import { signInAs } from './helpers'

const WIDTHS = [375, 390, 430, 768, 1024, 1280, 1440, 1920]
const PAGES: string[] = ['/', '/privacy', '/login', '/dashboard/pbl/overview', '/dashboard/step/mip', '/report',
  '/dashboard/step/cluster_visits', '/dashboard/pbl/assessments', '/dashboard/shikshagraha/districts', '/ask', '/summaries']

test('no page scrolls sideways at any common screen width', async ({ page }) => {
  test.setTimeout(300_000) // 8 widths x 13 pages
  await page.goto('/')
  await signInAs(page, 'Leadership')
  const [first] = await (await page.request.get('/api/v1/submissions?mine=false&limit=1')).json() as { id: number }[]
  PAGES.push('/review', `/reports/${first.id}`)
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    for (const path of PAGES) {
      await page.goto(path)
      await page.waitForLoadState('networkidle')
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
      expect(overflow, `${path} at ${width}px`).toBeLessThanOrEqual(0)
    }
  }
})
