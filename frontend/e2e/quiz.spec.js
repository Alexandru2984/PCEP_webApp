import { test, expect } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import { Buffer } from 'node:buffer'

import {
  DAILY_DATE,
  FULL_MOCK_QUESTIONS,
  QUESTIONS,
  correctId,
  mockApi,
} from './fixtures'

async function answerConfirmation(page, action, accept = true) {
  const dialogPromise = page.waitForEvent('dialog')
  const actionPromise = action()
  const dialog = await dialogPromise
  const message = dialog.message()
  if (accept) await dialog.accept()
  else await dialog.dismiss()
  await actionPromise
  return message
}

async function activeExamOwner(page) {
  return page.evaluate(() => {
    const serialized = localStorage.getItem('pcep.activeExam')
    if (!serialized) return null
    try {
      return JSON.parse(serialized)?.data?.sessionId ?? null
    } catch {
      return null
    }
  })
}

// --- Tests ------------------------------------------------------------------
test('setup screen loads and shows the question-bank snapshot', async ({ page }) => {
  await mockApi(page)
  await page.setViewportSize({ width: 360, height: 800 })
  await page.addInitScript(() => {
    localStorage.setItem(
      'pcep.settings',
      JSON.stringify({
        version: 1,
        data: { mode: 'practice', module: '', difficulty: '', count: 1 },
      })
    )
  })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: /Start a new quiz/i })).toBeVisible()
  await expect(page.getByText('Question-bank snapshot')).toBeVisible()
  await expect(page.getByRole('button', { name: '30 questions' })).toHaveAttribute(
    'aria-pressed',
    'true'
  )
  await expect(page.getByLabel(/Application release/)).toHaveText(
    /^(local|[A-Za-z0-9][A-Za-z0-9._-]{0,11})$/
  )
  await page.getByRole('button', { name: '5 questions' }).click()
  const requestPromise = page.waitForRequest((request) =>
    new URL(request.url()).pathname.endsWith('/api/quiz-set/')
  )
  await page.getByRole('button', { name: 'Start practice' }).click()
  expect(new URL((await requestPromise).url()).searchParams.get('count')).toBe('5')
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)
})

test('a study-page link opens the setup with its topic selected', async ({ page }) => {
  await mockApi(page)
  await page.goto('/?objective=3.1')
  await expect(page.getByLabel('Module')).toHaveValue('module3')
  await expect(page.getByLabel('Syllabus objective')).toHaveValue('3.1')
  await expect(page.getByText('40 questions match the selected scope.')).toBeVisible()

  const requestPromise = page.waitForRequest((request) =>
    new URL(request.url()).pathname.endsWith('/api/quiz-set/')
  )
  await page.getByRole('button', { name: 'Start practice' }).click()
  const { searchParams } = new URL((await requestPromise).url())
  expect(searchParams.get('module')).toBe('module3')
  expect(searchParams.get('objective')).toBe('3.1')
})

test('question-bank snapshot recovers from a temporary API failure', async ({ page }) => {
  await mockApi(page, { statsFailures: 1 })
  await page.goto('/')

  await expect(page.getByRole('alert')).toContainText('Stats unavailable.')
  await page.getByRole('button', { name: 'Retry snapshot' }).click()
  await expect(page.getByText('Question-bank snapshot')).toBeVisible()
  await expect(page.getByText('308', { exact: true }).first()).toBeVisible()
})

test('quiz loading failure retries the exact saved setup', async ({ page }) => {
  await mockApi(page, { quizFailures: 1 })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByLabel('Module').selectOption('module3')
  await page.getByLabel('Difficulty').selectOption('medium')
  await page.getByRole('button', { name: '5 questions' }).click()
  await page.getByRole('button', { name: 'Start practice' }).click()

  await expect(page.getByRole('alert')).toContainText('Quiz temporarily unavailable.')
  await expect(page.getByRole('button', { name: 'Retry' })).toBeVisible()
  const retryRequest = page.waitForRequest((request) =>
    new URL(request.url()).pathname.endsWith('/api/quiz-set/')
  )
  await page.getByRole('button', { name: 'Retry' }).click()
  const params = new URL((await retryRequest).url()).searchParams
  expect(Object.fromEntries(params)).toEqual({
    count: '5',
    module: 'module3',
    difficulty: 'medium',
  })

  await expect(page.getByText('Question 1 of 1')).toBeVisible()
  const saved = await page.evaluate(() => ({
    settings: JSON.parse(localStorage.getItem('pcep.settings')).data,
    recovery: JSON.parse(localStorage.getItem('pcep.activePractice')).data,
  }))
  expect(saved.settings).toMatchObject({
    mode: 'practice',
    module: 'module3',
    difficulty: 'medium',
    count: 5,
  })
  expect(saved.recovery.config).toMatchObject({
    mode: 'practice',
    module: 'module3',
    difficulty: 'medium',
    count: 1,
  })
  expect(JSON.stringify(saved.recovery.questions)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)
})

