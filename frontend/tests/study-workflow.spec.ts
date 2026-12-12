import { expect, test } from '@playwright/test'

test('admin assigns a processed document and a student chats, cites and saves it', async ({ page }) => {
  const suffix = Date.now().toString().slice(-7)
  const email = `learner-${suffix}@studyloom.dev`
  const password = 'a-long-test-password'
  const course = `Physics ${suffix}`
  const title = `Newton notes ${suffix}`

  await page.goto('/')
  await page.getByRole('button', { name: 'Create a student account' }).click()
  await page.getByLabel('Full name').fill(`Ada ${suffix}`)
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Welcome, Ada!' })).toBeVisible()
  await expect(page.getByText('No subjects assigned yet')).toBeVisible()
  await page.getByRole('button', { name: 'Sign out' }).click()

  await page.getByLabel('Email address').fill(process.env.STUDYLOOM_E2E_ADMIN_EMAIL ?? 'qa-admin@studyloom.dev')
  await page.getByLabel('Password', { exact: true }).fill(process.env.STUDYLOOM_E2E_ADMIN_PASSWORD ?? 'studyloom-qa-admin-only')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Admin overview' })).toBeVisible()
  await page.getByRole('link', { name: 'Curriculum' }).click()
  await page.getByRole('button', { name: 'New subject' }).click()
  await page.getByLabel('Name', { exact: true }).fill(course)
  await page.getByLabel('Description').fill('Study forces, motion and Newton’s laws.')
  await page.getByRole('dialog', { name: 'New subject' }).getByRole('button', { name: 'Create subject', exact: true }).click()
  await expect(page.getByRole('button', { name: new RegExp(`^${course} `) })).toBeVisible()

  await page.getByRole('link', { name: 'Document library' }).click()
  await page.getByRole('button', { name: 'Upload documents' }).click()
  const upload = page.getByRole('dialog', { name: 'Upload documents' })
  await upload.getByLabel('Subject').selectOption({ label: course })
  await upload.getByLabel('Study files').setInputFiles({
    name: `${title}.txt`, mimeType: 'text/plain',
    buffer: Buffer.from('# Newton’s second law\nNewton’s second law says that force equals mass times acceleration. F = m × a.'),
  })
  await upload.getByRole('button', { name: 'Upload files' }).click()
  await expect(upload.getByText(/was queued/)).toBeVisible()
  await upload.getByRole('button', { name: 'Done' }).click()
  const row = page.getByRole('row').filter({ hasText: title })
  await expect(row.getByText('ready', { exact: true })).toBeVisible({ timeout: 20000 })

  await page.getByRole('link', { name: 'Students', exact: true }).click()
  await page.getByRole('row').filter({ hasText: email }).getByRole('button', { name: 'Assignments' }).click()
  const assignment = page.getByRole('dialog', { name: /Assignments for/ })
  await assignment.getByLabel('Subject').selectOption({ label: course })
  await assignment.getByLabel('Assign all current and future materials').uncheck()
  await assignment.getByRole('checkbox', { name: title }).check()
  await assignment.getByRole('button', { name: 'Assign subject' }).click()
  await expect(assignment.getByRole('button', { name: 'Remove assignment' })).toBeVisible()
  await assignment.getByRole('button', { name: 'Close dialog' }).click()
  await page.getByRole('button', { name: 'Sign out' }).click()

  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('link', { name: new RegExp(course) })).toBeVisible()
  await page.getByRole('link', { name: 'Open AI tutor' }).click()
  await page.getByLabel('Ask a question').fill('What does Newton’s second law say about mass and acceleration?')
  await page.getByRole('button', { name: 'Send question' }).click()
  await expect(page.getByText('Studyloom tutor', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Read citation 1' }).click()
  await expect(page.getByRole('dialog', { name: title })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Cited excerpt' })).toBeVisible()
  await page.getByRole('button', { name: 'Close dialog' }).click()
  await page.getByRole('button', { name: 'Save answer', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Remove saved note' })).toBeVisible()
  await page.getByRole('link', { name: 'Saved notes', exact: true }).click()
  await expect(page.getByRole('link', { name: 'Open conversation' })).toBeVisible()

  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: 'Open menu' }).click()
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Welcome, Ada!' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
})
