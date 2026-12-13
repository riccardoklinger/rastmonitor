import { useTranslations } from 'next-intl'

const sections = ['map', 'details', 'time', 'filters', 'analysis', 'reachability', 'data', 'basemaps'] as const

export default function HelpTab() {
  const about = useTranslations('about')
  const t = useTranslations('help')

  return (
    <div className="min-h-48 space-y-6 text-gray-700">
      <h2 className="text-2xl font-bold text-gray-900">{about('tabs.help')}</h2>
      {sections.map(section => (
        <section key={section} className="space-y-2">
          <h3 className="text-lg font-semibold text-gray-900">{t(`${section}.title`)}</h3>
          <p>{t(`${section}.text`)}</p>
        </section>
      ))}
    </div>
  )
}
