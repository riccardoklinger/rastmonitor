import type { MetadataRoute } from 'next'
import { routing } from '@/i18n/routing'
import { languageAlternates, localizedUrl, SEO_PATHS } from '@/lib/seo'

export default function sitemap(): MetadataRoute.Sitemap {
  return SEO_PATHS.flatMap(path =>
    routing.locales.map(locale => ({
      url: localizedUrl(locale, path),
      alternates: { languages: languageAlternates(path) },
    }))
  )
}