test('quiz loading can be cancelled without accepting a late response', async ({
  page,
}) => {
  await mockApi(page, { quizDelayMs: 5_000 })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByLabel('Module').selectOption('module2')
  await page.getByLabel('Difficulty').selectOption('hard')
  await page.getByRole('button', { name: '5 questions' }).click()
  await page.getByRole('button', { name: 'Start practice' }).click()

  await expect(page.getByRole('status')).toHaveText('Loading quiz…')
  await expect(page.getByRole('button', { name: 'Cancel loading' })).toBeVisible()
  const analysis = await new AxeBuilder({ page }).analyze()
  expect(analysis.violations.map((violation) => violation.id)).toEqual([])
  await page.getByRole('button', { name: 'Cancel loading' }).click()
  await expect(page.getByRole('heading', { name: 'Start a new quiz' })).toBeVisible()

  await page.waitForTimeout(5_200)
  await expect(page.getByRole('heading', { name: 'Start a new quiz' })).toBeVisible()
  const saved = await page.evaluate(() => ({
    settings: JSON.parse(localStorage.getItem('pcep.settings')).data,
    recovery: localStorage.getItem('pcep.activePractice'),
  }))
  expect(saved.settings).toMatchObject({
    mode: 'practice',
    module: 'module2',
    difficulty: 'hard',
    count: 5,
  })
  expect(saved.recovery).toBeNull()
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)
})

test('syllabus objective filter requests and displays the precise scope', async ({
  page,
}) => {
  await mockApi(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByLabel('Module').selectOption('module3')
  await page.getByLabel('Syllabus objective').selectOption('3.1')

  const requestPromise = page.waitForRequest((request) => {
    const url = new URL(request.url())
    return url.pathname.endsWith('/api/quiz-set/') && url.searchParams.has('objective')
  })
  await page.getByRole('button', { name: 'Start practice' }).click()
  const params = new URL((await requestPromise).url()).searchParams
  expect(params.get('module')).toBe('module3')
  expect(params.get('objective')).toBe('3.1')
  await expect(page.getByText('3.1 · Lists')).toBeVisible()
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)
})

test('daily challenge is answer-safe, repeatable and visible in progress', async ({
  page,
}) => {
  await mockApi(page)
  await page.goto('/')
  const responsePromise = page.waitForResponse((response) =>
    new URL(response.url()).pathname.endsWith('/api/daily/')
  )
  await page.getByRole('button', { name: /Daily challenge/ }).click()
  const payload = await (await responsePromise).json()
  expect(payload.date).toBe(DAILY_DATE)
  expect(JSON.stringify(payload)).not.toMatch(/is_correct|correct_choice|explanation/)

  for (let index = 0; index < QUESTIONS.length; index += 1) {
    await page.getByRole('button', { name: /option 1/ }).click()
    await page
      .getByRole('button', {
        name: index === QUESTIONS.length - 1 ? /See Results/ : /Next Question/,
      })
      .click()
  }

  const progress = await page.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.progress')).data
  )
  expect(progress.history[0]).toMatchObject({
    challengeDate: DAILY_DATE,
    score: QUESTIONS.length,
    total: QUESTIONS.length,
  })
  await page.getByRole('button', { name: 'New quiz' }).click()
  await expect(page.getByRole('button', { name: /Daily challenge/ })).toContainText(
    '100% · Again'
  )
  await page.getByRole('button', { name: /Progress/ }).click()
  await expect(page.getByText('Daily')).toBeVisible()
})

test('full mock uses the PCEP-30-02 size, timer and syllabus distribution', async ({
  page,
}) => {
  await mockApi(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: /Exam simulation/ }).click()
  await expect(page.getByText(/30 questions · 40 minutes/)).toBeVisible()
  await expect(
    page.getByText(/official exam also includes multiple-select/i)
  ).toBeVisible()

  const request = page.waitForRequest((request) =>
    request.url().includes('preset=pcep-30-02')
  )
  await page.getByRole('button', { name: 'Start full mock' }).click()
  await request
  await expect(page.getByText('Question 1 of 30')).toBeVisible()
  await expect(page.getByLabel(/Time remaining: (39:5\d|40:00)/)).toBeVisible()
  const distribution = Object.fromEntries(
    ['module1', 'module2', 'module3', 'module4'].map((module) => [
      module,
      FULL_MOCK_QUESTIONS.filter((question) => question.module === module).length,
    ])
  )
  expect(distribution).toEqual({ module1: 7, module2: 8, module3: 7, module4: 8 })
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((violation) => violation.id)).toEqual([])
})

