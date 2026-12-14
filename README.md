# 🅿️ rastmonitor

**Echtzeit-Auslastungsmonitor für LKW-Rastplätze in Deutschland**

→ [rast-monitor.de](https://rast-monitor.de) · [Issue melden](https://github.com/riccardoklinger/rastmonitor/issues)

---

## Was ist rastmonitor?

rastmonitor visualisiert die aktuelle und historische Belegung von LKW-Rastplätzen auf deutschen Autobahnen. Die Daten stammen aus dem DATEX-II-Feed von [Toll Collect](https://www.toll-collect.de) über die [Mobilithek](https://mobilithek.info) und werden alle 15 Minuten aktualisiert.

### Ansichten

| Modus | Beschreibung |
|-------|-------------|
| **Live** | Aktuelle Auslastung aller Rastplätze |
| **72h** | Zeitreise der letzten 3 Tage (15-Minuten-Schritte) |
| **90 Tage** | Tageshistorie mit Auswahl von Max, Mittel, Median oder Min |

Der Diagramm-Button unter dem Kartenfilter öffnet und schließt die Analyse links
neben dem Button. Sie zeigt die Summe der ausdrücklich gemeldeten
Fahrzeuge je 15-Minuten-Intervall über die letzten 72 Stunden und die
Summe der bekannten aktuellen Gesamtkapazitäten. Fehlende Fahrzeugmeldungen und
Kapazitäten werden nicht geschätzt; die Anzahl meldender Anlagen steht im
Diagramm-Tooltip. Historische Kapazitäten sind nicht verfügbar. Bundesland-,
Betreiber- und Autobahnfilter gelten auch für die Analyse, der Filter **Aktuell
freie Plätze** dagegen nicht. Fahrzeugzahlen und belegte Stellplätze müssen nicht
übereinstimmen. Fahrzeugzahlen sind erst ab dem Zeitpunkt verfügbar, ab dem sie
vom Fetcher gespeichert werden.

Die Infoseite hat drei getrennt bearbeitbare Tabs:
[Über](web/src/app/[locale]/about/AboutTab.tsx),
[API-Nutzung](web/src/app/[locale]/about/ApiUsageTab.tsx) und
[Hilfe](web/src/app/[locale]/about/HelpTab.tsx).
[AboutTabs](web/src/app/[locale]/about/AboutTabs.tsx) steuert nur den Tabwechsel.

### Teilbare Kartenfilter

Die Werkzeuge **Betreiber**, **Autobahn** und **Bundesland** aktualisieren die URL. Filterlinks
lassen sich direkt öffnen, z.B.
`https://rast-monitor.de/?operator=Autobahn`, `https://rast-monitor.de/?road=A2`
oder `https://rast-monitor.de/?state=Hessen`.
Es ist immer nur ein Filter aktiv: Eine Auswahl setzt die anderen Filter zurück,
auch in der URL. Enthält ein Link mehrere Parameter, hat Bundesland Vorrang vor
Betreiber und Autobahn; die inaktiven Parameter werden aus der URL entfernt.
`operator` sucht ohne Beachtung der Groß-/Kleinschreibung nach einem Teil des
Betreibernamens; `road` filtert nach der Autobahnnummer (z.B. `A2`).
`state` vergleicht den vollständigen Bundeslandnamen ohne Beachtung der
Groß-/Kleinschreibung. Standorte ohne bekanntes Bundesland werden nicht zugeordnet.
Der zusätzliche Filter **Aktuell freie Plätze** (`available=1`) ist mit einem
dieser drei Filter kombinierbar und zeigt nur Standorte mit ausdrücklich
gemeldeten freien Plätzen größer als null. Fehlt die Anzahl, zählt auch der
gemeldete Status `spacesAvailable`; `almostFull` allein reicht nicht aus.
Fehlende Werte werden nicht geschätzt.
Er gilt nur im Live-Modus und wird beim Wechsel in eine historische Ansicht
deaktiviert; die drei Ortsfilter gelten weiterhin in allen Zeitansichten.
Andere Standorte bleiben abgedimmt.
Beim Setzen eines Filters zoomt die Karte auf den umschließenden Bereich aller
Treffer, auch beim Öffnen eines Filterlinks. Eine Ausnahme ist der Autobahnfilter:
Er verändert den Kartenausschnitt nicht, auch in Kombination mit dem Filter
für freie Plätze. Bei genau einem Treffer werden automatisch das Karten-Popup
und die Detailseitenleiste geöffnet.
Der Parameter `highlight=DATEX_ID` öffnet und fokussiert genau einen Rastplatz
(Zoomstufe 10), ohne andere Punkte zu filtern; `DATEX_ID` ist die ID aus der
Standort-API. Wenn `highlight` und Filterparameter gemeinsam vorkommen, hat
`highlight` Vorrang.
Geteilte Links enthalten eine sprachabhängige Beschreibung und ein allgemeines
Vorschaubild; Filter und markierte Rastplätze ändern die Vorschau nicht.
Ohne Treffer oder beim Zurücksetzen aller Filter bleibt
der Kartenausschnitt unverändert. Automatische Datenaktualisierungen verschieben
die Karte nicht.

Beim Öffnen eines Filterlinks zählt die Anwendung pro Datum, Parameter und Wert
einen Aufruf. Betreiberwerte werden für die Statistik kleingeschrieben,
Autobahnwerte großgeschrieben und ohne Leerzeichen gespeichert.
Eine Änderung im Werkzeug zählt nicht als Link-Aufruf. Ein Link mit beiden
Parametern erhöht beide Zähler; die Summen sind daher keine Besucherzahlen.
Reloads zählen erneut; blockierte oder fehlgeschlagene Zählanfragen fehlen.
Es werden keine Cookies, IP-Adressen oder Benutzerkennungen für diese Statistik
gespeichert, nur die angegebenen Filterwerte (maximal 200 Zeichen).
Bericht: `docker compose exec ingestion python3 /app/report_visits.py --days 7`.
Vor dem Einsatz auf einer bestehenden Datenbank die Migration aus der
[Deployment-Anleitung](./DEPLOYMENT.md#filter-link-statistics) ausführen.

### Lkw-Fahrzeitanalyse

Das Sternwerkzeug verwendet auf diesem Branch lokale HGV-Isochronen statt
Luftlinienradien. Die Fahrzeit ist von 10 bis 60 Minuten einstellbar.
Ist das Routing nicht verfügbar, bleibt das Werkzeug mit einem klar markierten
Luftlinienradius nutzbar (100 km als Standard, 10 bis 200 km einstellbar).
Sobald das Routing wieder erreichbar ist, werden erneut Isochronen verwendet.
Openrouteservice verwendet ausschließlich einen Deutschland-PBF und eigene
Routing-Volumes; die bestehenden Parkplatztabellen bleiben unverändert. Isochronen
werden nicht gespeichert oder gecacht. Berechnungen sind ohne Login nutzbar.
Pro App-Prozess können zwei Berechnungen gleichzeitig laufen; vier weitere
Anfragen warten bis zu zehn Sekunden in einer Warteschlange. Weitere oder zu
lange wartende Anfragen erhalten eine Auslastungsmeldung. Ein separater täglicher
Nutzungszähler speichert nur Summen, keine IP-Adressen oder Koordinaten.
Einrichtung und Grenzen der Fahrzeitberechnung:
[Lokales HGV-Routing](routing/README.md).

## Datenbasis

Die aufklappbaren **Standortdetails** in der Seitenleiste zeigen auch
Straße, Hausnummer, Postleitzahl, Ort und Bundesland aus dem statischen Feed.
Das Bundesland wird aus bekannten `DE-XX-`-Präfixen der Adress-ID abgeleitet;
unbekannte Präfixe (z.B. `DE-PR`) bleiben ohne Bundesland und werden beim Import
protokolliert. Fehlende Angaben erscheinen als „Keine Angabe“.
Bestehende Installationen benötigen die
[Adressmigration und einen erneuten statischen Import](./DEPLOYMENT.md#site-address-details).

| Typ | Beschreibung | Aktualisierung |
|-----|-------------|----------------|
| Statisch | Stammdaten der Rastplätze (Name, Position, Kapazität) | 1× täglich, 03:00 Uhr |
| Dynamisch | Aktuelle Belegung in % | alle 15 Minuten |

Die XSD-Schemata der DATEX-II-Daten liegen unter [`static/xsd/`](./static/xsd/).

Die Symbolschaltflächen der Karte zeigen beim Darüberfahren kurze Hinweise in
der gewählten Sprache. Ein angeklickter Baustellenabschnitt wird bis zum
Schließen seines Popups hervorgehoben.

### Autobahnbaustellen: Datenverarbeitung

Der optionale Baustellen-Layer kombiniert vollständige DATEX-II-Meldungen aus
der Mobilithek mit dem BISSTRA-Straßennetz der BASt:

1. **Referenznetz:** Täglich um 04:30 Uhr lädt der Ingestion-Container das
   BISSTRA-ZIP herunter, entpackt und prüft das GeoPackage. Nur ein gültiges
   Netz ersetzt die vorherige Datei im Docker-Volume.
2. **Meldungen:** Um 00:30 und 12:30 Uhr wird der vollständige
   Baustellen-Datensatz über das konfigurierte Mobilithek-Abonnement mit dem
   vorhandenen Client-Zertifikat abgerufen und geprüft.
3. **Geometrien:** Die Ortsreferenzen aus dem XML werden anhand des aktuellen
   BISSTRA-Netzes zu möglichen Linien rekonstruiert. Ein temporäres GeoJSON
   ergänzt diese um die benötigten Meldungsdaten; nicht auflösbare Orte werden
   protokolliert und können nicht auf der Karte erscheinen.
4. **Import:** Das GeoJSON wird transaktional in PostgreSQL/PostGIS importiert.
   Jeder erfolgreiche Import bildet einen Snapshot; unveränderte Meldungs- und
   Geometrieversionen werden wiederverwendet. Der Delta-Mechanismus betrifft
   die Speicherung, nicht die vollständige Lieferung der Mobilithek. Das
   temporäre GeoJSON wird nach dem Lauf entfernt; das Quell-XML wird
   komprimiert mit dem Snapshot gespeichert.
5. **Bereitstellung und Aufbewahrung:** Die OGC-API liefert aktuell gültige
   Baustellen für den optionalen Karten-Layer. Snapshots und Quell-XML werden
   nach 90 Tagen bereinigt; der neueste Snapshot bleibt auch bei längerem
   Ausfall erhalten. Nicht mehr referenzierte Versionen werden ebenfalls gelöscht.

Alle Zeitangaben sind **Containerzeit**, nicht zwingend deutsche Ortszeit. Ein
neues BISSTRA-Netz wirkt erst beim nächsten Abruf; bei einem Fehler bleibt der
letzte erfolgreiche Snapshot erhalten. Mehr als 24 Stunden alte Quellen werden
als veraltet gekennzeichnet. Die Linien sind unbestätigte Fahrbahn-Kandidaten
oder Mittellinien und belegen nicht, welche Fahrbahn tatsächlich betroffen ist.
In den historischen Ansichten filtert die Karte die **neueste Lieferung** nach
dem Gesamtzeitraum: Im 72h-Modus zum gewählten Zeitpunkt, in der 90-Tage-Ansicht
bei Überschneidung mit dem gewählten Kalendertag in Deutschland. Meldungen
ohne Startzeit fehlen; eine fehlende Endzeit gilt als offen. Unterbrechungen
innerhalb des Gesamtzeitraums werden dabei nicht berücksichtigt. Das Ergebnis
ist keine vollständige historische Rekonstruktion: Inzwischen entfernte oder
geänderte Meldungen können fehlen, und tatsächliche Arbeiten sind nicht belegt.

Für den automatischen Abruf muss `ROADWORKS_ENDPOINT` in `.env` gesetzt sein.
Vor dem Einsatz auf einer bestehenden Datenbank sind Backup, Migration und
initialer BISSTRA-Abruf erforderlich. Die vollständigen Schritte und Hinweise
zur Überwachung stehen in der [Deployment-Anleitung](./DEPLOYMENT.md#roadworks).
Das BISSTRA-Netz wird von der BASt unter CC BY 4.0 bereitgestellt.

## Technischer Stack

| Komponente | Technologie |
|-----------|------------|
| Datenbank | PostgreSQL + PostGIS |
| Ingestion | Python 3.12 + cron |
| Tile-Server | [Martin](https://github.com/maplibre/martin) |
| Frontend | Next.js + MapLibre GL JS |
| Basemap | BKG basemapDE Vektor |
| Betrieb | Docker Compose |

### Hintergrundkarten

Standardmäßig wird BKG Grau verwendet, damit die farbigen Parkplatzpunkte
deutlicher hervortreten. Der Ebenen-Button rechts oben bietet BKG Farbe, Grau, Relief, TopPlusOpen Light,
TopPlusOpen Light Grau und Esri World Imagery. Die konfigurierte
Standardkarte bleibt ebenfalls erreichbar. Beim Wechsel bleiben Kartenausschnitt,
Zeitansicht und Autobahnfilter erhalten.

Die BKG- und Esri-Karten laden Styles und Kacheln direkt vom jeweiligen Anbieter; diese
Anfragen verlassen die eigene Domain. Die Quellenvermerke erscheinen auf der Karte.
Esri World Imagery unterliegt den
[Esri-Nutzungsbedingungen](https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9).
Vor einer öffentlichen Bereitstellung ist die passende Nutzungsberechtigung zu
klären. Die öffentliche Erreichbarkeit des Dienstes ist keine unbeschränkte Lizenz.

## Lokale Entwicklung

### Voraussetzungen

- Docker & Docker Compose
- Mobilithek-Zugangsdaten (Zertifikat + Endpunkt-URLs)

### Einrichten

```bash
cp .env.example .env
# .env mit eigenen Werten befüllen
docker compose up -d
```

Testdaten einspielen (ohne echte API-Zugangsdaten):

```bash
docker compose run --rm ingestion python3 seed_testdata.py
```

Die Anwendung läuft dann unter [http://localhost:3001](http://localhost:3001).

### Suchmaschinen und Sprachen

Die öffentlichen Seiten verwenden für jede in `web/src/i18n/routing.ts`
konfigurierte Sprache eigene Canonicals und gegenseitige hreflang-Verweise.
`/sitemap.xml` enthält die lokalisierten Seiten; `/robots.txt` verweist auf
die Sitemap. Filter- und Trackingparameter ändern den Canonical nicht.
Die Root-URL behält die sprachabhängige Weiterleitung. Die bevorzugte
Produktionsdomain ist `https://rast-monitor.de`.

Die www-Weiterleitung in der Next.js-Middleware betrifft die dort verarbeiteten
Seiten. Ein vorgeschalteter Proxy sollte www zusätzlich für andere Dienste und
statische Ressourcen auf die bevorzugte Domain umleiten, sofern dies mit deren
bestehendem Betrieb vereinbar ist.

Für die SEO-Integrationstests wird ein lokaler Produktions-Build benötigt.
Die explizite, nicht erreichbare Datenbankadresse verhindert dabei Zugriffe
auf bestehende Datenbanken:

```bash
cd web
DATABASE_URL=postgresql://seo:invalid@127.0.0.1:1/seo npm run build
DATABASE_URL=postgresql://seo:invalid@127.0.0.1:1/seo npm run start -- -p 43171 -H 127.0.0.1
# In einem zweiten Terminal:
npm run test:seo
node --test tests/filter-links.test.cjs
```

`SEO_TEST_URL` kann einen anderen lokalen Port auf `127.0.0.1` angeben; die
Tests verweigern externe Ziele.

### Dienste & Ports

| Dienst | Port |
|--------|------|
| Web (Next.js) | 3001 |
| Datenbank (PostgreSQL) | 5433 |
| Tile-Server (Martin) | 3002 |

## Deployment

Siehe [DEPLOYMENT.md](./DEPLOYMENT.md) für die vollständige Anleitung mit nginx und HTTPS.

## Lizenz & Impressum

Dieses Projekt ist Open Source. Datenschutz und Impressum: [rast-monitor.de/impressum](https://rast-monitor.de/impressum)

Daten bereitgestellt von **Toll Collect GmbH** via Mobilithek – lizenziert unter den Nutzungsbedingungen der Mobilithek.