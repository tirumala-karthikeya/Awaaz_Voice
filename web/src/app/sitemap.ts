import type { MetadataRoute } from 'next'
import { SITE_URL } from '@/config/site'

/** Only the public pages; everything else needs a sign-in. */
export default function sitemap(): MetadataRoute.Sitemap {
  return [
    { url: `${SITE_URL}/`, changeFrequency: 'monthly', priority: 1 },
    { url: `${SITE_URL}/privacy`, changeFrequency: 'yearly', priority: 0.3 },
  ]
}
