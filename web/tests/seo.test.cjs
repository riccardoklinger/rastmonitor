const { before, test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync, readdirSync } = require('node:fs')
const http = require('node:http')
const { resolve } = require('node:path')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')

const base = new URL(process.env.SEO_TEST_URL || 'http://127.0.0.1:43171')
assert.equal(base.protocol, 'http:')
assert.equal(base.hostname, '127.0.0.1', 'SEO tests must never target production')

const routingSource = readFileSync(resolve(__dirname, '../src/i18n/routing.ts'), 'utf8')
const routingCode = ts.transpileModule(routingSource, {
  compilerOptions: { module: ts.ModuleKind.CommonJS },
}).outputText
const routingExports = {}
runInNewContext(routingCode, {
  exports: routingExports,
  require: name => {
    assert.equal(name, 'next-intl/routing')
    return { defineRouting: config => config }
  },
})
const locales = Array.from(routingExports.routing.locales)
const paths = ['', '/about', '/table', '/downloads', '/impressum']
const site = 'https://rast-monitor.de'
const messages = Object.fromEntries(locales.map(locale => [
  locale,
  JSON.parse(readFileSync(resolve(__dirname, `../src/messages/${locale}.json`), 'utf8')),
]))
const pages = new Map()

function decodeHtml(value) {
  return value.replaceAll('&amp;', '&').replaceAll('&quot;', '"')
    .replaceAll('&lt;', '<').replaceAll('&gt;', '>')
    .replace(/&#x([0-9a-f]+);/gi, (_, code) => String.fromCodePoint(parseInt(code, 16)))
    .replace(/&#(\d+);/g, (_, code) => String.fromCodePoint(Number(code)))
}

function attributes(tag) {
  return Object.fromEntries([...tag.matchAll(/([\w:-]+)="([^"]*)"/g)].map(([, key, value]) => [
    key.toLowerCase(), decodeHtml(value),
  ]))
}

function tags(html, name) {
  return [...html.matchAll(new RegExp(`<${name}\\b[^>]*>`, 'gi'))].map(match => attributes(match[0]))
}

function expectedAlternates(path) {
  return Object.fromEntries([
    ...locales.map(locale => [locale, `${site}/${locale}${path}`]),
    ['x-default', `${site}${path}`],
  ])
}

async function request(path, options = {}) {
  return fetch(new URL(path, base), {
    redirect: 'manual',
    ...options,
    headers: { 'User-Agent': 'Googlebot', ...options.headers },
  })
}

before(async () => {
  for (const path of paths) {
    for (const locale of locales) {
      const response = await request(`/${locale}${path}`)
      pages.set(`${locale}${path}`, {
        response,
        html: await response.text(),
      })
    }
  }
})

test('all supported message catalogs remain configured', () => {
  const catalogs = readdirSync(resolve(__dirname, '../src/messages'))
    .filter(name => name.endsWith('.json')).map(name => name.slice(0, -5))
  assert.deepEqual([...locales].sort(), catalogs.sort())
})

test('every localized page is reachable, indexable, and has the correct HTML language', () => {
  for (const path of paths) {
    for (const locale of locales) {
      const { response, html } = pages.get(`${locale}${path}`)
      assert.equal(response.status, 200, `${locale}${path}`)
      assert.match(response.headers.get('content-type'), /^text\/html/i)
      assert.equal(tags(html, 'html')[0].lang, locale)
      assert.doesNotMatch(response.headers.get('x-robots-tag') || '', /noindex/i)
      for (const meta of tags(html, 'meta').filter(tag => ['robots', 'googlebot'].includes(tag.name))) {
        assert.doesNotMatch(meta.content || '', /noindex/i)
      }
    }
  }
})

test('each canonical is absolute, self-referential and excludes query parameters', async () => {
  for (const path of paths) {
    for (const locale of locales) {
      const { html } = pages.get(`${locale}${path}`)
      const canonicals = tags(html, 'link').filter(tag => tag.rel === 'canonical')
      assert.equal(canonicals.length, 1, `${locale}${path}`)
      assert.equal(canonicals[0].href, `${site}/${locale}${path}`)
    }
  }
  for (const [url, expected] of [
    ['/de?road=A2&utm_source=test', `${site}/de`],
    ['/en/table?utm_medium=test', `${site}/en/table`],
    ['/pl/downloads?error=credentials', `${site}/pl/downloads`],
  ]) {
    const response = await request(url)
    assert.equal(response.status, 200)
    const canonical = tags(await response.text(), 'link').find(tag => tag.rel === 'canonical')
    assert.equal(canonical.href, expected)
  }
})