test('search builds an answer-safe custom flashcard drill on mobile', async ({
  page,
}) => {
  await mockApi(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByLabel('Search question text or code').fill('output')
  const searchResponsePromise = page.waitForResponse((response) =>
    new URL(response.url()).pathname.endsWith('/api/search/')
  )
  await page.getByRole('button', { name: 'Search' }).click()
  const searchPayload = await (await searchResponsePromise).json()

  await expect(page.getByText('4 results · 0 selected')).toBeVisible()
  expect(JSON.stringify(searchPayload)).not.toMatch(
    /is_correct|correct_choice|explanation|choices/
  )
  await page.getByLabel('Search question text or code').fill('outputs')
  await expect(page.getByText('4 results · 0 selected')).toHaveCount(0)
  await expect(page.getByRole('checkbox')).toHaveCount(0)
  await page.getByLabel('Search question text or code').fill('output')
  const refreshedSearch = page.waitForResponse((response) =>
    new URL(response.url()).pathname.endsWith('/api/search/')
  )
  await page.getByRole('button', { name: 'Search' }).click()
  await refreshedSearch
  await expect(page.getByText('4 results · 0 selected')).toBeVisible()
  const checkboxes = page.getByRole('checkbox')
  await checkboxes.nth(0).check()
  await checkboxes.nth(1).check()
  let analysis = await new AxeBuilder({ page }).analyze()
  expect(analysis.violations.map((violation) => violation.id)).toEqual([])
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)
  const drillResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname.endsWith('/api/quiz-set/') && url.searchParams.has('ids')
  })
  await page.getByRole('button', { name: 'Flashcards selected (2)' }).click()
  const drillResponse = await drillResponsePromise
  expect(new URL(drillResponse.url()).searchParams.get('ids')).toBe('1,2')
  const drillPayload = await drillResponse.json()
  expect(JSON.stringify(drillPayload)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )
  await expect(page.getByText('Flashcard 1 of 2')).toBeVisible()
  const saved = await page.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.activeFlashcards')).data
  )
  expect(JSON.stringify(saved.questions)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )

  analysis = await new AxeBuilder({ page }).analyze()
  expect(analysis.violations.map((violation) => violation.id)).toEqual([])
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)
})

test('practice run produces a report with a one-click objective drill', async ({
  page,
}) => {
  await mockApi(page)
  await page.goto('/')
  await page.getByRole('button', { name: '10 questions' }).click()
  await page.getByRole('button', { name: /Start practice/ }).click()
  await page.getByText(/Tip: press/).waitFor()

  // Answer every question with option 2 — wrong in the mock — so the report
  // has a sub-70% objective and surfaces the most precise focus-area drill.
  for (let i = 0; i < QUESTIONS.length; i++) {
    await page.keyboard.press('2')
    const next = page.getByRole('button', { name: /Next Question|See Results/ })
    await next.waitFor()
    await page.keyboard.press('Enter')
    if (i < QUESTIONS.length - 1) await next.waitFor({ state: 'detached' })
  }

  await expect(page.getByText('Performance breakdown')).toBeVisible()
  const drill = page.getByRole('button', { name: /Practice this objective/i })
  await expect(drill).toBeVisible()
  await drill.click()
  // Drilling launches a fresh practice session.
  await expect(page.getByText(/Tip: press/)).toBeVisible()
})

test('confidence and response timing produce actionable local insights', async ({
  page,
}) => {
  await mockApi(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: /Start practice/ }).click()

  await page.getByRole('button', { name: 'High' }).click()
  // The shortcut listener must use the render that contains the confidence
  // change; a stale listener used to submit this answer without its rating.
  await page.keyboard.press('2')
  await page.getByRole('button', { name: /Next Question/ }).click()
  await page.getByRole('button', { name: 'Low' }).click()
  await page.getByRole('button', { name: /option 1/ }).click()
  await page.getByRole('button', { name: /Next Question/ }).click()
  await page.getByRole('button', { name: /option 1/ }).click()
  await page.getByRole('button', { name: /Next Question/ }).click()
  await page.getByRole('button', { name: 'High' }).click()
  await page.getByRole('button', { name: /option 1/ }).click()
  await page.getByRole('button', { name: /See Results/ }).click()

  await expect(page.getByText('By confidence')).toBeVisible()
  await expect(page.getByText(/1 high-confidence miss to revisit/)).toBeVisible()
  await expect(page.getByText(/1 low-confidence answer was correct/)).toBeVisible()
  await expect(page.getByText(/Decision timing:/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Needs review (2)' })).toHaveAttribute(
    'aria-pressed',
    'true'
  )
  const focusedReview = page.getByRole('list', { name: 'Question review' })
  await expect(focusedReview.getByText('Low confidence')).toBeVisible()
  await expect(focusedReview.getByText(/response$/)).toHaveCount(2)
  await page.getByRole('button', { name: 'Wrong only (1)' }).click()
  await expect(focusedReview.getByText('Low confidence')).toHaveCount(0)
  await page.getByRole('button', { name: 'Needs review (2)' }).click()
  const progress = await page.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.progress')).data
  )
  expect(progress.history[0]).toMatchObject({
    byConfidence: {
      low: { score: 1, total: 1 },
      high: { score: 1, total: 2 },
    },
    responseCount: 4,
  })
  expect(progress.study.find((record) => record.questionId === 1)).toMatchObject({
    lastConfidence: 'high',
  })
  expect(JSON.stringify(progress.history[0])).not.toMatch(
    /choice|correct_choice|explanation/
  )

  let analysis = await new AxeBuilder({ page }).analyze()
  expect(analysis.violations.map((violation) => violation.id)).toEqual([])
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)

  const queueResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname.endsWith('/api/quiz-set/') && url.searchParams.has('ids')
  })
  await page.getByRole('button', { name: 'Practice review queue (2)' }).click()
  const queueResponse = await queueResponsePromise
  expect(new URL(queueResponse.url()).searchParams.get('ids')).toBe('1,2')
  const queuePayload = await queueResponse.json()
  expect(queuePayload.questions.map((question) => question.id)).toEqual([1, 2])
  expect(JSON.stringify(queuePayload)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )
  await expect(page.getByText('Question 1 of 2')).toBeVisible()
  const activeReview = await page.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.activePractice')).data
  )
  expect(activeReview.config).toMatchObject({
    mode: 'practice',
    source: 'session-review',
    count: 2,
  })
  expect(activeReview.questions.map((question) => question.id)).toEqual([1, 2])
  expect(JSON.stringify(activeReview.questions)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )

  const cancelMessage = await answerConfirmation(
    page,
    () => page.getByRole('button', { name: 'Quit' }).click(),
    false
  )
  expect(cancelMessage).toContain('current session progress will be discarded')
  await expect(page.getByText('Question 1 of 2')).toBeVisible()
  expect(
    await page.evaluate(() => localStorage.getItem('pcep.activePractice'))
  ).not.toBeNull()

  await answerConfirmation(page, () => page.getByRole('button', { name: 'Quit' }).click())
  await page.getByRole('button', { name: /Progress/ }).click()
  await expect(page.getByText(/Confidence calibration:/)).toBeVisible()
  await expect(page.getByText(/Pace uses measured time to first answer/)).toBeVisible()
  analysis = await new AxeBuilder({ page }).analyze()
  expect(analysis.violations.map((violation) => violation.id)).toEqual([])
})

