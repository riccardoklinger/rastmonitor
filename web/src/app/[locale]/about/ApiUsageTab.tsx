import { useTranslations } from 'next-intl'
export default function ApiUsageTab() {
  const t = useTranslations('about')

  return (
    <section className="min-h-48 space-y-4 text-gray-700">
      <h2 className="text-2xl font-bold text-gray-900">{t('tabs.apiusage')}</h2>
      <h3 className="font-semibold text-gray-900">QGIS</h3>
      <p>
                 
        {t('apiUsageQgis_start')}{' '}
          <a
            href="https://rast-monitor.de/ogcapi/"
            target="_blank"
            rel="noopener noreferrer"
            className="text-blue-600 hover:underline"
          >
            {t('apiLink')}
          </a>{'.'}
          {t('apiUsageQgis_end')}
      </p>
          <ul style={{ listStyleType: 'disc' }}>
            <li>{t('qgis_1')}</li>
            <li>{t('qgis_2')}</li>
            <li>{t('qgis_3')}</li>
            <li>{t('qgis_4')}</li>
            <li>{t('qgis_5')}</li>
            <li>{t('qgis_6')}</li>
            
          </ul>
      <iframe
        className="aspect-video w-full border-0"
        title="RastMonitor – QGIS"
        src="https://www.youtube-nocookie.com/embed/H-TrR2klAhg"
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
        referrerPolicy="strict-origin-when-cross-origin"
        allowFullScreen
      />
      <p>
        <a
          href="https://www.youtube.com/watch?v=H-TrR2klAhg"
          target="_blank"
          rel="noopener noreferrer"
          className="text-blue-600 hover:underline"
        >
          YouTube ↗
        </a>
      </p>
    
         
      <h3 className="font-semibold text-gray-900">ArcGIS Pro</h3>
      <p>
        {t('apiUsageArcgis')}
      </p>
      <ul style={{ listStyleType: 'disc' }}>
            <li>{t('arcgis_1')}</li>
            <li>{t('arcgis_2')}</li>
            <li>{t('arcgis_3')}</li>
            <li>{t('arcgis_4')}</li>
            <li>{t('arcgis_5')}</li>
            <li>{t('arcgis_6')}</li>
            
          </ul>
          <p>
        {t('apiUsageArcgis2')}
      </p>
    </section>
  )
}