test('hreflang sets are complete, reciprocal, and point only to reachable same-path pages', () => {
  for (const path of paths) {
    const expected = expectedAlternates(path)
    for (const locale of locales) {
      const { html, response } = pages.get(`${locale}${path}`)
      const links = tags(html, 'link').filter(tag => tag.rel === 'alternate' && tag.hreflang)
      assert.equal(links.length, locales.length + 1, `${locale}${path}`)
      assert.deepEqual(Object.fromEntries(links.map(tag => [tag.hreflang, tag.href])), expected)
      assert.equal(response.headers.get('link'), null)
      for (const target of locales) {
        assert.equal(pages.get(`${target}${path}`).response.status, 200)
      }
    }
  }
})

test('sitemap contains each canonical page once with the complete language set', async () => {
  const response = await request('/sitemap.xml')
  assert.equal(response.status, 200)
  assert.match(response.headers.get('content-type'), /^application\/xml/i)
  const xml = await response.text()
  const entries = [...xml.matchAll(/<url>([\s\S]*?)<\/url>/g)].map(match => match[1])
  assert.equal(entries.length, locales.length * paths.length)
  const seen = new Set()
  for (const entry of entries) {
    const url = /<loc>([^<]+)<\/loc>/.exec(entry)?.[1]
    assert.ok(url)
    assert.ok(!seen.has(url), `duplicate sitemap entry: ${url}`)
    seen.add(url)
    const target = new URL(url)
    assert.equal(target.origin, site)
    const parts = target.pathname.slice(1).split('/')
    const locale = parts.shift()
    const path = parts.length ? `/${parts.join('/')}` : ''
    assert.ok(locales.includes(locale))
    assert.ok(paths.includes(path))
    assert.equal(pages.get(`${locale}${path}`).response.status, 200)
    const links = tags(entry, 'xhtml:link')
    assert.equal(links.length, locales.length + 1)
    assert.deepEqual(Object.fromEntries(links.map(tag => [tag.hreflang, tag.href])), expectedAlternates(path))
  }
})

test('robots allows crawling and references the reachable sitemap', async () => {
  const response = await request('/robots.txt')
  assert.equal(response.status, 200)
  assert.match(response.headers.get('content-type'), /^text\/plain/i)
  const robots = await response.text()
  assert.match(robots, /^User-Agent: \*$/im)
  assert.match(robots, /^Allow: \/$/im)
  assert.doesNotMatch(robots, /^Disallow:/im)
  assert.match(robots, /^Sitemap: https:\/\/rast-monitor\.de\/sitemap\.xml$/im)
  assert.equal((await request('/sitemap.xml')).status, 200)
})

test('root language negotiation and direct localized URLs retain their behavior', async () => {
  for (const locale of ['de', 'en', 'pl']) {
    const response = await request('/?road=A2', { headers: { 'Accept-Language': locale } })
    assert.equal(response.status, 307)
    assert.equal(response.headers.get('location'), `/${locale}?road=A2`)
    const localized = await request(`/${locale}`, { headers: { 'Accept-Language': 'fr' } })
    assert.equal(localized.status, 200)
  }
  const cookie = await request('/', { headers: { 'Accept-Language': 'en', Cookie: 'NEXT_LOCALE=pl' } })
  assert.equal(cookie.status, 307)
  assert.equal(cookie.headers.get('location'), '/pl')
  for (const path of paths) {
    const response = await request(path || '/', { headers: { 'Accept-Language': 'en' } })
    assert.equal(response.status, 307)
    assert.equal(response.headers.get('location'), `/en${path}`)
    assert.equal(pages.get(`en${path}`).response.status, 200)
  }
})

test('www pages redirect permanently to the preferred host without losing path or query', async () => {
  const response = await new Promise((resolve, reject) => {
    const req = http.request(new URL('/en/about?road=A2', base), {
      headers: { Host: 'www.rast-monitor.de' },
    }, res => { res.resume(); resolve(res) })
    req.on('error', reject)
    req.end()
  })
  assert.equal(response.statusCode, 308)
  assert.equal(response.headers.location, `${site}/en/about?road=A2`)
})