test('new quiz returns to setup after a drill launched from progress', async ({
  page,
}) => {
  await mockApi(page)
  await page.addInitScript(() => {
    localStorage.setItem(
      'pcep.history',
      JSON.stringify([
        {
          date: new Date().toISOString(),
          mode: 'practice',
          module: 'module1',
          difficulty: '',
          score: 5,
          total: 10,
          pct: 50,
          elapsedMs: 100_000,
          bestStreak: 2,
        },
      ])
    )
  })
  await page.goto('/')
  await page.getByRole('button', { name: /Progress/ }).click()
  await page.getByRole('button', { name: 'Drill' }).click()

  const moduleQuestions = QUESTIONS.filter(({ module }) => module === 'module1')
  for (let i = 0; i < moduleQuestions.length; i++) {
    await page.getByRole('button', { name: /option 1/ }).click()
    await page.getByRole('button', { name: /Next Question|See Results/ }).click()
  }
  await page.getByRole('button', { name: 'New quiz' }).click()

  await expect(page.getByRole('heading', { name: 'Start a new quiz' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Your progress' })).toHaveCount(0)
})

test('flashcards reveal shows the answer and self-marking advances the deck', async ({
  page,
}) => {
  await mockApi(page)
  await page.goto('/')
  await page.getByRole('button', { name: /Flashcards/ }).click()
  await page.getByRole('button', { name: /Start flashcards/ }).click()

  await expect(page.getByRole('heading', { name: 'What is the output?' })).toBeFocused()
  await page.keyboard.press('Space')
  await expect(page.getByText(/the right answer is right because/i)).toBeVisible()
  await expect(page.getByRole('button', { name: /Review later/i })).toBeFocused()
  await expect(page.getByRole('button', { name: /Got it/i })).toHaveAttribute(
    'aria-keyshortcuts',
    '2'
  )

  await page.keyboard.press('2')
  // Advancing resets the card, so the reveal control is back for card 2.
  await expect(page.getByRole('button', { name: /Reveal answer/i })).toBeVisible()
  for (let index = 1; index < QUESTIONS.length; index += 1) {
    await page.getByRole('button', { name: /Reveal answer/i }).click()
    await page
      .getByRole('button', { name: index % 2 ? /Review later/i : /Got it/i })
      .click()
  }
  await expect(page.getByRole('heading', { name: 'Flashcards complete' })).toBeVisible()
  await expect(
    page
      .getByRole('heading', { name: 'Flashcards complete' })
      .locator('xpath=following-sibling::p[1]')
  ).toContainText('2 of 4 marked “Got it”')
  await expect(page.getByText(/PCEP threshold/)).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'Flashcard self-rating' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Review later (2)' })).toHaveAttribute(
    'aria-pressed',
    'true'
  )
})

test('an interrupted flashcard deck restores only already revealed answers', async ({
  page,
}) => {
  let answerRequests = 0
  page.on('request', (request) => {
    if (/\/api\/questions\/\d+\/answer\/$/.test(new URL(request.url()).pathname))
      answerRequests += 1
  })
  await mockApi(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: /Flashcards/ }).click()
  await page.getByRole('button', { name: /Start flashcards/ }).click()

  await page.getByRole('button', { name: 'Reveal answer' }).click()
  await page.getByRole('button', { name: 'Got it' }).click()
  await page.getByRole('button', { name: 'Reveal answer' }).click()
  await expect(page.getByText(/the right answer is right because/i)).toBeVisible()
  expect(answerRequests).toBe(2)

  const saved = await page.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.activeFlashcards')).data
  )
  expect(saved).toMatchObject({
    index: 1,
    items: [
      {
        question: { id: 1 },
        pickedChoiceId: correctId(1),
        feedback: { is_correct: true, correct_choice_id: correctId(1) },
      },
    ],
    revealed: { correct_choice_id: correctId(2) },
  })
  expect(JSON.stringify(saved.questions)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )

  await page.reload()
  await expect(
    page.getByRole('heading', { name: 'Resume saved flashcards' })
  ).toBeVisible()
  await expect(page.getByText(/1\/4 rated/i)).toContainText(
    'Continue from card 2. The current answer is already revealed.'
  )
  let analysis = await new AxeBuilder({ page }).analyze()
  expect(analysis.violations.map((violation) => violation.id)).toEqual([])
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)

  await page.getByRole('button', { name: 'Resume flashcards' }).click()
  await expect(page.getByText('Flashcard 2 of 4')).toBeVisible()
  await expect(page.getByText(/the right answer is right because/i)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Review later' })).toBeFocused()
  expect(answerRequests).toBe(2)

  await page.getByRole('button', { name: 'Review later' }).click()
  await expect(page.getByText('Flashcard 3 of 4')).toBeVisible()
  const advanced = await page.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.activeFlashcards')).data
  )
  expect(advanced).toMatchObject({ index: 2, items: [{}, {}], revealed: null })
  expect(JSON.stringify(advanced.questions)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )

  analysis = await new AxeBuilder({ page }).analyze()
  expect(analysis.violations.map((violation) => violation.id)).toEqual([])
  await answerConfirmation(page, () => page.getByRole('button', { name: 'Quit' }).click())
  await expect(page.getByRole('heading', { name: 'Start a new quiz' })).toBeVisible()
  expect(
    await page.evaluate(() => localStorage.getItem('pcep.activeFlashcards'))
  ).toBeNull()
})

