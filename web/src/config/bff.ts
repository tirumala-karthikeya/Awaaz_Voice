import 'server-only'

/**
 * Where the BFF finds the FastAPI backend. Server-side only: the browser only
 * ever talks to this Next.js app under /api/v1/*.
 */
export const API_BASE_URL = (process.env.AWAAZ_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')
