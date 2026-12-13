import { NextRequest, NextResponse } from 'next/server'

export async function GET(request: NextRequest) {
  const offset = request.nextUrl.searchParams.get('offset') ?? '0'
  if (!/^\d+$/.test(offset) || !Number.isSafeInteger(Number(offset))) {
    return NextResponse.json({ error: 'Invalid offset' }, { status: 400 })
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