test('exam preserves answers through a throttled grading request and retries once', async ({
  page,
}) => {
  await mockApi(page)
  const submissions = []
  await page.route('**/api/grade/', async (route) => {
    const answers = route.request().postDataJSON().answers
    submissions.push(answers)
    if (submissions.length === 1)
      return route.fulfill({
        status: 429,
        headers: { 'Retry-After': '1' },
        json: { detail: 'Throttled' },
      })
    const results = answers.map((a) => ({
      ...a,
      is_correct: a.choice_id === correctId(a.question_id),
      correct_choice_id: correctId(a.question_id),
      explanation: '',
      correct_explanation: 'Review this concept.',
    }))
    return route.fulfill({
      json: { count: results.length, score: results.length, results },
    })
  })
  await page.goto('/')
  await page.getByRole('button', { name: /Exam simulation/ }).click()
  await page.getByRole('button', { name: /Start exam/ }).click()
  for (let i = 0; i < QUESTIONS.length; i++) {
    await page.getByRole('button', { name: /option 1/ }).click()
    if (i < QUESTIONS.length - 1)
      await page.getByRole('button', { name: /Next →/ }).click()
  }
  await page.getByRole('button', { name: 'Submit exam', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Too many requests')
  await expect(page.getByRole('button', { name: /option 1/ })).toHaveAttribute(
    'aria-pressed',
    'true'
  )
  await page.getByRole('button', { name: 'Retry submission' }).click()
  await expect(page.getByRole('heading', { name: 'Quiz complete' })).toBeVisible()
  await page.getByRole('button', { name: `All (${QUESTIONS.length})` }).click()
  await expect(page.getByText('✓ correct', { exact: true })).toHaveCount(QUESTIONS.length)
  await expect(page.getByText('skipped', { exact: true })).toHaveCount(0)
  expect(submissions).toHaveLength(2)
  expect(submissions[1]).toEqual(submissions[0])
})

test('bookmarks persist and start answer-safe practice or flashcard drills', async ({
  page,
}) => {
  await mockApi(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: /Start practice/ }).click()
  await page.getByRole('button', { name: '☆ Bookmark' }).click()
  await page.reload()
  await page.getByRole('button', { name: 'Resume practice' }).click()
  await expect(page.getByRole('button', { name: '★ Bookmarked' })).toBeVisible()
  await answerConfirmation(page, () => page.getByRole('button', { name: 'Quit' }).click())
  const drill = page.getByRole('button', { name: /Practice bookmarks/ })
  await expect(drill).toBeVisible()
  await drill.click()
  await expect(page.getByRole('button', { name: '★ Bookmarked' })).toBeVisible()

  await answerConfirmation(page, () => page.getByRole('button', { name: 'Quit' }).click())
  const responsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname.endsWith('/api/quiz-set/') && url.searchParams.has('ids')
  })
  await page.getByRole('button', { name: 'Bookmarks as flashcards' }).click()
  const response = await responsePromise
  const payload = await response.json()
  expect(new URL(response.url()).searchParams.get('ids')).toBe('1')
  expect(JSON.stringify(payload)).not.toMatch(/is_correct|correct_choice_id|explanation/)
  await expect(page.getByText('Flashcard 1 of 1')).toBeVisible()
  const saved = await page.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.activeFlashcards')).data
  )
  expect(saved.config).toMatchObject({ mode: 'flashcards', count: 1 })
  expect(JSON.stringify(saved.questions)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((violation) => violation.id)).toEqual([])
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)
})

