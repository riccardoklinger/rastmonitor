import { useTranslations } from 'next-intl'
import { Link } from '@/i18n/navigation'
import LocaleSwitcher from '@/components/LocaleSwitcher'
import { pageMetadata } from '@/lib/seo'
import AboutTab from './AboutTab'
import AboutTabs from './AboutTabs'
import ApiUsageTab from './ApiUsageTab'
import HelpTab from './HelpTab'

export function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  return pageMetadata(params, '/about')
}

export default function About() {
  const t = useTranslations('about')

  return (
    <main className="min-h-screen bg-gray-50 py-12 px-4">
      <div className="max-w-2xl mx-auto bg-white rounded-xl shadow p-8 space-y-6">
        <div className="flex items-center justify-between">
          <Link href="/" className="text-sm text-blue-600 hover:underline">{t('back')}</Link>
          <LocaleSwitcher />
        </div>

        <AboutTabs
          labels={{ about: t('tabs.about'), apiusage: t('tabs.apiusage'), help: t('tabs.help') }}
          content={{ about: <AboutTab />, apiusage: <ApiUsageTab />, help: <HelpTab /> }}
        />
      </div>
    </main>
  )
}
