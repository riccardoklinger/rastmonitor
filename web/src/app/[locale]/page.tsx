import { pageMetadata } from '@/lib/seo'
import HomePage from './HomePage'

export function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  return pageMetadata(params, '')
}

export default function Page() {
  return <HomePage />
}
