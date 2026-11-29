import createMiddleware from 'next-intl/middleware'
import { NextResponse, type NextRequest } from 'next/server'
import { routing } from './i18n/routing'
import { SITE_URL } from './lib/site'

const handleI18n = createMiddleware(routing)
const preferredHost = new URL(SITE_URL).hostname
const alternateHost = `www.${preferredHost}`

export default function proxy(request: NextRequest) {
  const host = request.headers.get('host')?.toLowerCase()
  if (host === alternateHost || host === `${alternateHost}:443`) {
    const url = request.nextUrl.clone()
    url.hostname = preferredHost
    url.protocol = 'https:'
    url.port = ''
    return NextResponse.redirect(url, 308)
  }
  return handleI18n(request)
}

export const config = {
  matcher: '/((?!api|trpc|_next|_vercel|.*\\..*).*)',
}
