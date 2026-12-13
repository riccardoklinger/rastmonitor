'use client'

import { useEffect, useState } from 'react'
import { useLocale, useTranslations } from 'next-intl'
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

interface HistoryRow {
  time: string
  vehicles: number | null
  reporting_sites: number
  capacity: number | null
  sites: number
  sites_with_capacity: number
}

interface Props {
  road: string
  operator: string
  state: string
}

export default function OccupancyHistory({ road, operator, state }: Props) {
  const t = useTranslations('analysis')
  const locale = useLocale()
  const [rows, setRows] = useState<HistoryRow[] | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams({ road, operator, state })
    setRows(null)
    setError(false)
    async function load() {
      try {
        const response = await fetch(`/api/occupancy-history?${params}`, {
          signal: controller.signal,
          cache: 'no-store',
        })
        if (!response.ok) throw new Error(`Occupancy history request failed (${response.status})`)
        const data: HistoryRow[] = await response.json()
        if (!controller.signal.aborted) {
          setRows(data)
          setError(false)
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          console.error('Could not load occupancy history:', err)
          setError(true)
        }
      }
    }
    void load()
    const interval = window.setInterval(load, 15 * 60 * 1000)
    return () => {
      controller.abort()
      window.clearInterval(interval)
    }
  }, [road, operator, state])

  const formatDate = (time: string) => new Date(time).toLocaleString(locale, {
    day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
  })
  const scope = state || operator || road || t('germany')
  const latest = rows?.at(-1)
  const latestReported = rows?.slice().reverse().find(row => row.vehicles !== null)
  const hasReadings = rows?.some(row => row.vehicles !== null)

  return (
    <section aria-labelledby="occupancy-history-title" className="max-h-[calc(100dvh-230px)] overflow-y-auto rounded-lg bg-white p-3 text-xs shadow-lg">
      <h2 id="occupancy-history-title" className="font-semibold text-gray-800">{t('title')} · {scope}</h2>
      {error ? (
        <p role="alert" className="mt-2 text-red-700">{t('error')}</p>
      ) : !rows ? (
        <p className="mt-2 text-gray-500">{t('loading')}</p>
      ) : (
        <div className="mt-2 space-y-2">
          <div className="flex flex-wrap gap-x-3 gap-y-1">
            <span className="text-blue-700">● {t('reported')}</span>
            <span className="text-gray-600">● {t('capacity')}: {latest?.capacity == null ? '–' : latest.capacity.toLocaleString(locale)}</span>
          </div>
          {!hasReadings && <p className="text-gray-500">{t('noReadings')}</p>}
          {latestReported && (
            <p className="text-gray-700">
              {formatDate(latestReported.time)}: {latestReported.vehicles?.toLocaleString(locale)} ·{' '}
              {t('reportingCoverage', { known: latestReported.reporting_sites, total: latestReported.sites })}
            </p>
          )}
          <div className="h-36 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={rows} margin={{ top: 5, right: 8, left: 0, bottom: 0 }}>
                <XAxis dataKey="time" tickFormatter={formatDate} minTickGap={55} tick={{ fontSize: 10 }} />
                <YAxis width={48} tick={{ fontSize: 10 }} tickFormatter={value => Number(value).toLocaleString(locale)} />
                <Tooltip
                  labelFormatter={value => {
                    const row = rows.find(item => item.time === String(value))
                    return `${formatDate(String(value))} · ${t('reportingCoverage', { known: row?.reporting_sites ?? 0, total: row?.sites ?? 0 })}`
                  }}
                  formatter={(value, name) => [
                    typeof value === 'number' ? value.toLocaleString(locale) : '–',
                    name === 'vehicles' ? t('reported') : t('capacity'),
                  ]}
                />
                <Line type="linear" dataKey="vehicles" name="vehicles" stroke="#2563eb" dot={{ r: 2 }} isAnimationActive={false} connectNulls={false} />
                <Line type="linear" dataKey="capacity" name="capacity" stroke="#6b7280" strokeDasharray="4 3" dot={false} isAnimationActive={false} connectNulls={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <p className="text-gray-600">{t('method')}</p>
          {latest && <p className="text-gray-600">{t('capacityCoverage', { known: latest.sites_with_capacity, total: latest.sites })}</p>}
          <p className="text-gray-500">{t('availabilityNote')}</p>
        </div>
      )}
    </section>
  )
}
