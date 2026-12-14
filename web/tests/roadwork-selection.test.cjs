const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')

const source = readFileSync(resolve(__dirname, '../src/lib/roadwork-selection.ts'), 'utf8')
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
const moduleExports = {}
runInNewContext(outputText, { exports: moduleExports, String })

test('selects only the requested segment across numeric and string IDs', () => {
  const first = { properties: { id: 12 }, geometry: { type: 'LineString', coordinates: [[7, 52], [8, 52]] } }
  const second = { properties: { id: '13' }, geometry: { type: 'LineString', coordinates: [[8, 52], [9, 52]] } }
  assert.equal(moduleExports.findRoadworkFeature([first, second], '12'), first)
  assert.equal(moduleExports.findRoadworkFeature([first, second], '13'), second)
  assert.equal(moduleExports.findRoadworkFeature([first, second], '14'), undefined)
})
