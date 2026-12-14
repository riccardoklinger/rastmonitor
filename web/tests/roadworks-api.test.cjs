const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')
const { Client } = require('pg')

const source = readFileSync(resolve(__dirname, '../src/app/api/roadworks/route.ts'), 'utf8')
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })

function route(pool) {
  const exports = {}
  runInNewContext(outputText, {
    exports, URL, Date, Number, console, process, AbortSignal,
    require: name => {
      if (name === 'next/server') return { NextResponse: { json: (body, options) => ({ body, status: options?.status ?? 200 }) } }
      if (name === '@/lib/db') return { default: pool }
      throw new Error(`Unexpected import: ${name}`)
    },
  })
  return params => exports.GET({ nextUrl: new URL(`http://localhost/api/roadworks?${params}`) })
}

test('rejects invalid historical time parameters without querying the database', async () => {
  const get = route({ query: () => { throw new Error('Unexpected query') } })
  for (const params of [
    'date=2026-02-30', 'date=2026-10-06&at=2026-10-06T00%3A00%3A00.000Z',
    'at=not-a-date', 'offset=2147483648',
  ]) {
    assert.equal((await get(params)).status, 400, params)
  }
})

test('filters the latest publication by overall dates and selected instant', {
  skip: !process.env.ROADWORKS_TEST_DSN && 'ROADWORKS_TEST_DSN is not configured',
}, async () => {
  const client = new Client({ connectionString: process.env.ROADWORKS_TEST_DSN })
  await client.connect()
  try {
    await client.query(`
      CREATE TEMP VIEW v_roadworks_latest AS
      SELECT id, validity::jsonb, ST_GeomFromText('LINESTRING(7 52, 8 53)', 4326) AS geom
      FROM (VALUES
        (1, '{"status":"definedByValidityTimeSpec","start":"2026-10-12T12:00:00+02:00","end":"2027-10-29T10:00:00+02:00"}'),
        (2, '{"status":"definedByValidityTimeSpec","start":"2026-10-06T23:30:00+02:00","end":null}'),
        (3, '{"status":"active"}'),
        (4, '{"status":"definedByValidityTimeSpec","start":"2026-03-29T23:30:00+02:00","end":"2026-03-30T00:00:00+02:00"}')
      ) AS records(id, validity)
    `)
    const get = route(client)
    const ids = result => Array.from(result.body.features, feature => feature.id)
    assert.deepEqual(ids(await get('date=2026-10-06')), [2])
    assert.deepEqual(ids(await get('date=2026-10-12')), [1, 2])
    assert.deepEqual(ids(await get('date=2027-10-28')), [1, 2])
    assert.deepEqual(ids(await get('date=2027-10-29')), [1, 2])
    assert.deepEqual(ids(await get('date=2027-10-30')), [2])
    assert.deepEqual(ids(await get('date=2026-03-29')), [4])
    assert.deepEqual(ids(await get('date=2026-03-30')), [])
    assert.deepEqual(ids(await get('at=2026-10-12T09%3A59%3A59.000Z')), [2])
    assert.deepEqual(ids(await get('at=2026-10-12T10%3A00%3A00.000Z')), [1, 2])
    assert.deepEqual(ids(await get('at=2027-10-29T08%3A00%3A00.000Z')), [2])
  } finally {
    await client.end()
  }
})