test('personal notes persist into review without storing answer data', async ({
  page,
}) => {
  await mockApi(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: /Start practice/ }).click()
  await page.getByRole('button', { name: 'Add note' }).click()
  await page
    .getByLabel('Personal note')
    .fill('Remember that floor division rounds toward negative infinity.')
  await page.getByRole('button', { name: 'Save note' }).click()
  await expect(page.getByRole('status')).toContainText('Note saved')

  const stored = await page.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.progress')).data.notes
  )
  expect(stored).toHaveLength(1)
  expect(stored[0]).toMatchObject({ questionId: 1 })
  expect(JSON.stringify(stored)).not.toMatch(/choice|answer|is_correct|explanation/)

  for (let index = 0; index < QUESTIONS.length; index++) {
    await page.getByRole('button', { name: /option 2/ }).click()
    await page.getByRole('button', { name: /Next Question|See Results/ }).click()
  }
  await expect(page.getByRole('heading', { name: 'Quiz complete' })).toBeVisible()
  await expect(
    page.getByText('Remember that floor division rounds toward negative infinity.')
  ).toBeVisible()
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(
    violations.map((violation) => ({
      id: violation.id,
      nodes: violation.nodes.map((node) => node.target),
    }))
  ).toEqual([])
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)
})

test('missed questions offer due and adaptive flashcards plus adaptive practice', async ({
  page,
  context,
}) => {
  await mockApi(page)
  await page.goto('/')
  await page.getByRole('button', { name: /Start practice/ }).click()
  for (let i = 0; i < QUESTIONS.length; i++) {
    await page.getByRole('button', { name: /option 2/ }).click()
    await page.getByRole('button', { name: /Next Question|See Results/ }).click()
  }
  await expect(page.getByRole('heading', { name: 'Quiz complete' })).toBeVisible()
  const study = await page.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.progress')).data.study
  )
  expect(study).toHaveLength(QUESTIONS.length)
  expect(JSON.stringify(study)).not.toContain('choice')
  expect(JSON.stringify(study)).not.toContain('is_correct')

  await page.reload()
  await page.setViewportSize({ width: 390, height: 844 })
  const dueCard = page.getByRole('region', { name: 'Review what is due' })
  await expect(dueCard).toBeVisible()
  await expect(dueCard.getByText(String(QUESTIONS.length), { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Practice due questions' })).toBeVisible()
  await expect(
    page.getByRole('button', { name: 'Review due as flashcards' })
  ).toBeVisible()
  const recommended = page.getByRole('button', {
    name: `Start adaptive practice (${QUESTIONS.length})`,
  })
  await expect(recommended).toContainText(String(QUESTIONS.length))
  await expect(
    page.getByRole('button', {
      name: `Start adaptive flashcards (${QUESTIONS.length})`,
    })
  ).toBeVisible()
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((violation) => violation.id)).toEqual([])
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)

  const flashTab = await context.newPage()
  await mockApi(flashTab)
  await flashTab.setViewportSize({ width: 390, height: 844 })
  await flashTab.goto('/')
  const flashResponsePromise = flashTab.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname.endsWith('/api/quiz-set/') && url.searchParams.has('ids')
  })
  await flashTab.getByRole('button', { name: 'Review due as flashcards' }).click()
  const flashResponse = await flashResponsePromise
  const flashParams = new URL(flashResponse.url()).searchParams
  const flashPayload = await flashResponse.json()
  expect(flashParams.get('count')).toBe(String(QUESTIONS.length))
  expect(JSON.stringify(flashPayload)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )
  await expect(flashTab.getByText(`Flashcard 1 of ${QUESTIONS.length}`)).toBeVisible()
  const activeFlashcards = await flashTab.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.activeFlashcards')).data
  )
  expect(JSON.stringify(activeFlashcards.questions)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )
  const flashAnalysis = await new AxeBuilder({ page: flashTab }).analyze()
  expect(flashAnalysis.violations.map((violation) => violation.id)).toEqual([])
  expect(
    await flashTab.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth
    )
  ).toBe(true)
  await answerConfirmation(flashTab, () =>
    flashTab.getByRole('button', { name: 'Quit' }).click()
  )
  await expect(flashTab.getByRole('heading', { name: 'Start a new quiz' })).toBeVisible()
  expect(
    await flashTab.evaluate(() => localStorage.getItem('pcep.activeFlashcards'))
  ).toBeNull()

  const adaptiveFlashResponsePromise = flashTab.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname.endsWith('/api/quiz-set/') && url.searchParams.has('ids')
  })
  await flashTab
    .getByRole('button', {
      name: `Start adaptive flashcards (${QUESTIONS.length})`,
    })
    .click()
  const adaptiveFlashResponse = await adaptiveFlashResponsePromise
  const adaptiveFlashParams = new URL(adaptiveFlashResponse.url()).searchParams
  const adaptiveFlashPayload = await adaptiveFlashResponse.json()
  const adaptiveIds = adaptiveFlashParams.get('ids').split(',').map(Number)
  expect([...adaptiveIds].sort((a, b) => a - b)).toEqual(
    QUESTIONS.map((question) => question.id)
  )
  expect(adaptiveFlashPayload.questions.map((question) => question.id)).toEqual(
    adaptiveIds
  )
  expect(JSON.stringify(adaptiveFlashPayload)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )
  await expect(flashTab.getByText(`Flashcard 1 of ${QUESTIONS.length}`)).toBeVisible()
  const adaptiveFlashcards = await flashTab.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.activeFlashcards')).data
  )
  expect(JSON.stringify(adaptiveFlashcards.questions)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )
  expect(adaptiveFlashcards.questions.map((question) => question.id)).toEqual(adaptiveIds)
  await answerConfirmation(flashTab, () =>
    flashTab.getByRole('button', { name: 'Quit' }).click()
  )
  expect(
    await flashTab.evaluate(() => localStorage.getItem('pcep.activeFlashcards'))
  ).toBeNull()
  await flashTab.close()

  const responsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname.endsWith('/api/quiz-set/') && url.searchParams.has('ids')
  })
  await recommended.click()
  const response = await responsePromise
  const params = new URL(response.url()).searchParams
  expect(params.get('count')).toBe(String(QUESTIONS.length))
  const practiceIds = params.get('ids').split(',').map(Number)
  expect([...practiceIds].sort((a, b) => a - b)).toEqual(
    QUESTIONS.map((question) => question.id)
  )
  expect(practiceIds).toEqual(adaptiveIds)
  const practicePayload = await response.json()
  expect(practicePayload.questions.map((question) => question.id)).toEqual(practiceIds)
  expect(JSON.stringify(practicePayload)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )
  await expect(page.getByText(/Tip: press/)).toBeVisible()
})

