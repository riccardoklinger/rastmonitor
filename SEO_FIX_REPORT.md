# SEO-Korrekturen: Abschlussbericht

- **Stand:** 29. November 2026
- **Branch:** `seo/technical-corrections`
- **Grundlagen:** `SEO_AUDIT.md` und `SEO_EXTERNAL_VALIDATION.md` aus dem Audit.

Die Änderungen sind lokal implementiert und getestet. Es wurde kein Produktions-Deployment durchgeführt und keine Produktionsdatenbank angesprochen.

## Unterstützte Sprachen

Die bestehende Konfiguration in [routing.ts](web/src/i18n/routing.ts) bleibt die zentrale Sprachliste:

| Code | Sprache | Code | Sprache |
|---|---|---|---|
| `de` | Deutsch | `en` | Englisch |
| `es` | Spanisch | `fr` | Französisch |
| `it` | Italienisch | `no` | Norwegisch |
| `pl` | Polnisch | `pt` | Portugiesisch |
| `ro` | Rumänisch | `ru` | Russisch |
| `da` | Dänisch | `sv` | Schwedisch |

Alle zwölf Sprachen und die vorhandenen URL-Pfade bleiben erhalten. Die externe Validierung hatte die zwölf Sprachen und fünf Seitentypen öffentlich auf Erreichbarkeit geprüft; die neue Implementierung wurde für alle 60 Kombinationen lokal geprüft.

## Behobene Befunde

- **Canonical:** Jede der fünf öffentlichen Seiten pro Sprache erhält einen absoluten, selbstreferenzierenden Canonical auf `https://rast-monitor.de`. Query- und Trackingparameter werden nicht in den Canonical aufgenommen. Nicht vorhandene Seiten liefern 404 und keine Canonical- oder hreflang-Angaben.
- **hreflang:** Die vorher vorhandenen HTTP-Header wurden durch eine einzige Implementierung in den HTML-Seitenmetadaten ersetzt. Für jeden Seitentyp werden alle zwölf Sprachvarianten, der Selbstverweis und ein optionales `x-default` erzeugt. Die irreführenden Middleware-Alternativen auf 404-Seiten entfallen. HTML-`lang` bleibt sprachspezifisch.
- **Sitemap und Robots:** `/sitemap.xml` enthält 60 kanonische URLs mit Sprachalternativen; `/robots.txt` erlaubt Crawling und verweist auf diese Sitemap. API- und Rendering-Ressourcen werden nicht gesperrt.
- **Metadaten:** Startseite und Unterseiten erhalten sprach- und seitenspezifische Titles und Descriptions aus den vorhandenen Übersetzungen. Open Graph und Twitter erhalten passende Werte; das bestehende Bild bleibt erhalten.
- **Rendering:** Im Navigationsmenü der Startseite stehen jetzt eine H1 und ein lokalisierter Erklärungstext im initialen HTML und sind beim Öffnen des Menüs sichtbar. Die Tabelle enthält eine lokalisierte Beschreibung im initialen HTML. Sie zeigt initial den Ladezustand statt fälschlich „Keine Daten“; Standortdaten werden weiterhin clientseitig geladen.
- **Übersetzung:** Der Tabellenfilter verwendet den vorhandenen Schlüssel `filters.roadExample` statt des fehlenden `table.roadExample`.
- **www:** Für von der Next.js-Middleware verarbeitete Seiten leitet `www.rast-monitor.de` per 308 auf den bevorzugten Host um und erhält Pfad und Query. API-Routen und vom Matcher ausgenommene Ressourcen wurden nicht umgeleitet oder geändert.

Die gemeinsame Implementierung für URLs, Canonicals, Sprachalternativen und Metadaten liegt in [seo.ts](web/src/lib/seo.ts); die Produktionsdomain ist zentral in [site.ts](web/src/lib/site.ts) definiert. Die Sitemap verwendet dieselben Sprach- und URL-Daten.

## Nicht reproduzierte bzw. nicht vorliegende Fehler

