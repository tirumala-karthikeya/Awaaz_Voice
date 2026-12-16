import type { MetadataRoute } from 'next'
import { SITE_URL } from '@/config/site'

export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: '*', allow: ['/', '/privacy'], disallow: ['/dashboard', '/report', '/reports', '/review', '/ask', '/summaries', '/login', '/api'] },
    sitemap: `${SITE_URL}/sitemap.xml`,
  }
}
