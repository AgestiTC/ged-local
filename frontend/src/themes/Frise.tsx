/**
 * Frises et particules des thèmes — étape 4 du plan docs/plan-navbar-themes-saisons.md (décision T2)
 * ==================================================================================================
 * - Frise : une bande de 18 px sous la barre, motif SVG répété, propre à chaque thème (guirlande,
 *   citrouilles, œufs…). SVG dans le code de l'écran, jamais une image chargée d'ailleurs (CSP, 100 % local).
 *   Cachée sur téléphone (< sm) : la place y est comptée. Neutre n'en a pas.
 * - Particules : neige ou confettis, SEULEMENT si l'utilisateur les allume, et jamais quand le système
 *   demande de réduire les animations (CSS `prefers-reduced-motion`, index.css). Elles ne captent aucun clic.
 */
import type { ReactNode } from 'react'

const TUILE_L = 40
const TUILE_H = 18

interface Decor {
  /** Ce qu'on voit, pour le catalogue (Apparence). */
  libelle: string
  motif: ReactNode
  particules?: 'neige' | 'confettis'
}

export const DECORS: Record<string, Decor> = {
  'nouvel-an': {
    libelle: 'confettis, serpentins',
    particules: 'confettis',
    motif: (<>
      <path d="M0 9 Q5 3 10 9 T20 9" fill="none" stroke="#eab308" strokeWidth="1.6" />
      <rect x="25" y="4" width="3" height="3" fill="#f43f5e" transform="rotate(20 26 5)" />
      <rect x="33" y="11" width="3" height="3" fill="#6366f1" transform="rotate(-25 34 12)" />
      <circle cx="29" cy="13" r="1.4" fill="#eab308" />
      <circle cx="37" cy="5" r="1.2" fill="#22c55e" />
    </>),
  },
  epiphanie: {
    libelle: 'couronnes, fèves',
    motif: (<>
      <path d="M5 13 L5 6 L9 9.5 L13 5 L17 9.5 L21 6 L21 13 Z" fill="#eab308" stroke="#a16207" strokeWidth="0.8" />
      <circle cx="13" cy="5" r="1.2" fill="#dc2626" />
      <ellipse cx="31" cy="10" rx="3" ry="2.2" fill="#fde68a" stroke="#a16207" strokeWidth="0.7" />
    </>),
  },
  chandeleur: {
    libelle: 'crêpes',
    motif: (<>
      <circle cx="12" cy="9" r="6" fill="#f5d08a" stroke="#c2853f" strokeWidth="0.8" />
      <circle cx="10" cy="7.5" r="1.1" fill="#c2853f" opacity="0.7" />
      <circle cx="14" cy="10.5" r="1.3" fill="#c2853f" opacity="0.6" />
      <circle cx="31" cy="9" r="2.2" fill="#fef3c7" stroke="#d97706" strokeWidth="0.6" />
    </>),
  },
  'mardi-gras': {
    libelle: 'masques',
    particules: 'confettis',
    motif: (<>
      <path d="M4 7 Q12 3 20 7 Q19 13 14 12 Q12 10 10 12 Q5 13 4 7 Z" fill="#7e22ce" />
      <ellipse cx="9" cy="8" rx="2" ry="1.3" fill="#faf5ff" />
      <ellipse cx="15" cy="8" rx="2" ry="1.3" fill="#faf5ff" />
      <circle cx="28" cy="6" r="1.6" fill="#16a34a" />
      <circle cx="34" cy="12" r="1.6" fill="#eab308" />
    </>),
  },
  paques: {
    libelle: 'œufs, cloches',
    motif: (<>
      <ellipse cx="10" cy="10" rx="4" ry="5.5" fill="#f9a8d4" />
      <path d="M6.3 9 Q10 7 13.7 9" fill="none" stroke="#fff" strokeWidth="1" />
      <ellipse cx="30" cy="10" rx="4" ry="5.5" fill="#a7f3d0" />
      <circle cx="28.5" cy="9" r="0.9" fill="#fff" /><circle cx="31.5" cy="11.5" r="0.9" fill="#fff" />
    </>),
  },
  ete: {
    libelle: 'soleils, vagues',
    motif: (<>
      <circle cx="10" cy="7" r="3.5" fill="#facc15" />
      <path d="M10 1 V2.5 M10 11.5 V13 M4 7 H5.5 M14.5 7 H16" stroke="#facc15" strokeWidth="1.2" />
      <path d="M0 15 Q5 11 10 15 T20 15 T30 15 T40 15" fill="none" stroke="#06b6d4" strokeWidth="1.8" />
    </>),
  },
  rentree: {
    libelle: 'crayons, cahiers',
    motif: (<>
      <rect x="3" y="7" width="14" height="4" rx="0.5" fill="#facc15" />
      <path d="M17 7 L21 9 L17 11 Z" fill="#fcd9a8" /><path d="M20 8.5 L21 9 L20 9.5 Z" fill="#1f2937" />
      <rect x="1.5" y="7" width="1.5" height="4" fill="#f87171" />
      <rect x="27" y="4" width="9" height="11" rx="1" fill="#dc2626" />
      <rect x="28.5" y="6.5" width="6" height="1" fill="#fee2e2" /><rect x="28.5" y="9" width="6" height="1" fill="#fee2e2" />
    </>),
  },
  halloween: {
    libelle: 'citrouilles, chauves-souris',
    motif: (<>
      <ellipse cx="10" cy="11" rx="6" ry="4.8" fill="#f97316" />
      <path d="M7 11 V9 M10 11.5 V8.5 M13 11 V9" stroke="#c2410c" strokeWidth="0.7" />
      <rect x="9.3" y="4.5" width="1.4" height="2.5" fill="#166534" />
      <path d="M24 7 Q27 4 30 7 Q33 4 36 7 Q33 6.5 32 9 Q30 7.5 28 9 Q27 6.5 24 7 Z" fill="#1f2937" />
    </>),
  },
  noel: {
    libelle: 'guirlande',
    particules: 'neige',
    motif: (<>
      <path d="M0 4 Q10 12 20 4 T40 4" fill="none" stroke="#15803d" strokeWidth="3" strokeLinecap="round" />
      <path d="M0 4 Q10 12 20 4 T40 4" fill="none" stroke="#22c55e" strokeWidth="1" strokeDasharray="2 3" />
      <line x1="10" y1="8" x2="10" y2="10.5" stroke="#a3a3a3" strokeWidth="0.6" />
      <circle cx="10" cy="13" r="2.8" fill="#dc2626" />
      <line x1="30" y1="8" x2="30" y2="10.5" stroke="#a3a3a3" strokeWidth="0.6" />
      <circle cx="30" cy="13" r="2.8" fill="#eab308" />
    </>),
  },
}

