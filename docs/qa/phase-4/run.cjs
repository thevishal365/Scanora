const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require(process.env.SCANORA_QA_PLAYWRIGHT || 'playwright')

const fixtureUrl = new URL(process.env.SCANORA_QA_URL || 'http://127.0.0.1:8180')
assert.ok(['http:', 'https:'].includes(fixtureUrl.protocol) &&
  ['localhost', '127.0.0.1', '[::1]'].includes(fixtureUrl.hostname), 'QA only accepts loopback HTTP(S) origins.')
const base = fixtureUrl.origin
const fixtures = process.env.SCANORA_QA_FIXTURES
const axePath = process.env.SCANORA_QA_AXE
const output = process.env.SCANORA_QA_OUTPUT || path.join(__dirname, '../output/phase-4')
const errors = []
const audits = []
const sizes = [[320, 800], [390, 844], [768, 1024], [1024, 768], [1440, 900]]
fs.mkdirSync(output, { recursive: true })

async function screenshot(page, name) {
  await page.screenshot({ path: path.join(output, name + '.png'), animations: 'disabled' })
}

async function audit(page, name) {
  if (!(await page.evaluate(() => Boolean(window.axe)))) await page.addScriptTag({ path: axePath })
  const violations = await page.evaluate(async () => (await axe.run({
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
  })).violations.map(({ id, nodes }) => ({ id, selectors: nodes.map((node) => node.target) })))
  audits.push({ name, violations })
}

async function assertReflow(page) {
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true)
}

