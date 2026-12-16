import type { Config } from 'tailwindcss'

/**
 * Awaaz design tokens. The palette is closed on purpose: only these colours
 * exist in the app (see docs/design-system.md). Values live in globals.css.
 */
const v = (name: string) => `var(--${name})`

export default {
  content: ['./src/**/*.{ts,tsx}'],
  theme: {
    colors: {
      transparent: 'transparent',
      current: 'currentColor',
      white: '#FFFFFF',
      board: { DEFAULT: v('board'), deep: v('board-deep'), ink: v('board-ink'), muted: v('board-muted'), line: v('board-line') },
      chalk: { DEFAULT: v('chalk'), ink: v('chalk-ink') },
      action: { DEFAULT: v('action'), deep: v('action-deep') },
      paper: v('paper'),
      surface: v('surface'),
      ink: v('ink'),
      muted: v('muted'),
      line: { DEFAULT: v('line'), strong: v('line-strong') },
      series: { 1: v('series-1'), 2: v('series-2'), o1: v('ordinal-1'), o2: v('ordinal-2'), o3: v('ordinal-3') },
      good: { DEFAULT: v('good'), wash: v('good-wash') },
      warn: { DEFAULT: v('warn'), wash: v('warn-wash') },
      bad: { DEFAULT: v('bad'), wash: v('bad-wash') },
      focus: v('focus'),
    },
    fontFamily: {
      sans: [v('font-stack')],
    },
    fontSize: {
      // 13 / 15 / 17 / 21 / 28 / 40 / 64 - a modular scale, each step about 1.3x
      xs: ['0.8125rem', { lineHeight: '1.35rem' }],
      sm: ['0.9375rem', { lineHeight: '1.45rem' }],
      base: ['1.0625rem', { lineHeight: '1.65rem' }],
      lg: ['1.3125rem', { lineHeight: '1.75rem' }],
      xl: ['1.75rem', { lineHeight: '2.1rem' }],
      '2xl': ['2.5rem', { lineHeight: '2.75rem' }],
      hero: ['4rem', { lineHeight: '1' }],
    },
    borderRadius: {
      none: '0',
      sm: '4px', // marks, small tags
      DEFAULT: '6px', // controls: buttons, inputs
      lg: '10px', // containers: panels, slips
      full: '9999px',
    },
    extend: {
      maxWidth: { page: '84rem', prose: '38rem' },
    },
  },
  plugins: [],
} satisfies Config