/** Bande décorée sous la barre. Rien pour Neutre ou un thème sans décor. */
export function Frise({ theme }: { theme: string }) {
  const d = DECORS[theme]
  if (!d) return null
  const id = `frise-${theme}`
  return (
    <div aria-hidden="true" data-frise={theme} className="hidden sm:block shrink-0 h-[18px] bg-gray-50 border-b border-gray-200 overflow-hidden">
      <svg width="100%" height={TUILE_H} xmlns="http://www.w3.org/2000/svg">
        <defs>
          <pattern id={id} width={TUILE_L} height={TUILE_H} patternUnits="userSpaceOnUse">{d.motif}</pattern>
        </defs>
        <rect width="100%" height={TUILE_H} fill={`url(#${id})`} />
      </svg>
    </div>
  )
}

const COULEURS_CONFETTIS = ['#f43f5e', '#eab308', '#22c55e', '#6366f1', '#06b6d4', '#a855f7']

/** Neige ou confettis qui tombent ; positions fixes (pas de hasard d'un rendu à l'autre). */
export function Particules({ theme }: { theme: string }) {
  const type = DECORS[theme]?.particules
  if (!type) return null
  return (
    <div aria-hidden="true" data-particules={type} className="particules pointer-events-none fixed inset-0 z-20 overflow-hidden">
      {Array.from({ length: 28 }, (_, i) => {
        const gauche = (i * 37) % 100
        const duree = 9 + ((i * 7) % 8)
        const retard = -((i * 13) % 17)
        const taille = type === 'neige' ? 4 + (i % 4) : 6
        return (
          <span key={i} className={`particule particule-${type}`} style={{
            left: `${gauche}%`, width: taille, height: type === 'neige' ? taille : taille * 0.5,
            animationDuration: `${duree}s`, animationDelay: `${retard}s`,
            background: type === 'neige' ? '#ffffff' : COULEURS_CONFETTIS[i % COULEURS_CONFETTIS.length],
          }} />
        )
      })}
    </div>
  )
}