async function open(browser, width, height, { expire = false } = {}) {
  const page = await browser.newPage({ viewport: { width, height }, reducedMotion: 'reduce' })
  page.on('pageerror', (error) => errors.push(error.message))
  await page.route('**/*', async (route) => {
    if (!route.request().url().startsWith(base + '/')) return route.abort()
    if (expire && route.request().url().endsWith('/api/analyze/status')) {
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

async function upload(page, files) {
  await page.locator('#report-images').setInputFiles(files.map((file) => path.join(fixtures, file)))
  await page.getByRole('button', { name: new RegExp('Analyze ' + files.length + ' reports?', 'i') }).click()
}

async function results(page) {
  await page.getByRole('heading', { name: 'Report results', level: 1 }).waitFor()
}

async function providerCounts() {
  return (await fetch(base + '/qa/provider-counts')).json()
}

async function main() {
  if (!fixtures || !axePath) throw new Error('Set SCANORA_QA_FIXTURES and SCANORA_QA_AXE.')
  const browser = await chromium.launch({
    headless: true, executablePath: process.env.SCANORA_QA_CHROMIUM, args: ['--disable-logging'],
  })
  try {
    for (const [width, height] of sizes) {
      const page = await open(browser, width, height)
      await upload(page, ['synthetic-panel.pdf', 'synthetic-image.png'])
      await results(page)
      await assertReflow(page)
      await screenshot(page, 'overview-' + width)
      await page.getByRole('button', { name: 'All results', exact: true }).click()
      await assertReflow(page)
      await page.getByText('Matched native PDF text', { exact: true }).first().waitFor()
      await page.getByText('Partially matched native PDF text', { exact: true }).waitFor()
      await page.getByText('Independent verification unavailable', { exact: true }).waitFor()
      if (width === 320 || width === 1440) {
        const panel = page.getByRole('list', { name: 'Measurements from synthetic-panel.pdf' })
        await panel.evaluate((list) => list.parentElement.scrollIntoView({ block: 'start' }))
        await screenshot(page, 'evidence-' + width)
        await audit(page, 'all results ' + width)
      }
      await page.close()
    }

    const page = await open(browser, 1440, 900)
    const before = await providerCounts()
    await upload(page, ['synthetic-panel.pdf', 'synthetic-retry.pdf'])
    await page.getByText(/1 completed · 0 failed/).waitFor()
    await screenshot(page, 'concurrent-progress')
    await results(page)
    const incomplete = page.getByRole('region', { name: 'Analysis incomplete' })
    await incomplete.getByText(/1 of 2 uploaded reports/).waitFor()
    await audit(page, 'partial result')
    await screenshot(page, 'partial-completion')
    await page.setViewportSize({ width: 320, height: 800 })
    await assertReflow(page)
    await incomplete.evaluate((region) => region.scrollIntoView({ block: 'start' }))
    await audit(page, 'partial result 320')
    await screenshot(page, 'partial-completion-320')
    await page.setViewportSize({ width: 1440, height: 900 })

    const conflict = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'Analyte B' }) })
    assert.equal(await conflict.getByRole('img').count(), 0)
    await conflict.getByText('Unable to evaluate').waitFor()
    const opener = conflict.getByRole('button', { name: /View source.*Analyte B/ })
    await opener.click()
    const dialog = page.getByRole('dialog', { name: 'Source report' })
    await dialog.getByText(/Analyte B \| 9\.00/).waitFor()
    await dialog.getByText('Analyte B 19.50', { exact: true }).waitFor()
    await dialog.getByRole('img', { name: 'Original PDF page 1' }).waitFor()
    await audit(page, 'native source conflict')
    await screenshot(page, 'conflict-source')
    await dialog.getByRole('button', { name: 'Next page' }).click()
    await dialog.getByRole('img', { name: 'Original PDF page 2' }).waitFor()
    await page.keyboard.press('Escape')
    assert.equal(await opener.evaluate((node) => document.activeElement === node), true)

    await conflict.getByRole('button', { name: /Explain this finding/ }).click()
    const chat = page.getByRole('textbox', { name: /Ask a question about your report/i })
    await page.waitForFunction(() => document.querySelector('#report-chat-input')?.value === 'Can you explain this finding?')
    assert.equal(await chat.inputValue(), 'Can you explain this finding?')
    assert.equal((await providerCounts()).chat, before.chat)
    await screenshot(page, 'finding-draft')
    const outgoingChat = page.waitForRequest((request) => request.url() === base + '/api/chat')
    await page.getByRole('button', { name: 'Send question' }).click()
    assert.equal((await outgoingChat).postDataJSON().measurement_id, 'source-1:2')
    const citedFinding = page.getByRole('list', { name: 'Report sources' })
      .getByRole('button', { name: 'View source for Analyte B' })
    await citedFinding.waitFor()

    await incomplete.getByRole('button', { name: /Retry report: synthetic-retry.pdf/ }).click()
    await incomplete.getByText('Retrying this report…').waitFor()
    await citedFinding.waitFor()
    await incomplete.waitFor({ state: 'detached' })
    await page.getByText('Report added. Questions now use the updated analysis.').last().waitFor()
    assert.equal(await citedFinding.count(), 0)
    await page.getByRole('button', { name: 'All results', exact: true }).click()
    await page.getByRole('searchbox', { name: 'Search tests' }).fill('Recovered analyte')
    await page.getByRole('heading', { name: 'Recovered analyte' }).waitFor()
    await screenshot(page, 'retry-completed')
    const after = await providerCounts()
    assert.equal(after.native - before.native, 1)
    assert.equal(after.retry - (before.retry || 0), 2)

    await page.locator('input[type=file]').last().setInputFiles(path.join(fixtures, 'synthetic-image.png'))
    await page.getByRole('button', { name: 'Review replacement' }).click()
    await page.getByRole('dialog', { name: /Replace this analysis/ }).getByRole('button', { name: 'Replace Analysis' }).click()
    await results(page)
    await page.getByRole('button', { name: 'Source documents', exact: true }).click()
    await page.getByRole('heading', { name: 'synthetic-image.png' }).waitFor()
    await page.getByRole('button', { name: 'Clear Session', exact: true }).click()
    await page.getByRole('dialog', { name: /Clear this session/ }).getByRole('button', { name: 'Clear Session' }).click()
    await page.getByRole('heading', { name: 'Upload your reports' }).waitFor()
    assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0)
    await page.close()

    const stopped = await open(browser, 390, 844)
    const slow = fs.readFileSync(path.join(fixtures, 'synthetic-slow.pdf'))
    await stopped.locator('#report-images').setInputFiles([1, 2, 3].map((index) => ({
      name: 'synthetic-slow-' + index + '.pdf', mimeType: 'application/pdf',
      buffer: Buffer.concat([slow, Buffer.from('\n% ' + index + '\n')]),
    })))
    await stopped.getByRole('button', { name: 'Analyze 3 reports' }).click()
    await stopped.getByText(/2 processing · 1 queued/).waitFor()
    await screenshot(stopped, 'mobile-progress')
    await audit(stopped, 'mobile progress')
    await stopped.getByRole('button', { name: 'Stop analysis' }).click()
    await stopped.getByRole('region', { name: 'Upload your reports' }).getByText(/Analysis cancelled/).waitFor()
    assert.equal((await providerCounts()).slow, 2)
    assert.equal(await stopped.getByRole('heading', { name: 'Report results' }).count(), 0)
    await stopped.close()

    const expired = await open(browser, 390, 844, { expire: true })
    await upload(expired, ['synthetic-image.png'])
    await results(expired)
    await expired.getByRole('button', { name: 'Source documents', exact: true }).click()
    await expired.getByRole('button', { name: 'Open original' }).click()
    await expired.getByRole('img', { name: /Original report image/ }).waitFor()
    await expired.getByRole('region', { name: 'Upload your reports' }).getByText(/previous analysis has expired/).waitFor()
    assert.equal(await expired.locator('#source-document').count(), 0)
    await expired.close()

    console.log(JSON.stringify({ audits, errors }))
    assert.deepEqual(errors, [])
    assert.deepEqual(audits.flatMap((item) => item.violations), [])
    console.log('Phase 4 Chromium QA passed.')
  } finally {
    await browser.close()
  }
}

main().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
