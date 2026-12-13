const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')

const source = readFileSync(resolve(__dirname, '../src/lib/roadwork-date.ts'), 'utf8')
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
const moduleExports = {}
const errors = []
runInNewContext(outputText, { exports: moduleExports, Intl, Date, Number, console: { error: (...args) => errors.push(args) } })
const { formatRoadworkDate } = moduleExports

test('formats roadwork dates with two-digit day, month and year', () => {
  assert.equal(formatRoadworkDate('2026-04-01T10:00:00+02:00'), '01.04.26')
  assert.equal(formatRoadworkDate('2027-03-31T23:59:00+02:00'), '31.03.27')
})

test('uses German local dates and surfaces malformed input', () => {
  assert.equal(formatRoadworkDate('2026-03-28T23:30:00Z'), '29.03.26')
  assert.equal(formatRoadworkDate(''), '–')
  assert.equal(formatRoadworkDate('not-a-date'), '–')
  assert.equal(errors.length, 1)
})
