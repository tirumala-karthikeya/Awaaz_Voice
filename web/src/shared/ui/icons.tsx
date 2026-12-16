/**
 * The Awaaz icon set: 20px grid, 1.75px stroke, round caps. Drawn for this
 * product (no icon library). Decorative by default (aria-hidden); pass a
 * `title` when the icon is the only label.
 */
type IconProps = React.SVGProps<SVGSVGElement> & { title?: string }

function Svg({ title, children, ...props }: IconProps & { children: React.ReactNode }) {
  return (
    <svg
      viewBox="0 0 20 20"
      width="20"
      height="20"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden={title ? undefined : true}
      role={title ? 'img' : undefined}
      {...props}
    >
      {title && <title>{title}</title>}
      {children}
    </svg>
  )
}

/** The Awaaz mark: five bars of a voice waveform. */
export function WaveMark(props: IconProps) {
  return (
    <Svg {...props} strokeWidth={2.25}>
      <path d="M3 8.5v3M6.5 5.5v9M10 3v14M13.5 6.5v7M17 9v2" />
    </Svg>
  )
}

export const MicIcon = (p: IconProps) => <Svg {...p}><rect x="7" y="2.5" width="6" height="10" rx="3" /><path d="M4.5 9.5a5.5 5.5 0 0 0 11 0M10 15v2.5M7 17.5h6" /></Svg>
export const CallIcon = (p: IconProps) => <Svg {...p}><path d="M5 2.75h2.5l1.25 3.5-1.75 1.25a9 9 0 0 0 5.5 5.5L13.75 11.25l3.5 1.25V15a2 2 0 0 1-2 2A13.25 13.25 0 0 1 3 4.75a2 2 0 0 1 2-2Z" /></Svg>
export const FormIcon = (p: IconProps) => <Svg {...p}><rect x="3.5" y="2.5" width="13" height="15" rx="1.5" /><path d="M6.5 6.5h7M6.5 10h7M6.5 13.5h4" /></Svg>
export const CameraIcon = (p: IconProps) => <Svg {...p}><path d="M2.5 6.5a1.5 1.5 0 0 1 1.5-1.5h2l1.25-2h5.5L14 5h2a1.5 1.5 0 0 1 1.5 1.5v8.5A1.5 1.5 0 0 1 16 16.5H4A1.5 1.5 0 0 1 2.5 15Z" /><circle cx="10" cy="10.5" r="3" /></Svg>
export const CheckIcon = (p: IconProps) => <Svg {...p}><path d="m4.5 10.5 3.5 3.5 7.5-8" /></Svg>
export const WatchIcon = (p: IconProps) => <Svg {...p}><path d="M10 3 18 16.5H2Z" /><path d="M10 8.5v3.5M10 14.25v.25" /></Svg>
export const AlertIcon = (p: IconProps) => <Svg {...p}><circle cx="10" cy="10" r="7.5" /><path d="M10 6v4.5M10 13.25v.25" /></Svg>
export const InfoIcon = (p: IconProps) => <Svg {...p}><circle cx="10" cy="10" r="7.5" /><path d="M10 9v5M10 6.25v.25" /></Svg>
export const ChevronIcon = (p: IconProps) => <Svg {...p}><path d="m6 8 4 4 4-4" /></Svg>
export const TableIcon = (p: IconProps) => <Svg {...p}><rect x="2.5" y="3.5" width="15" height="13" rx="1.5" /><path d="M2.5 8h15M2.5 12.25h15M8 8v8.5" /></Svg>
export const ChartIcon = (p: IconProps) => <Svg {...p}><path d="M3 16.5h14M5.5 13.5v-4M10 13.5V5M14.5 13.5v-6" /></Svg>
export const AskIcon = (p: IconProps) => <Svg {...p}><path d="M3.5 4.5a1.5 1.5 0 0 1 1.5-1.5h10a1.5 1.5 0 0 1 1.5 1.5v7.5a1.5 1.5 0 0 1-1.5 1.5H9l-3.5 3v-3H5A1.5 1.5 0 0 1 3.5 12Z" /><path d="M7 7.25h6M7 10h4" /></Svg>
export const CloseIcon = (p: IconProps) => <Svg {...p}><path d="m5 5 10 10M15 5 5 15" /></Svg>
export const SendIcon = (p: IconProps) => <Svg {...p}><path d="M3 10 17 3l-5 14-2.5-5.5Z" /></Svg>

export const PhoneIcon = (p: IconProps) => <Svg {...p}><rect x="5.5" y="2.5" width="9" height="15" rx="2" /><path d="M9 14.5h2" /></Svg>
export const LanguagesIcon = (p: IconProps) => <Svg {...p}><path d="M3 4.5A1.5 1.5 0 0 1 4.5 3h6A1.5 1.5 0 0 1 12 4.5v4A1.5 1.5 0 0 1 10.5 10H7l-2.5 2v-2A1.5 1.5 0 0 1 3 8.5Z" /><path d="M14.5 7.5h1A1.5 1.5 0 0 1 17 9v4a1.5 1.5 0 0 1-1.5 1.5V16.5L13 14.5H10a1.5 1.5 0 0 1-1.5-1.5v-.5" /></Svg>
export const ShieldIcon = (p: IconProps) => <Svg {...p}><path d="M10 2.75 16 5v4.75c0 3.75-2.5 6.25-6 7.5-3.5-1.25-6-3.75-6-7.5V5Z" /><path d="m7.25 10 2 2 3.5-4" /></Svg>

export const CHANNEL_ICON = { voice: MicIcon, call: CallIcon, form: FormIcon, photo: CameraIcon } as const
