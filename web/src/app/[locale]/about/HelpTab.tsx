import { useTranslations } from 'next-intl'

export default function HelpTab() {
  const t = useTranslations('about')

  return (
    <section className="min-h-48 space-y-4 text-gray-700">
      <h2 className="text-2xl font-bold text-gray-900">{t('tabs.help')}</h2>
      <h3 className="font-semibold text-gray-900">Hello</h3>
      <p>
        Lorem ipsum dolor sit amet, consectetur adipiscing elit. Sed do
        eiusmod tempor incididunt ut labore et dolore magna aliqua. Ut
        enim ad minim veniam, quis nostrud exercitation ullamco laboris
        nisi ut aliquip ex ea commodo consequat.
      </p>
      <p>
        Duis aute irure dolor fasaf in reprehenderit in voluptate velit esse
        cillum dolore eu fugiat nulla pariatur. Excepteur sint occaecat
        cupidatat non proident, sunt in culpa qui officia deserunt mollit
        anim id est laborum.
      </p>
    </section>
  )
}
