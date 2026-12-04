const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const engines = require(process.env.SCANORA_QA_PLAYWRIGHT || 'playwright')
const engine = process.env.SCANORA_QA_ENGINE || 'chromium'
assert.ok(['chromium', 'firefox', 'webkit'].includes(engine), 'Choose chromium, firefox, or webkit for QA.')

const base = new URL(process.env.SCANORA_QA_URL || 'http://127.0.0.1:8184').origin
const apiBase = new URL(process.env.SCANORA_QA_API_URL || base).origin
const ignoreHTTPSErrors = process.env.SCANORA_QA_LOCAL_TLS === '1'
for (const origin of [base, apiBase]) {
  const url = new URL(origin)
  assert.ok(['http:', 'https:'].includes(url.protocol) &&
    ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname), 'QA only accepts loopback HTTP(S) origins.')
}
const fixtures = process.env.SCANORA_QA_FIXTURES
const axePath = process.env.SCANORA_QA_AXE
const out = process.env.SCANORA_QA_OUTPUT || path.join(__dirname, '../output', `phase-5-${engine}`)
const audits = []
const errors = []
const widths = [[320, 800], [390, 844], [768, 1024], [1024, 768], [1440, 900]]
fs.mkdirSync(out, { recursive: true })

const shot = (page, name) => page.screenshot({ path: path.join(out, name + '.png'), animations: 'disabled' })
const composer = (page) => page.getByRole('textbox', { name: /Ask a question about your report/i })
const chatTitle = (page) => page.getByRole('heading', { name: 'Ask Scanora' })
const scroll = (locator, block = 'start') => locator.evaluate((element, block) => element.scrollIntoView({ block }), block)

async function submit(page, question) {
  if (typeof question === 'string') await composer(page).fill(question)
  await page.getByRole('button', { name: 'Send question' }).click()
}

async function audit(page, name) {
  if (!(await page.evaluate(() => Boolean(window.axe)))) await page.evaluate(fs.readFileSync(axePath, 'utf8') + '\n;void 0;')
  const violations = await page.evaluate(async () => (await axe.run({
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
  })).violations.map(({ id, nodes }) => ({ id, selectors: nodes.map((node) => node.target) })))
  audits.push({ name, violations })
}

async function reflow(page) {
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true)
}

async function openPage(browser, width, height, shortExpiry = false) {
  const page = await browser.newPage({ viewport: { width, height }, reducedMotion: 'reduce', ignoreHTTPSErrors })
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'error' && /violat.*(?:content.security.policy|CSP)/i.test(message.text())) {
      errors.push('Browser blocked an application resource under CSP.')
    }
  })
  await page.route('**/*', async (route) => {
    const url = route.request().url()
    if (url.startsWith('blob:' + base + '/')) return route.continue()
    if (![base, apiBase].some((origin) => url.startsWith(origin + '/'))) return route.abort()
    if (shortExpiry && route.request().method() === 'POST' && route.request().url() === apiBase + '/api/analyze/status') {
      const response = await route.fetch()
      const json = await response.json()
      if (json.success) json.expires_in_seconds = 4
      return route.fulfill({ response, json })
    }
    return route.continue()
  })
  await page.goto(base)
  return page
}

async function setup(browser, width, height, files, shortExpiry = false) {
  const page = await openPage(browser, width, height, shortExpiry)
  await page.locator('#report-images').setInputFiles(files.map((file) => path.join(fixtures, file)))
  await page.getByRole('button', { name: new RegExp('Analyze ' + files.length + ' reports?', 'i') }).click()
  await chatTitle(page).waitFor()
  return page
}

