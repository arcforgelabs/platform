import { ArcForgeMark } from './arc-forge-mark'

// The Arc Forge word mark, as on the arcforge.au link preview: the logo
// mark is the A and the F, then "RC" and "ORGE" in Arcforge Petch Bold
// (docs/brand/arcforge-petch). No background: the mark and the letters take
// the text colour, so it works on light and dark themes.
export function ArcForgeWordmark(props: React.SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox='0 0 340 100'
      fill='currentColor'
      role='img'
      aria-label='Arc Forge'
      {...props}
    >
      <ArcForgeMark aria-hidden width='94.7' height='100' />
      <text
        x='67'
        y='37'
        fontFamily='"Arcforge Petch", var(--font-sans)'
        fontWeight='700'
        fontSize='40'
      >
        RC
      </text>
      <text
        x='98'
        y='100'
        fontFamily='"Arcforge Petch", var(--font-sans)'
        fontWeight='700'
        fontSize='84'
      >
        ORGE
      </text>
    </svg>
  )
}
