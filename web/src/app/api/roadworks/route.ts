import { NextRequest, NextResponse } from 'next/server'
import pool from '@/lib/db'

export async function GET(request: NextRequest) {
  const offset = request.nextUrl.searchParams.get('offset') ?? '0'
  if (!/^\d+$/.test(offset) || !Number.isSafeInteger(Number(offset)) || Number(offset) > 2147483647) {
    return NextResponse.json({ error: 'Invalid offset' }, { status: 400 })
  }

  const date = request.nextUrl.searchParams.get('date')
  const at = request.nextUrl.searchParams.get('at')
  if (date !== null || at !== null) {
    const dateTime = date === null ? null : new Date(`${date}T00:00:00Z`)
    const instant = at === null ? null : new Date(at)
    if (
      (date !== null && at !== null) ||
      (date !== null && (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !dateTime ||
        Number.isNaN(dateTime.getTime()) || dateTime.toISOString().slice(0, 10) !== date)) ||
      (at !== null && (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(at) ||
        !instant || Number.isNaN(instant.getTime()) || instant.toISOString() !== at))
    ) {
      return NextResponse.json({ error: 'Invalid roadwork time' }, { status: 400 })
    }

    try {
      const interval = date !== null
        ? `((validity->>'start')::timestamptz < (($1::date + 1)::timestamp AT TIME ZONE 'Europe/Berlin')
            AND (validity->>'end' IS NULL OR (validity->>'end')::timestamptz > ($1::date::timestamp AT TIME ZONE 'Europe/Berlin')))`
        : `((validity->>'start')::timestamptz <= $1::timestamptz
            AND (validity->>'end' IS NULL OR (validity->>'end')::timestamptz > $1::timestamptz))`
      const { rows } = await pool.query(`
        SELECT id, ST_AsGeoJSON(geom)::json AS geometry,
               to_jsonb(v) - 'geom' - 'validity' AS properties
        FROM v_roadworks_latest v
        WHERE validity->>'status' = 'definedByValidityTimeSpec'
          AND validity->>'start' IS NOT NULL AND ${interval}
        ORDER BY id
        LIMIT 10000 OFFSET $2
      `, [date ?? at, Number(offset)])
      return NextResponse.json({
        type: 'FeatureCollection',
        features: rows.map(row => ({ type: 'Feature', id: row.id, geometry: row.geometry, properties: row.properties })),
      }, { headers: { 'Cache-Control': 'no-store' } })
    } catch (error) {
      console.error('Historical roadworks request failed:', error)
      return NextResponse.json({ error: 'Roadworks unavailable' }, { status: 502 })
    }
  }

  const base = process.env.OGC_API_URL ?? 'http://localhost:9000'
  const url = new URL('/collections/roadworks_current/items', base)
  url.searchParams.set('limit', '10000')
  url.searchParams.set('offset', offset)
  url.searchParams.set('f', 'json')
  try {
    const response = await fetch(url, { cache: 'no-store', signal: AbortSignal.timeout(30000) })
    if (!response.ok) throw new Error(`OGC API returned ${response.status}`)
    const data: unknown = await response.json()
    return NextResponse.json(data, { headers: { 'Cache-Control': 'no-store' } })
  } catch (error) {
    console.error('Roadworks OGC API request failed:', error)
    return NextResponse.json({ error: 'Roadworks unavailable' }, { status: 502 })
  }
}