test('an interrupted exam restores answers, flags, position and deadline', async ({
  page,
}) => {
  await mockApi(page)
  await page.goto('/')
  await page.getByRole('button', { name: /Exam simulation/ }).click()
  await page.getByRole('button', { name: /Start exam/ }).click()
  await page.getByRole('button', { name: 'Low' }).click()
  await page.getByRole('button', { name: /option 1/ }).click()
  await page.getByRole('button', { name: '⚐ Flag' }).click()
  await page.getByRole('button', { name: 'Next →' }).click()
  await expect
    .poll(() =>
      page.evaluate(() => JSON.parse(localStorage.getItem('pcep.activeExam'))?.data)
    )
    .toMatchObject({
      index: 1,
      answers: { 1: 11 },
      flagged: [1],
      confidences: { 1: 'low' },
    })

  const raw = await page.evaluate(() => localStorage.getItem('pcep.activeExam'))
  expect(raw).not.toContain('is_correct')
  expect(raw).not.toContain('correct_choice_id')
  expect(raw).not.toContain('explanation')

  await page.reload()
  await expect(page.getByRole('heading', { name: 'Resume saved exam' })).toBeVisible()
  await expect(page.getByText('1/4 answered.')).toBeVisible()
  await expect(page.getByRole('timer')).toHaveAccessibleName(/Time remaining:/)
  await expect(page.getByRole('button', { name: 'Progress' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: /Start practice/ })).toHaveCount(0)
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((violation) => violation.id)).toEqual([])
  for (const width of [390, 360]) {
    await page.setViewportSize({ width, height: 844 })
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
    ).toBe(true)
  }
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.getByRole('button', { name: 'Discard and start new' }).click()
  await expect(
    page.getByRole('group', { name: 'Confirm saved exam deletion' })
  ).toBeVisible()
  expect(
    await page.evaluate(() => localStorage.getItem('pcep.activeExam'))
  ).not.toBeNull()
  await page.getByRole('button', { name: 'Keep exam' }).click()
  await page.getByRole('button', { name: 'Resume exam' }).click()
  await expect(page.getByRole('button', { name: /Go to question 2/ })).toHaveAttribute(
    'aria-current',
    'true'
  )
  await page.getByRole('button', { name: /Go to question 1/ }).click()
  await expect(page.getByRole('button', { name: 'Low' })).toHaveAttribute(
    'aria-pressed',
    'true'
  )
  await expect(page.getByRole('button', { name: /option 1/ })).toHaveAttribute(
    'aria-pressed',
    'true'
  )
  await expect(page.getByRole('button', { name: '⚑ Flagged' })).toHaveAttribute(
    'aria-pressed',
    'true'
  )
})

