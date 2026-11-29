import { pageMetadata } from '@/lib/seo'
import TablePage from './TablePage'

export function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  return pageMetadata(params, '/table')
}

export default function Page() {
  return <TablePage />
}
