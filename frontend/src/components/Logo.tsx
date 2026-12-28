import { app } from '@/lib/app'

/** The logo as a picture, light or dark like the theme (main.tsx follows the same setting). */
export function Logo({ subtitle }: { subtitle?: boolean }) {
  const file = `/reviewer-zero-logo/${subtitle ? 'logo-subtitle' : 'logo'}`
  return (
    <picture>
      <source media="(prefers-color-scheme: dark)" srcSet={`${file}-dark.svg`} />
      <img
        src={`${file}-light.svg`}
        alt={subtitle ? `${app.name}: ${app.subtitle}` : app.name}
        className={subtitle ? 'h-12 w-auto object-contain object-left sm:h-14' : 'h-8 w-auto'}
      />
    </picture>
  )
}
