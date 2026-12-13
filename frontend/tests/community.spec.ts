import { expect, test } from '@playwright/test'

test('classmates can open a new shared note and ask the fast tutor about it', async ({ page, request }) => {
  const suffix = Date.now().toString().slice(-8)
  const password = 'a-long-test-password'
  const author = { name: 'Classmate Author', email: `note-author-${suffix}@studyloom.dev`, password }
  const reader = { name: 'Classmate Reader', email: `note-reader-${suffix}@studyloom.dev`, password }
  const newSubject = `Astronomy ${suffix}`
  const title = `Lunar eclipse note ${suffix}`

  const teacher = await request.post('/api/auth/login', { data: {
    email: process.env.STUDYLOOM_E2E_ADMIN_EMAIL ?? 'qa-admin@studyloom.dev',
    password: process.env.STUDYLOOM_E2E_ADMIN_PASSWORD ?? 'studyloom-qa-admin-only',
  } })
  expect(teacher.ok()).toBe(true)
  const headers = { Authorization: `Bearer ${(await teacher.json()).access_token}` }
  const subject = await request.post('/api/admin/subjects', { headers, data: { name: newSubject } })
  expect(subject.ok()).toBe(true)
  const subjectId = (await subject.json()).id
  for (const student of [author, reader]) {
    const response = await request.post('/api/auth/register', { data: student })
    expect(response.ok()).toBe(true)
    const studentId = (await response.json()).user.id
    expect((await request.put(`/api/admin/students/${studentId}/assignments/${subjectId}`, {
      headers, data: { all_materials: true },
    })).ok()).toBe(true)
  }

  async function login(email: string) {
    await page.goto('/')
    await page.getByLabel('Email address').fill(email)
    await page.getByLabel('Password', { exact: true }).fill(password)
    await page.getByRole('button', { name: 'Sign in', exact: true }).click()
    await expect(page.getByRole('link', { name: 'Class notes', exact: true })).toBeVisible()
  }

  await login(author.email)
  await page.getByRole('link', { name: 'Class notes', exact: true }).click()
  await page.getByRole('button', { name: 'Upload a note' }).click()
  const form = page.getByRole('dialog', { name: 'Upload a study note' })
  await form.getByLabel('Subject', { exact: true }).selectOption({ label: newSubject })
  await form.getByLabel('Note file').setInputFiles({
    name: `${title}.txt`, mimeType: 'text/plain',
    buffer: Buffer.from("# Lunar eclipses\nDuring a lunar eclipse, Earth passes between the Sun and the Moon. Earth's shadow falls on the Moon."),
  })
  await form.getByRole('button', { name: 'Upload note' }).click()
  await expect(page.getByText('Note uploaded. Processing will start shortly.')).toBeVisible()
  const row = page.locator('.file-row').filter({ hasText: title })
  await expect(row.getByText('ready', { exact: true })).toBeVisible({ timeout: 30000 })
  await expect(row.getByText(/Private/)).toBeVisible()
  await row.getByRole('button', { name: `Share ${title}`, exact: true }).click()
  await expect(row.getByText(/Shared/)).toBeVisible()
  await page.getByRole('button', { name: 'Sign out' }).click()

  await login(reader.email)
  await page.getByRole('link', { name: 'Notifications, 1 unread' }).click()
  await expect(page.getByText('Classmate Author', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'View note', exact: true }).click()
  await expect(page.getByText(title, { exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Notifications', exact: true })).toBeVisible()
  await page.getByRole('link', { name: `Ask the tutor about ${title}` }).click()
  await expect(page.getByRole('button', { name: 'Quick answer', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await page.getByLabel('Ask a question').fill('What happens to Earth during a lunar eclipse?')
  await page.getByRole('button', { name: 'Send question' }).click()
  await expect(page.getByText(/Earth passes between the Sun and the Moon/)).toBeVisible()
  await page.getByRole('button', { name: 'Read citation 1', exact: true }).click()
  await expect(page.getByRole('dialog', { name: title })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Cited excerpt' })).toBeVisible()
})
