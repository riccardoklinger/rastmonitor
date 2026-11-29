import type { Metadata } from 'next'
import { hasLocale } from 'next-intl'
import { getTranslations } from 'next-intl/server'
import { notFound } from 'next/navigation'
import { routing } from '@/i18n/routing'
import { SITE_URL } from '@/lib/site'

export const SEO_PATHS = ['', '/about', '/table', '/downloads', '/impressum'] as const
export type SeoPath = (typeof SEO_PATHS)[number]

export function localizedUrl(locale: (typeof routing.locales)[number], path: SeoPath) {
  return `${SITE_URL}/${locale}${path}`
}

export function languageAlternates(path: SeoPath) {
  return {
    ...Object.fromEntries(routing.locales.map(locale => [locale, localizedUrl(locale, path)])),
    'x-default': `${SITE_URL}${path}`,
  }
}

export async function pageMetadata(params: Promise<{ locale: string }>, path: SeoPath): Promise<Metadata> {
  const { locale } = await params
  if (!hasLocale(routing.locales, locale)) notFound()
  const t = await getTranslations({ locale })
  const brand = t('metadata.title')
  const summary = t('metadata.description')
  const pages: Record<SeoPath, { title: string; description: string }> = {
    '': { title: `${summary} | ${brand}`, description: summary },
    '/table': { title: `${t('table.title')} | ${brand}`, description: `${t('table.title')}: ${summary}` },
    '/about': { title: `${t('about.title')} – ${summary}`, description: t('about.whatText1') },
    '/downloads': { title: `${t('downloads.title')} | ${brand}`, description: t('downloads.description') },
    '/impressum': {
      title: `${t('impressum.title')} | ${brand}`,
      description: `${t('impressum.title')}: ${t('impressum.disclaimerText1')}`,
    },
  }
  const { title, description } = pages[path]
  const canonical = localizedUrl(locale, path)
  const image = { url: '/social-preview.png', width: 1200, height: 630, alt: brand }

  return {
    metadataBase: new URL(SITE_URL),
    title,
    description,
    alternates: { canonical, languages: languageAlternates(path) },
    openGraph: {
      type: 'website',
      siteName: brand,
      url: canonical,
      title,
      description,
      images: [image],
    },
    twitter: { card: 'summary_large_image', title, description, images: [image] },
  }
}