test('missing routes do not advertise canonical or language alternatives', async () => {
  for (const path of ['/en/not-a-page', '/de/not-a-page', '/xx/not-a-page']) {
    const response = await request(path, { headers: { 'Accept-Language': 'en' } })
    if (response.status === 307) {
      const location = response.headers.get('location')
      assert.equal(location, '/en/xx/not-a-page')
      const target = await request(location)
      assert.equal(target.status, 404)
      assert.doesNotMatch(target.headers.get('link') || '', /hreflang|canonical/i)
      assert.match(await target.text(), /<meta name="robots" content="noindex"/i)
    } else {
      assert.equal(response.status, 404)
      assert.doesNotMatch(response.headers.get('link') || '', /hreflang|canonical/i)
      const html = await response.text()
      assert.match(html, /<meta name="robots" content="noindex"/i)
      assert.equal(tags(html, 'link').filter(tag => ['canonical', 'alternate'].includes(tag.rel)).length, 0)
    }
  }
})

test('localized page metadata and social metadata are meaningful and page-specific', () => {
  for (const locale of locales) {
    const titles = new Set()
    const descriptions = new Set()
    for (const path of paths) {
      const { html } = pages.get(`${locale}${path}`)
      const title = decodeHtml(/<title>([^<]+)<\/title>/i.exec(html)?.[1] || '')
      const meta = tags(html, 'meta')
      const description = meta.find(tag => tag.name === 'description')?.content
      const localizedTitle = path === '' ? messages[locale].metadata.description :
        path === '/table' ? messages[locale].table.title :
        path === '/about' ? messages[locale].about.title :
        path === '/downloads' ? messages[locale].downloads.title :
        messages[locale].impressum.title
      assert.ok(title.includes('RastMonitor') && title.includes(localizedTitle), `${locale}${path}`)
      assert.ok(description && description.length > 10, `${locale}${path}`)
      assert.equal(meta.find(tag => tag.property === 'og:url')?.content, `${site}/${locale}${path}`)
      assert.equal(meta.find(tag => tag.property === 'og:title')?.content, title)
      assert.equal(meta.find(tag => tag.property === 'og:description')?.content, description)
      assert.equal(meta.find(tag => tag.name === 'twitter:title')?.content, title)
      assert.equal(meta.find(tag => tag.name === 'twitter:description')?.content, description)
      assert.equal(meta.find(tag => tag.property === 'og:image')?.content, `${site}/social-preview.png`)
      assert.equal(meta.find(tag => tag.name === 'twitter:card')?.content, 'summary_large_image')
      titles.add(title)
      descriptions.add(description)
    }
    assert.equal(titles.size, paths.length, locale)
    assert.equal(descriptions.size, paths.length, locale)
  }
  for (const path of paths) {
    const titles = ['de', 'en', 'pl'].map(locale => /<title>([^<]+)<\/title>/i.exec(pages.get(`${locale}${path}`).html)[1])
    assert.equal(new Set(titles).size, titles.length, path)
  }
})

test('important localized explanatory text and table headings exist in server HTML', () => {
  const bodyText = html => decodeHtml(html.slice(html.indexOf('<body'))
    .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, '')
    .replace(/<[^>]*>/g, ''))
  for (const locale of locales) {
    const home = pages.get(locale).html
    const table = pages.get(`${locale}/table`).html
    const about = pages.get(`${locale}/about`).html
    assert.match(home.slice(home.indexOf('<body')), /<h1\b/)
    assert.ok(bodyText(home).includes(messages[locale].about.whatText1), locale)
    assert.match(table.slice(table.indexOf('<body')), /<h1\b/)
    assert.ok(bodyText(table).includes(messages[locale].metadata.description), locale)
    assert.ok(table.includes(messages[locale].filters.roadExample))
    assert.doesNotMatch(table, /placeholder="table\.roadExample"/)
    assert.match(about.slice(about.indexOf('<body')), /<h1\b/)
    assert.ok(bodyText(about).includes(messages[locale].about.whatText1), locale)
  }
})