async function run() {
  if (!fixtures || !axePath) throw new Error('Set SCANORA_QA_FIXTURES and SCANORA_QA_AXE.')
  const browser = await engines[engine].launch(engine === 'chromium'
    ? { headless: true, executablePath: process.env.SCANORA_QA_CHROMIUM, args: ['--disable-logging'] }
    : { headless: true })
  try {
    const landing = await openPage(browser, 390, 844)
    await landing.getByRole('heading', { name: 'Understand your medical reports.' }).waitFor()
    await audit(landing, 'landing')
    const skip = landing.getByRole('link', { name: 'Skip to main content' })
    if (engine === 'webkit') {
      // Playwright WebKit here skips links during sequential focus navigation.
      await skip.focus()
    } else {
      await landing.keyboard.press('Tab')
    }
    assert.equal(await skip.evaluate((node) => node === document.activeElement), true)
    await landing.keyboard.press('Enter')
    assert.equal(await landing.locator('main').evaluate((node) => node === document.activeElement), true)
    await landing.locator('#report-images').setInputFiles({
      name: 'synthetic-invalid.txt', mimeType: 'text/plain', buffer: Buffer.from('synthetic invalid file'),
    })
    const invalid = landing.getByRole('alert', { name: 'File validation' })
    await invalid.getByText('Some files could not be added').waitFor()
    await audit(landing, 'file validation')
    const bytes = Array.from(fs.readFileSync(path.join(fixtures, 'synthetic-slow.pdf')))
    await landing.locator('.scanora-dropzone').evaluate((node, bytes) => {
      const dataTransfer = new DataTransfer()
      dataTransfer.items.add(new File([new Uint8Array(bytes)], 'synthetic-slow.pdf', { type: 'application/pdf' }))
      node.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer }))
    }, bytes)
    const start = landing.getByRole('button', { name: 'Analyze 1 report' })
    await start.waitFor()
    await audit(landing, 'selected synthetic file')
    await start.click()
    const stop = landing.getByRole('button', { name: 'Stop analysis' })
    await stop.waitFor()
    await audit(landing, 'analysis progress')
    await stop.click()
    await landing.getByRole('button', { name: /Analyze 1 report|Choose files|Add reports/ }).first().waitFor()
    await landing.close()

    for (const [width, height] of widths) {
      const page = await setup(browser, width, height, ['synthetic-panel.pdf', 'synthetic-image.png'])
      await scroll(chatTitle(page))
      await reflow(page)
      await shot(page, 'empty-' + width)
      if (width === 320) await audit(page, 'empty chat 320')
      await page.getByRole('button', { name: 'Explain this finding: Analyte B' }).click()
      await page.waitForFunction(() => document.querySelector('#report-chat-input')?.value === 'Can you explain this finding?')
      await page.locator('.scanora-chat-scope').getByText(/About Analyte B/).waitFor()
      if (width === 390 || width === 1440) await shot(page, 'draft-' + width)
      const generation = page.waitForRequest((request) => request.url() === apiBase + '/api/chat' && request.method() === 'POST')
      await submit(page)
      assert.equal((await generation).postDataJSON().measurement_id, 'source-1:2')
      await page.getByText(/Native PDF text disagrees with part/).waitFor()
      const sources = page.getByRole('list', { name: 'Report sources' })
      await sources.getByText('19.50', { exact: false }).waitFor()
      await reflow(page)
      await scroll(sources, 'center')
      await shot(page, 'answer-' + width)
      if (width === 320) await audit(page, 'grounded chat 320')
      if (width === 1440) {
        const cite = sources.getByRole('button', { name: 'View source for Analyte B' })
        await cite.click()
        const dialog = page.getByRole('dialog', { name: 'Source report' })
        await dialog.getByText(/Analyte B \| 9\.00/).waitFor()
        await dialog.getByRole('img', { name: 'Original PDF page 1' }).waitFor()
        await audit(page, 'citation and original')
        await shot(page, 'citation-original')
        await dialog.getByRole('button', { name: 'Next page' }).click()
        await dialog.getByRole('img', { name: 'Original PDF page 2' }).waitFor()
        await dialog.getByRole('button', { name: 'Previous page' }).click()
        await dialog.getByRole('img', { name: 'Original PDF page 1' }).waitFor()
        await page.keyboard.press('Escape')
        assert.equal(await cite.evaluate((node) => document.activeElement === node), true)
        await page.evaluate(() => {
          Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
            async writeText(text) { window.copiedSyntheticAnswer = text },
          } })
        })
        await page.getByRole('button', { name: 'Copy answer' }).click()
        await page.getByText('Answer copied.').waitFor()
        assert.match(await page.evaluate(() => window.copiedSyntheticAnswer), /Analyte B.*19\.50/s)
        assert.match(await page.evaluate(() => window.copiedSyntheticAnswer), /Educational information only/)
        assert.doesNotMatch(await page.evaluate(() => window.copiedSyntheticAnswer), /source-1|analysis_version/)
        await page.getByRole('button', { name: 'Try another answer' }).click()
        await page.getByRole('button', { name: 'Try another answer' }).waitFor()
        await page.waitForFunction(() => document.querySelector('[aria-label="Chat status"]')?.textContent === 'Answer ready.')
        assert.equal(await page.getByText('Can you explain this finding?', { exact: true }).count(), 1)
        await page.getByRole('button', { name: 'Explain this finding: Synthetic image analyte' }).click()
        await submit(page)
        await page.getByText(/Independent confirmation was unavailable for at least one/).waitFor()
        await scroll(page.getByText(/Independent confirmation was unavailable for at least one/), 'center')
        await shot(page, 'unverified')
        await page.getByRole('button', { name: 'View source for Synthetic image analyte' }).click()
        const originalImage = dialog.getByRole('img', { name: 'Original report image: synthetic-image.png' })
        await originalImage.waitFor()
        await page.waitForFunction(() => document.querySelector('.scanora-source-viewer img')?.naturalWidth > 0)
        await page.keyboard.press('Escape')
        await page.getByRole('button', { name: 'All results', exact: true }).click()
        const query = page.getByRole('searchbox', { name: 'Search tests' })
        await query.pressSequentially('No synthetic match')
        await page.getByText('No measurements match these filters.').waitFor()
        await page.getByRole('button', { name: 'Reset filters' }).click()
        await audit(page, 'results workspace')
      }
      await page.close()
    }

    const mobile = await setup(browser, 390, 844, ['synthetic-panel.pdf'])
    await submit(mobile, 'Slow response')
    await mobile.getByText('Preparing an answer…').waitFor()
    await scroll(mobile.getByText('Preparing an answer…'), 'center')
    await shot(mobile, 'generating')
    await mobile.getByRole('button', { name: 'Stop', exact: true }).click()
    await mobile.getByText('Stopped in Scanora.').waitFor()
    await shot(mobile, 'stopped')
    await submit(mobile, 'Retry scenario')
    await mobile.getByRole('alert').getByText(/could not read the chat reply reliably/).waitFor()
    await audit(mobile, 'retry on mobile')
    await shot(mobile, 'failed-retry')
    await mobile.getByRole('button', { name: 'Try again' }).click()
    await mobile.getByText('Synthetic educational answer.').waitFor()
    assert.equal(await mobile.getByText('Retry scenario', { exact: true }).count(), 1)

    await submit(mobile, 'What is PCV?')
    await mobile.getByText('PCV stands for packed cell volume, also called hematocrit.').waitFor()
    assert.equal(await mobile.getByRole('list', { name: 'Report sources' }).count(), 0)
    await submit(mobile, 'What is my PCV value?')
    await mobile.getByText(/Extracted PCV result: 41\.00 %/).waitFor()
    await mobile.getByRole('list', { name: 'Report sources' }).getByRole('button', { name: 'View source for PCV' }).waitFor()
    assert.equal(await mobile.getByText(/ninety-nine/).count(), 0)

    await mobile.getByLabel('Reply language').selectOption('hi')
    await submit(mobile, 'संदर्भ अंतराल का क्या मतलब है?')
    const hindi = mobile.getByText(/लैब रिपोर्ट में दिया गया/).first()
    await hindi.waitFor()
    await scroll(hindi, 'center')
    await shot(mobile, 'hindi')
    await mobile.getByLabel('Reply language').selectOption('hi-Latn')
    await submit(mobile, 'Reference range ka kya matlab hai?')
    const mixed = mobile.getByText(/Printed reference range result ko/).first()
    await mixed.waitFor()
    await scroll(mixed, 'center')
    await shot(mobile, 'hinglish')

    await mobile.getByLabel('Reply language').selectOption('en')
    await submit(mobile, 'Long formatting answer')
    const formatted = mobile.getByRole('heading', { name: 'Understanding the printout' })
    await formatted.waitFor()
    await scroll(formatted)
    await reflow(mobile)
    await shot(mobile, 'long-markdown')
    await mobile.setViewportSize({ width: 640, height: 800 })
    await mobile.addStyleTag({ content: 'html { zoom: 2 }' })
    await reflow(mobile)
    await scroll(formatted)
    await shot(mobile, 'zoom-200-percent')
    await mobile.close()

    const updated = await setup(browser, 1024, 768, ['synthetic-panel.pdf', 'synthetic-retry.pdf'])
    await updated.getByRole('heading', { name: 'Analysis incomplete' }).waitFor()
    await submit(updated, 'Which reports are included in this analysis?')
    const partial = updated.getByText(/This analysis is incomplete\. 1 uploaded report/)
    await partial.waitFor()
    await audit(updated, 'partial analysis')
    await scroll(partial, 'center')
    await shot(updated, 'partial-report')
    await updated.getByRole('button', { name: 'Retry report: synthetic-retry.pdf' }).click()
    await updated.getByText('Report added. Questions now use the updated analysis.').last().waitFor()
    assert.equal(await updated.getByText('Only successfully processed reports are in this conversation.').count(), 0)
    await scroll(chatTitle(updated))
    await shot(updated, 'updated-context')
    await updated.locator('input[type="file"]').setInputFiles(path.join(fixtures, 'synthetic-image.png'))
    const replacement = updated.getByRole('button', { name: 'Review replacement' })
    await replacement.click()
    const confirmation = updated.getByRole('dialog', { name: 'Replace this analysis?' })
    await confirmation.waitFor()
    await audit(updated, 'replacement confirmation')
    for (const key of ['Tab', 'Shift+Tab', 'Shift+Tab']) {
      await updated.keyboard.press(key)
      assert.equal(await confirmation.evaluate((node) => node.contains(document.activeElement)), true)
    }
    await updated.keyboard.press('Escape')
    assert.equal(await replacement.evaluate((node) => document.activeElement === node), true)
    await replacement.click()
    await confirmation.getByRole('button', { name: 'Replace Analysis' }).click()
    await updated.getByRole('button', { name: 'Explain this finding: Synthetic image analyte' }).waitFor()
    assert.equal(await updated.getByRole('button', { name: 'Explain this finding: Analyte B' }).count(), 0)
    await updated.getByRole('button', { name: 'Clear Session', exact: true }).click()
    await updated.getByRole('dialog', { name: 'Clear this session?' }).getByRole('button', { name: 'Clear Session' }).click()
    await updated.getByRole('heading', { name: 'Understand your medical reports.' }).waitFor()
    await updated.close()

    const expired = await setup(browser, 390, 844, ['synthetic-panel.pdf'], true)
    await submit(expired, 'Slow response')
    await expired.getByRole('region', { name: 'Upload your reports' }).getByText(/previous analysis has expired/).waitFor()
    assert.equal(await composer(expired).count(), 0)
    await audit(expired, 'expired session')
    await shot(expired, 'expired-context')
    await expired.close()

    console.log(JSON.stringify({ audits, errors }))
    assert.deepEqual(errors, [])
    assert.deepEqual(audits.flatMap(({ violations }) => violations), [])
    console.log('Scanora browser QA passed in ' + engine + '.')
  } finally {
    await browser.close()
  }
}

run().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
