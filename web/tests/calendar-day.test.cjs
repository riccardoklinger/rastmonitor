const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')

const source = readFileSync(resolve(__dirname, '../src/lib/calendar-day.ts'), 'utf8')
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
const moduleExports = {}
runInNewContext(outputText, { exports: moduleExports, Date })

test('date selection is stable late in the day and across daylight-saving changes', () => {
  const now = new Date('2026-12-14T20:30:00Z')
  const days = moduleExports.calendarDaysAgo('2026-10-06', now)
  assert.equal(days, 69)
  assert.equal(moduleExports.offsetCalendarDate(days, now), '2026-10-06')
  assert.equal(moduleExports.offsetCalendarDate(1, new Date('2026-03-30T00:15:00Z')), '2026-03-29')
})
