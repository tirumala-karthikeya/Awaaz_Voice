import { type Browser, expect, type Page, test } from '@playwright/test'
import { expectNoSeriousA11yIssues, signInAs } from './helpers'

test.beforeEach(async ({ page }) => {
  await page.goto('/')
})

/** As the Karnataka programme lead, invite a CRP for Cluster G1 and return the link. */
async function inviteCrp(page: Page, name: string, phone: string): Promise<string> {
  await signInAs(page, 'Programme lead - Karnataka')
  await page.goto('/team')
  await page.getByRole('textbox', { name: 'Name' }).fill(name)
  await page.getByRole('textbox', { name: 'Phone number' }).fill(phone)
  await page.getByLabel('Role').selectOption('crp')
  await expect(page.getByLabel('Cluster')).toHaveValue(/KA-D01-B[G-J]-C\d/)
  await page.getByLabel('Cluster').selectOption({ label: 'Cluster G1, Block G' })
  await page.getByRole('button', { name: 'Create invite link' }).click()
  await expect(page.getByRole('heading', { name: `Invite link for ${name}` })).toBeVisible()
  const link = await page.getByRole('textbox', { name: 'Link' }).inputValue()
  expect(link).toMatch(/\/join\/[\w-]{40,}$/)
  await expect(page.getByRole('link', { name: 'Share on WhatsApp' })).toHaveAttribute('href', /^https:\/\/wa\.me\/\?text=.*join/)
  return link
}

/** Open a link on another "phone" (a fresh browser with no session). */
async function onPhone(browser: Browser, url: string): Promise<Page> {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } })
  const phone = await ctx.newPage()
  await phone.goto(url)
  return phone
}

async function setPin(phone: Page, pin: string, again = pin) {
  const boxes = phone.locator('input[autocomplete="new-password"]')
  await boxes.nth(0).fill(pin)
  await boxes.nth(1).fill(again)
  await phone.getByRole('button', { name: /Set (new )?PIN and sign in/ }).click()
}

test('a lead invites a CRP, who sets a PIN and then signs in with phone and PIN', async ({ page, browser }) => {
  test.setTimeout(90_000)
  const link = await inviteCrp(page, 'Ravi Kumar', '98450 12121')
  await expectNoSeriousA11yIssues(page)
  await page.getByRole('button', { name: 'Done' }).click()
  await expect(page.getByRole('region', { name: 'Waiting to join' }).getByText('Ravi Kumar', { exact: true })).toBeVisible()

  const phone = await onPhone(browser, link)
  await expect(phone.getByRole('heading', { level: 1 })).toHaveText('Welcome to Awaaz, Ravi Kumar')
  await expect(phone.getByText('invited you to STEP as a CRP for Cluster G1')).toBeVisible()
  await expectNoSeriousA11yIssues(phone)
  await setPin(phone, '480215', '480216')
  await expect(phone.getByText('The two PINs are different')).toBeVisible()
  await setPin(phone, '123456')
  await expect(phone.getByText('too easy to guess')).toBeVisible()
  await setPin(phone, '480215')
  await expect(phone).toHaveURL(/\/dashboard/)

  // the same link does not work twice
  const again = await onPhone(browser, link)
  await expect(again.getByText('This link has been used')).toBeVisible()

  // sign out, then back in with phone + PIN
  await phone.request.post('/api/v1/auth/logout')
  await phone.goto('/login')
  await phone.getByRole('textbox', { name: 'Phone number' }).fill('+91 98450 12121')
  await phone.locator('input[autocomplete="current-password"]').fill('999999')
  await phone.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(phone.getByText('That phone number and PIN do not match')).toBeVisible()
  await phone.locator('input[autocomplete="current-password"]').fill('480215')
  await phone.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(phone).toHaveURL(/\/dashboard/)

  // the lead now sees Ravi as someone who signs in, and can send a PIN reset link
  await page.reload()
  await page.getByRole('searchbox', { name: /Search by name or phone/ }).fill('Ravi Kumar')
  const row = page.getByRole('listitem').filter({ hasText: 'Ravi Kumar' })
  await expect(row.getByText('Signs in')).toBeVisible()
  await row.getByRole('button', { name: 'Reset PIN for Ravi Kumar' }).click()
  await expect(page.getByRole('heading', { name: 'New PIN link for Ravi Kumar' })).toBeVisible()
})

test('only admins and programme leads see the Team page', async ({ page }) => {
  await signInAs(page, 'CRP - Cluster G1')
  await page.goto('/dashboard')
  await expect(page.getByRole('navigation').getByRole('link', { name: 'Team' })).toHaveCount(0)
  await page.goto('/team')
  await expect(page.getByText('Only admins and programme leads look after teams')).toBeVisible()
})

test('a broken invite link says what to do', async ({ page }) => {
  await page.goto('/join/not-a-real-token')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('This link does not work')
  await expect(page.getByText('Ask the person who sent it for a new one')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Go to sign in' })).toHaveAttribute('href', '/login')
})

test('the Team page fits a phone screen', async ({ page }) => {
  await signInAs(page, 'Programme lead - Karnataka')
  for (const width of [375, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/team')
    await page.waitForLoadState('networkidle')
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    expect(overflow, `/team at ${width}px`).toBeLessThanOrEqual(0)
  }
})