- Ein fehlendes hreflang war im Ausgangsaudit **nicht** nachgewiesen: Die Live-Site lieferte gültige HTTP-`Link`-Header. Der Wechsel zu HTML-Tags ist eine konsistente Umsetzung zusammen mit Canonicals, keine Reparatur eines fehlenden Live-hreflang.
- Die Root-URL leitete nicht grundsätzlich nach Englisch um. Die bestehende Verhandlung anhand Spracheinstellungen und Cookie bleibt unverändert. Ein Redirect nach `/en` allein ist kein SEO-Fehler.
- Die frühere 404 für `/robots.txt` war keine pauschale Google-Crawlsperre. Die neue Datei dient ausdrücklich der Sitemap-Auffindbarkeit und erlaubt das Crawling.
- Der `noindex`-Tag auf 404-Seiten ist erwartbar; auf den 60 geprüften Landingpages wurde kein versehentliches `noindex` festgestellt.

## Vorher und nachher

**Vorher:** tatsächliches Produktions-HTML aus dem Audit für `/de`:

```html
<html lang="de">
<title>RastMonitor</title>
<meta name="description" content="Lkw-Parkplatzauslastung in Deutschland">
```

Kein HTML-Canonical; `hreflang` wurde stattdessen im HTTP-`Link`-Header ausgeliefert.

**Nachher:** tatsächlich aus dem lokalen Produktions-Build für `/de`:

```html
<html lang="de">
<title>Lkw-Parkplatzauslastung in Deutschland | RastMonitor</title>
<meta name="description" content="Lkw-Parkplatzauslastung in Deutschland">
<link rel="canonical" href="https://rast-monitor.de/de">
<link rel="alternate" hreflang="de" href="https://rast-monitor.de/de">
<link rel="alternate" hreflang="en" href="https://rast-monitor.de/en">
<link rel="alternate" hreflang="pl" href="https://rast-monitor.de/pl">
<link rel="alternate" hreflang="x-default" href="https://rast-monitor.de">
<meta property="og:url" content="https://rast-monitor.de/de">
```

Das Beispiel kürzt die neun weiteren Sprachalternativen; alle zwölf werden ausgeliefert.

**Nachher `/en/table`:**

```html
<html lang="en">
<title>Parking overview | RastMonitor</title>
<meta name="description" content="Parking overview: Truck parking occupancy in Germany">
<link rel="canonical" href="https://rast-monitor.de/en/table">
```

## Automatisierte Tests und Review

| Prüfung | Ergebnis |
|---|---|
| Produktions-Build und TypeScript, mit absichtlich nicht erreichbarer lokaler Datenbankadresse | PASS |
| SEO-Integrationstests | 11 bestanden, 0 fehlgeschlagen |
| Bestehende Anwendungs-/Regressionstests | 44 bestanden, 0 fehlgeschlagen, 1 übersprungen |
| Gesamt | **55 bestanden, 0 fehlgeschlagen, 1 übersprungen** |
| `git diff --check` und Diff-Review | PASS; verschobene Karten- und Tabellenkomponenten mit dem Original verglichen |
| Lokaler Browser-Smoke-Test | Tabelle mit einem abgefangenen Testdatensatz geladen, gefiltert und von Deutsch auf Englisch umgeschaltet; Karte initialisierte einen MapLibre-Canvas und das Navigationsmenü zeigte den Beschreibungstext |

Die SEO-Tests prüfen für alle 60 lokalen Sprachseiten Status, HTML-`lang`, Canonical, `noindex`, vollständige und gegenseitige Alternativen, Sitemap-Einträge und deren lokal erreichbare Ziele. Außerdem prüfen sie Robots, Root-Redirects und Cookie-Priorität, www-Redirect mit Query, Fehlerseiten, lokalisierte Seiten-/Social-Metadaten und serverseitig vorhandenen Text. Query-Varianten und unbekannte dynamische Pfade sind eingeschlossen.

Zwei vorhandene Regressionstests schlugen zunächst wegen veralteter i18n-Mocks und Testannahmen fehl. Ihre Testumgebung wurde an die bereits vorhandenen Übersetzungen und Hook-Reihenfolge angepasst; Karten- und Detaillogik wurden dafür nicht geändert.

Der übersprungene Test benötigt eine echte Datenbank und schreibt Testdaten. Er wurde wegen der Vorgabe, keine Datenbank zu ändern, nicht ausgeführt. Die Browserprüfung verwendete ausschließlich lokal abgefangene Testdaten; sie ersetzt keinen vollständigen End-to-End-Test mit echter Datenbank, Kachelserver und Routingdienst. Die durchgeführten Tests beweisen daher keine vollständige Regressionsfreiheit unter allen Produktionsbedingungen.

