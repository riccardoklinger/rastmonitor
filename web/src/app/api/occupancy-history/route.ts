import { NextResponse } from 'next/server'
import pool from '@/lib/db'

export async function GET(req: Request) {
  const params = new URL(req.url).searchParams
  const road = (params.get('road') ?? '').trim().toUpperCase()
  const operator = (params.get('operator') ?? '').trim().toLowerCase()
  const state = (params.get('state') ?? '').trim().toLowerCase()

  try {
    const { rows } = await pool.query(
      `WITH selected_sites AS (
         SELECT datex_id, total_spaces
         FROM parking_sites
         WHERE ($1 = '' OR UPPER(COALESCE(road_identifier, '')) = $1)
           AND ($2 = '' OR POSITION($2 IN LOWER(COALESCE(operator_name, ''))) > 0)
           AND ($3 = '' OR LOWER(COALESCE(state_name, '')) = $3)
       ),
       totals AS (
         SELECT SUM(total_spaces)::float8 AS capacity,
                COUNT(*)::int AS sites,
                COUNT(total_spaces)::int AS sites_with_capacity
         FROM selected_sites
       ),
       readings AS (
         SELECT DISTINCT ON (s.datex_id, bucket)
                s.datex_id, bucket, s.vehicle_count
         FROM parking_status s
         JOIN selected_sites p ON p.datex_id = s.datex_id
         CROSS JOIN LATERAL (
           SELECT date_bin('15 minutes', s.fetched_at, TIMESTAMPTZ '2000-01-01 00:00:00+00') AS bucket
         ) b
         WHERE s.fetched_at >= now() - INTERVAL '72 hours'
           AND s.fetched_at <= now()
         ORDER BY s.datex_id, bucket, s.fetched_at DESC, s.id DESC
       ),
       aggregated AS (
         SELECT bucket, SUM(vehicle_count)::float8 AS vehicles,
                COUNT(vehicle_count)::int AS reporting_sites
         FROM readings
         GROUP BY bucket
       ),
       buckets AS (
         SELECT generate_series(
           date_bin('15 minutes', now() - INTERVAL '72 hours', TIMESTAMPTZ '2000-01-01 00:00:00+00'),
           date_bin('15 minutes', now(), TIMESTAMPTZ '2000-01-01 00:00:00+00'),
           INTERVAL '15 minutes'
         ) AS bucket
       )
       SELECT b.bucket AS time, a.vehicles, COALESCE(a.reporting_sites, 0)::int AS reporting_sites,
              t.capacity, t.sites, t.sites_with_capacity
       FROM buckets b
       CROSS JOIN totals t
       LEFT JOIN aggregated a ON a.bucket = b.bucket
       ORDER BY b.bucket`,
      [road, operator, state],
    )
    return NextResponse.json(rows, { headers: { 'Cache-Control': 'no-store' } })
  } catch (error) {
    console.error('Could not load occupancy history:', error)
    return NextResponse.json({ error: 'Could not load occupancy history' }, { status: 500 })
  }
}