test('an interrupted practice restores submitted feedback without future answer keys', async ({
  page,
}) => {
  await mockApi(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: /Start practice/ }).click()
  await page.getByRole('button', { name: 'High' }).click()
  await page.getByRole('button', { name: /option 1/ }).click()
  await expect(page.getByRole('heading', { name: 'Correct!' })).toBeVisible()

  const saved = await page.evaluate(
    () => JSON.parse(localStorage.getItem('pcep.activePractice')).data
  )
  expect(saved).toMatchObject({
    index: 0,
    phase: 'reviewing',
    history: [
      {
        pickedChoiceId: 11,
        confidence: 'high',
        feedback: { is_correct: true, correct_choice_id: 11 },
      },
    ],
  })
  expect(JSON.stringify(saved.questions)).not.toMatch(
    /is_correct|correct_choice_id|explanation/
  )

  await page.reload()
  await expect(page.getByRole('heading', { name: 'Resume saved practice' })).toBeVisible()
  await expect(page.getByText(/1\/4 completed/)).toBeVisible()
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((violation) => violation.id)).toEqual([])
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  ).toBe(true)

  await page.getByRole('button', { name: 'Resume practice' }).click()
  await expect(page.getByRole('heading', { name: 'Correct!' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'High' })).toHaveAttribute(
    'aria-pressed',
    'true'
  )
  await page.getByRole('button', { name: /Next Question/ }).click()
  await expect(page.getByText('Question 2 of 4')).toBeVisible()

  await page.reload()
  await expect(page.getByText(/1\/4 completed/)).toBeVisible()
  await expect(page.getByText(/Continue from question 2/)).toBeVisible()
  await page.getByRole('button', { name: 'Resume practice' }).click()
  await expect(page.getByText('Question 2 of 4')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Correct!' })).toHaveCount(0)
})

test('resuming an exam in another tab transfers recovery ownership', async ({
  page,
  context,
}) => {
  await mockApi(page)
  await page.goto('/')
  await page.getByRole('button', { name: /Exam simulation/ }).click()
  await page.getByRole('button', { name: /Start exam/ }).click()
  await expect.poll(() => activeExamOwner(page)).not.toBeNull()
  const firstOwner = await activeExamOwner(page)

  const secondTab = await context.newPage()
  await mockApi(secondTab)
  await secondTab.goto('/')
  await secondTab.getByRole('button', { name: 'Resume exam' }).click()
  await expect(secondTab.getByText('Question 1 of 4')).toBeVisible()
  await expect
    .poll(async () => {
      const owner = await activeExamOwner(secondTab)
      return owner !== null && owner !== firstOwner
    })
    .toBe(true)
  const currentOwner = await activeExamOwner(secondTab)
  expect(currentOwner).not.toBe(firstOwner)

  await expect(page.getByRole('heading', { name: 'Resume saved exam' })).toBeVisible()
  await expect(
    page.getByRole('alert').filter({ hasText: 'active quiz changed in another tab' })
  ).toBeVisible()
  await expect.poll(() => activeExamOwner(page)).toBe(currentOwner)
  await secondTab.close()
})

test('saved session cards refresh while setup stays open in another tab', async ({
  page,
  context,
}) => {
  await mockApi(page)
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Start a new quiz' })).toBeVisible()

  const studyTab = await context.newPage()
  await mockApi(studyTab)
  await studyTab.goto('/')
  await studyTab.getByRole('button', { name: /Start practice/ }).click()
  await expect(studyTab.getByText('Question 1 of 4')).toBeVisible()

  await expect(page.getByRole('heading', { name: 'Resume saved practice' })).toBeVisible()
  await studyTab.evaluate(() => localStorage.removeItem('pcep.activePractice'))
  await expect(page.getByRole('heading', { name: 'Start a new quiz' })).toBeVisible()
  await studyTab.close()
})

test('progress completed in another tab refreshes the open dashboard', async ({
  page,
  context,
}) => {
  await mockApi(page)
  await page.goto('/')
  await page.getByRole('button', { name: 'Progress' }).click()
  await expect(page.getByText(/No attempts yet/)).toBeVisible()

  const studyTab = await context.newPage()
  await mockApi(studyTab)
  await studyTab.goto('/')
  await studyTab.getByRole('button', { name: /Start practice/ }).click()
  for (let index = 0; index < QUESTIONS.length; index += 1) {
    await studyTab.getByRole('button', { name: /option 1/ }).click()
    await studyTab
      .getByRole('button', {
        name: index === QUESTIONS.length - 1 ? /See Results/ : /Next Question/,
      })
      .click()
  }
  await expect(studyTab.getByRole('heading', { name: 'Quiz complete' })).toBeVisible()

  await expect(page.getByText('Attempts').locator('..').getByText('1')).toBeVisible()
  await expect(
    page.getByText('Graded questions').locator('..').getByText('4')
  ).toBeVisible()
  await studyTab.close()
})

test('progress backup exports and imports with a preview', async ({ page }) => {
  await mockApi(page)
  await page.goto('/')
  await page.getByRole('button', { name: /Progress/ }).click()
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((violation) => violation.id)).toEqual([])
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export backup' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toMatch(/^pcep-progress-/)
  const backup = {
    type: 'pcep-progress',
    version: 1,
    mistakes: [],
    bookmarks: [],
    history: [
      {
        date: '2026-09-18T12:00:00Z',
        mode: 'practice',
        module: 'module2',
        difficulty: 'easy',
        score: 8,
        total: 10,
        pct: 80,
        elapsedMs: 10000,
        bestStreak: 2,
      },
    ],
  }
  await page.getByLabel('Progress backup file').setInputFiles({
    name: 'backup.json',
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(backup)),
  })
  await expect(page.getByText(/Merge 1 attempts/)).toBeVisible()
  await page.getByRole('button', { name: 'Merge backup' }).click()
  await expect(page.getByRole('heading', { name: 'Your progress' })).toBeVisible()
  await expect(
    page.getByText('Backup merged. Existing progress was preserved.')
  ).toBeVisible()
})