Reproduzierbare Befehle und die isolierte Serverkonfiguration stehen in [README.md](README.md#suchmaschinen-und-sprachen).

## Geänderte und neue Dateien

- [README.md](README.md)
- [SEO_FIX_REPORT.md](SEO_FIX_REPORT.md)
- [web/package.json](web/package.json)
- [web/src/i18n/routing.ts](web/src/i18n/routing.ts)
- [web/src/proxy.ts](web/src/proxy.ts)
- [web/src/lib/site.ts](web/src/lib/site.ts)
- [web/src/lib/seo.ts](web/src/lib/seo.ts)
- [web/src/app/robots.ts](web/src/app/robots.ts)
- [web/src/app/sitemap.ts](web/src/app/sitemap.ts)
- [web/src/app/[locale]/layout.tsx](web/src/app/%5Blocale%5D/layout.tsx)
- [web/src/app/[locale]/page.tsx](web/src/app/%5Blocale%5D/page.tsx)
- [web/src/app/[locale]/HomePage.tsx](web/src/app/%5Blocale%5D/HomePage.tsx) — bisherige Startseiten-Clientkomponente, mit Erklärungstext
- [web/src/app/[locale]/table/page.tsx](web/src/app/%5Blocale%5D/table/page.tsx)
- [web/src/app/[locale]/table/TablePage.tsx](web/src/app/%5Blocale%5D/table/TablePage.tsx) — bisherige Tabellen-Clientkomponente, mit Beschreibung und korrigiertem Lade-/Filtertext
- [web/src/app/[locale]/about/page.tsx](web/src/app/%5Blocale%5D/about/page.tsx)
- [web/src/app/[locale]/downloads/page.tsx](web/src/app/%5Blocale%5D/downloads/page.tsx)
- [web/src/app/[locale]/impressum/page.tsx](web/src/app/%5Blocale%5D/impressum/page.tsx)
- [web/tests/seo.test.cjs](web/tests/seo.test.cjs)
- [web/tests/filter-links.test.cjs](web/tests/filter-links.test.cjs)

## Verbleibende Risiken und nicht umgesetzte Empfehlungen

1. **Produktionsprüfung ausstehend:** Ohne Deployment sind die neuen Tags, Redirects, Robots-Datei und Sitemap auf der öffentlichen Website noch nicht wirksam. Nach Freigabe und späterem Deployment sollten sie öffentlich sowie in Search Console geprüft werden; Rankings oder Indexierung sind nicht garantiert.
2. **www außerhalb von Next.js:** Die Middleware erfasst aufgrund des bestehenden Matchers keine API-Routen und keine Pfade mit Punkt. Ein vorgeschalteter Proxy bzw. externe Dienste können daher weiterhin auf www erreichbar sein. Eine umfassende Host-Konsolidierung erfordert Prüfung der tatsächlichen Produktionsproxy-Konfiguration und wurde nicht vorgenommen.
3. **Serverseitige Standortdaten:** Der zusätzliche Text ist serverseitig vorhanden; konkrete Parkplatzzeilen und Karteninformationen bleiben daten- und JavaScript-abhängig. Serverseitige Standortlisten oder eigene Standortseiten wurden nicht eingeführt, da dies zusätzliche Daten-/Renderingarchitektur und Entscheidungen zur Indexierung erfordern würde.
4. **Filter-URLs:** Filter und Highlights behalten ihre Funktionen, kanonisieren aber auf die jeweilige ungefilterte Sprachseite. Wenn einzelne Filter später als eigenständige Such-Landingpages dienen sollen, benötigt dies eine andere Indexierungs- und Inhaltsstrategie.
5. **Root und Sprachwechsel:** Die bestehende Root-Weiterleitung und der JavaScript-Sprachwähler wurden nicht umgebaut. Eine neutrale Sprachwahlseite oder zusätzliche Sprachlinks wären eine optionale Produktentscheidung, kein nachgewiesener notwendiger Fix.
6. **Umgebungen:** Die Produktionsdomain ist wie zuvor fest vorgegeben. Falls eine öffentlich zugängliche Testumgebung nicht indexiert werden soll, muss dies separat in deren Deployment geregelt werden.

**Kein Produktions-Deployment. Freigabe steht aus.**
