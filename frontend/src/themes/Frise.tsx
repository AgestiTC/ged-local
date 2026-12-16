/**
 * Frises et particules des thèmes — étape 4 du plan docs/plan-navbar-themes-saisons.md (décision T2)
 * ==================================================================================================
 * - Frise : une guirlande qui PEND sur le bord bas de la barre colorée (plus de bande grise), motif
 *   SVG répété propre à chaque thème (sapin, fanions, lampions, citrouilles…). Le conteneur fait
 *   0 px de haut : la mise en page ne bouge pas, la guirlande déborde sur le contenu sans capter un
 *   clic. SVG dans le code de l'écran, jamais une image chargée d'ailleurs (CSP, 100 % local).
 *   Cachée sur téléphone (< sm) : la place y est comptée. Neutre n'en a pas.
 * - Particules : neige ou confettis (sur l'écran, et aussi dans la barre), SEULEMENT si l'utilisateur les allume, et jamais quand le système
 *   demande de réduire les animations (CSS `prefers-reduced-motion`, index.css). Elles ne captent aucun clic.
 */
import type { ReactNode } from 'react'

/** Tuile par défaut des guirlandes de fanions (le motif se répète, bords raccordés). */
const TUILE_L = 80
const TUILE_H = 24

interface Decor {
  /** Ce qu'on voit, pour le catalogue (Apparence). */
  libelle: string
  motif: ReactNode
  particules?: 'neige' | 'confettis'
  /** Taille de la tuile si elle diffère de 80 × 24. */
  largeur?: number
  hauteur?: number
}

/** Corde en festons : deux arcs par tuile, accrochée en haut aux bords et au milieu (x = 0, 40, 80). */
const CORDE = 'M0 2 Q20 14 40 2 Q60 14 80 2'

function Corde({ couleur, epaisseur = 1.2 }: { couleur: string; epaisseur?: number }) {
  return <path d={CORDE} fill="none" stroke={couleur} strokeWidth={epaisseur} strokeLinecap="round" />
}

/** Fanions triangulaires pendus à la corde, aux creux et sommets des festons (x = 10, 30, 50, 70). */
function Fanions({ couleurs }: { couleurs: string[] }) {
  return <>{[10, 30, 50, 70].map((x, i) => (
    <path key={x} d={`M${x - 4} 6 L${x + 4} 6 L${x} 15 Z`} fill={couleurs[i % couleurs.length]} stroke="#00000022" strokeWidth="0.4" />
  ))}</>
}

/** Un objet suspendu : fil + dessin décalé en (x, 8). */
function Pendu({ x, y = 8, fil = 4, children }: { x: number; y?: number; fil?: number; children: ReactNode }) {
  return (
    <g>
      <line x1={x} y1={y} x2={x} y2={y + fil} stroke="#6b7280" strokeWidth="0.6" />
      <g transform={`translate(${x} ${y + fil})`}>{children}</g>
    </g>
  )
}

/** Points d'un arc de Bézier quadratique (pour poser aiguilles et lumières le long du feston). */
function surArc(p0: [number, number], p1: [number, number], p2: [number, number], n: number, dx = 0) {
  return Array.from({ length: n }, (_, k) => {
    const t = (k + 1) / (n + 1)
    const u = 1 - t
    return {
      x: u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0] + dx,
      y: u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1],
      t,
    }
  })
}

/** Guirlande de sapin : deux festons par tuile de 90 × 28, aiguilles, lumières, nœuds, boules. */
const NOEL_ARC1: [[number, number], [number, number], [number, number]] = [[0, 3], [22, 21], [45, 3]]
const NOEL_ARC2: [[number, number], [number, number], [number, number]] = [[45, 3], [68, 21], [90, 3]]
const NOEL_FESTONS = 'M0 3 Q22 21 45 3 Q68 21 90 3'
const NOEL_AIGUILLES = [
  ...surArc(...NOEL_ARC1, 11), ...surArc(...NOEL_ARC2, 11),
]
const NOEL_LUMIERES = [
  ...surArc(...NOEL_ARC1, 5).filter((_, k) => k % 2 === 0), ...surArc(...NOEL_ARC2, 5).filter((_, k) => k % 2 === 0),
]
const COULEURS_LUMIERES = ['#facc15', '#38bdf8', '#f43f5e']
const VERTS_AIGUILLES = ['#4ade80', '#16a34a', '#86efac']

const NOEL: ReactNode = (<>
  {/* branche : un gros trait sombre, un trait moyen, un fin clair */}
  <path d={NOEL_FESTONS} fill="none" stroke="#14532d" strokeWidth="6" strokeLinecap="round" />
  <path d={NOEL_FESTONS} fill="none" stroke="#166534" strokeWidth="4.2" strokeLinecap="round" />
  <path d={NOEL_FESTONS} fill="none" stroke="#15803d" strokeWidth="2.2" strokeLinecap="round" strokeDasharray="5 2" />
  {/* aiguilles en éventail de chaque côté de la branche */}
  {NOEL_AIGUILLES.map((p, k) => (
    <path key={k}
      d={`M${p.x.toFixed(1)} ${p.y.toFixed(1)} l${-3.2} ${-3} M${p.x.toFixed(1)} ${p.y.toFixed(1)} l${3.2} ${-3} M${p.x.toFixed(1)} ${p.y.toFixed(1)} l${-2.6} ${3.4} M${p.x.toFixed(1)} ${p.y.toFixed(1)} l${2.6} ${3.4}`}
      stroke={VERTS_AIGUILLES[k % VERTS_AIGUILLES.length]} strokeWidth="0.9" strokeLinecap="round" fill="none" />
  ))}
  {/* petites lumières sur la branche */}
  {NOEL_LUMIERES.map((p, k) => (
    <circle key={k} cx={p.x.toFixed(1)} cy={(p.y + 1.6).toFixed(1)} r="1.5" fill={COULEURS_LUMIERES[k % COULEURS_LUMIERES.length]} stroke="#ffffff88" strokeWidth="0.4" />
  ))}
  {/* nœud rouge à l'accroche centrale (la tuile se raccorde : demi-nœuds aux bords) */}
  <path d="M45 3 L38 -1 L38 8 Z M45 3 L52 -1 L52 8 Z" fill="#dc2626" stroke="#991b1b" strokeWidth="0.6" />
  <path d="M0 3 L-7 -1 L-7 8 Z M0 3 L7 -1 L7 8 Z M90 3 L83 -1 L83 8 Z M90 3 L97 -1 L97 8 Z" fill="#dc2626" stroke="#991b1b" strokeWidth="0.6" />
  <circle cx="45" cy="3.5" r="2.2" fill="#b91c1c" />
  <circle cx="0" cy="3.5" r="2.2" fill="#b91c1c" />
  <circle cx="90" cy="3.5" r="2.2" fill="#b91c1c" />
  {/* boules pendantes : rouge puis or, avec reflet */}
  <line x1="22" y1="12" x2="22" y2="16" stroke="#a3a3a3" strokeWidth="0.6" />
  <circle cx="22" cy="20" r="4.2" fill="#dc2626" stroke="#991b1b" strokeWidth="0.5" />
  <circle cx="20.6" cy="18.6" r="1.1" fill="#fecaca" />
  <rect x="20.4" y="15" width="3.2" height="1.6" fill="#facc15" />
  <line x1="68" y1="12" x2="68" y2="16" stroke="#a3a3a3" strokeWidth="0.6" />
  <circle cx="68" cy="20" r="4.2" fill="#eab308" stroke="#a16207" strokeWidth="0.5" />
  <circle cx="66.6" cy="18.6" r="1.1" fill="#fef9c3" />
  <rect x="66.4" y="15" width="3.2" height="1.6" fill="#a16207" />
  <line x1="45" y1="9" x2="45" y2="12" stroke="#a3a3a3" strokeWidth="0.6" />
  <path d="M45 13 L47 17 L45 22 L43 17 Z" fill="#facc15" stroke="#a16207" strokeWidth="0.4" />
</>)

export const DECORS: Record<string, Decor> = {
  'nouvel-an': {
    libelle: 'fanions, étoiles, serpentins',
    particules: 'confettis',
    motif: (<>
      <Corde couleur="#eab308" />
      <Fanions couleurs={['#f43f5e', '#6366f1', '#22c55e', '#eab308']} />
      {[20, 60].map(x => (
        <Pendu key={x} x={x} fil={3}>
          <path d="M0 0 L1.6 3.2 L5 3.6 L2.5 6 L3.2 9.5 L0 7.8 L-3.2 9.5 L-2.5 6 L-5 3.6 L-1.6 3.2 Z" fill="#facc15" stroke="#a16207" strokeWidth="0.5" />
        </Pendu>
      ))}
      <path d="M40 2 q-3 4 0 6 t0 6 t0 6" fill="none" stroke="#ec4899" strokeWidth="1.4" strokeLinecap="round" />
      <path d="M0 2 q3 4 0 6 t0 6" fill="none" stroke="#06b6d4" strokeWidth="1.4" strokeLinecap="round" />
      <rect x="25" y="17" width="2.6" height="2.6" fill="#f43f5e" transform="rotate(25 26 18)" />
      <rect x="47" y="19" width="2.6" height="2.6" fill="#6366f1" transform="rotate(-20 48 20)" />
      <circle cx="35" cy="20" r="1.2" fill="#22c55e" />
      <circle cx="73" cy="20" r="1.2" fill="#eab308" />
      <circle cx="14" cy="20" r="1.2" fill="#06b6d4" />
    </>),
  },
  epiphanie: {
    libelle: 'couronnes, fèves, fanions',
    motif: (<>
      <Corde couleur="#a16207" />
      <Fanions couleurs={['#eab308', '#7e22ce', '#eab308', '#7e22ce']} />
      {[20, 60].map(x => (
        <Pendu key={x} x={x} fil={3}>
          <path d="M-6 9 L-6 2 L-3 5.5 L0 1 L3 5.5 L6 2 L6 9 Z" fill="#facc15" stroke="#a16207" strokeWidth="0.7" />
          <circle cx="-6" cy="2" r="1" fill="#dc2626" /><circle cx="0" cy="1" r="1.1" fill="#16a34a" /><circle cx="6" cy="2" r="1" fill="#3b82f6" />
          <rect x="-6" y="7.5" width="12" height="1.6" fill="#a16207" />
        </Pendu>
      ))}
      <Pendu x={40} y={2} fil={5}><ellipse cx="0" cy="3" rx="3.6" ry="2.6" fill="#fde68a" stroke="#a16207" strokeWidth="0.7" /><circle cx="-1" cy="2.4" r="0.7" fill="#a16207" /></Pendu>
      <path d="M0 2 q2 3 0 5" stroke="#a16207" fill="none" strokeWidth="1" />
      <circle cx="33" cy="19" r="1.1" fill="#eab308" /><circle cx="48" cy="20" r="1.1" fill="#c084fc" /><circle cx="76" cy="19" r="1.1" fill="#eab308" />
    </>),
  },
  chandeleur: {
    libelle: 'crêpes, chandelles, fanions',
    motif: (<>
      <Corde couleur="#c2853f" />
      <Fanions couleurs={['#fde68a', '#f5d08a', '#fef3c7', '#fbbf24']} />
      {[20, 60].map(x => (
        <Pendu key={x} x={x} fil={3}>
          <circle cx="0" cy="5.5" r="5.3" fill="#f5d08a" stroke="#c2853f" strokeWidth="0.8" />
          <circle cx="-1.8" cy="4" r="1" fill="#c2853f" opacity="0.7" /><circle cx="2" cy="6.5" r="1.2" fill="#c2853f" opacity="0.6" /><circle cx="-0.5" cy="8" r="0.8" fill="#c2853f" opacity="0.6" />
        </Pendu>
      ))}
      <Pendu x={40} y={2} fil={3}>
        <rect x="-1.6" y="3" width="3.2" height="9" rx="0.6" fill="#fef3c7" stroke="#d97706" strokeWidth="0.6" />
        <path d="M0 0.2 Q2.4 2.6 0 4 Q-2.4 2.6 0 0.2 Z" fill="#f97316" /><circle cx="0" cy="2.6" r="0.8" fill="#fde047" />
      </Pendu>
      <circle cx="31" cy="20" r="1.3" fill="#fbbf24" /><circle cx="50" cy="19" r="1.1" fill="#f59e0b" /><circle cx="72" cy="20" r="1.3" fill="#fbbf24" />
    </>),
  },
  'mardi-gras': {
    libelle: 'masques, fanions, confettis',
    particules: 'confettis',
    motif: (<>
      <Corde couleur="#7e22ce" />
      <Fanions couleurs={['#7e22ce', '#16a34a', '#eab308', '#ec4899']} />
      {[20, 60].map((x, i) => (
        <Pendu key={x} x={x} fil={3}>
          <path d="M-8 3 Q0 -1 8 3 Q7 9 3 8.5 Q0 6.5 -3 8.5 Q-7 9 -8 3 Z" fill={i ? '#16a34a' : '#7e22ce'} stroke="#3b0764" strokeWidth="0.5" />
          <ellipse cx="-3.2" cy="4.2" rx="1.9" ry="1.2" fill="#faf5ff" /><ellipse cx="3.2" cy="4.2" rx="1.9" ry="1.2" fill="#faf5ff" />
          <path d="M8 3 L11 0 M-8 3 L-11 0" stroke="#eab308" strokeWidth="1" strokeLinecap="round" />
        </Pendu>
      ))}
      <path d="M40 2 q3 4 0 6 t0 6 t0 6" fill="none" stroke="#eab308" strokeWidth="1.4" strokeLinecap="round" />
      <path d="M0 2 q-3 4 0 6 t0 6" fill="none" stroke="#eab308" strokeWidth="1.4" strokeLinecap="round" />
      <circle cx="31" cy="20" r="1.3" fill="#16a34a" /><circle cx="49" cy="21" r="1.3" fill="#ec4899" /><circle cx="73" cy="20" r="1.3" fill="#7e22ce" />
    </>),
  },
  paques: {
    libelle: 'œufs, fleurs, fanions',
    motif: (<>
      <Corde couleur="#16a34a" />
      {[10, 30, 50, 70].map((x, i) => (
        <Pendu key={x} x={x} y={i % 2 ? 7 : 6.5} fil={2}>
          <ellipse cx="0" cy="5.5" rx="4" ry="5.5" fill={['#f9a8d4', '#a7f3d0', '#fde68a', '#bae6fd'][i]} stroke="#00000022" strokeWidth="0.5" />
          <path d="M-3.8 5 Q0 3 3.8 5" fill="none" stroke="#ffffff" strokeWidth="1" />
          <path d="M-3.4 8 L-1.5 6.5 L0 8 L1.5 6.5 L3.4 8" fill="none" stroke="#ffffff" strokeWidth="0.8" />
        </Pendu>
      ))}
      {[20, 60].map(x => (
        <g key={x} transform={`translate(${x} 9)`}>
          {[0, 72, 144, 216, 288].map(a => <ellipse key={a} cx="0" cy="-2.4" rx="1.5" ry="2.2" fill="#f9a8d4" transform={`rotate(${a})`} />)}
          <circle r="1.3" fill="#facc15" />
        </g>
      ))}
      <circle cx="40" cy="4" r="2" fill="#fde68a" stroke="#ca8a04" strokeWidth="0.5" />
      <circle cx="40" cy="7.5" r="1.1" fill="#ca8a04" />
      <circle cx="32" cy="20" r="1.1" fill="#a7f3d0" /><circle cx="48" cy="20" r="1.1" fill="#f9a8d4" /><circle cx="78" cy="20" r="1.1" fill="#bae6fd" />
    </>),
  },
  ete: {
    libelle: 'soleils, fanions, vagues',
    motif: (<>
      <Corde couleur="#0891b2" />
      <Fanions couleurs={['#06b6d4', '#f97316', '#facc15', '#ec4899']} />
      {[20, 60].map(x => (
        <Pendu key={x} x={x} fil={3}>
          <circle cx="0" cy="6" r="3.6" fill="#facc15" stroke="#eab308" strokeWidth="0.5" />
          {[0, 45, 90, 135, 180, 225, 270, 315].map(a => <line key={a} x1="0" y1="-0.2" x2="0" y2="1.6" stroke="#facc15" strokeWidth="1.2" strokeLinecap="round" transform={`translate(0 6) rotate(${a}) translate(0 -6.3)`} />)}
        </Pendu>
      ))}
      <path d="M0 22 Q5 18 10 22 T20 22 T30 22 T40 22 T50 22 T60 22 T70 22 T80 22" fill="none" stroke="#06b6d4" strokeWidth="1.6" />
      <Pendu x={40} y={2} fil={3}>
        <path d="M-4 3 Q0 -1 4 3 Q0 8 -4 3 Z" fill="#fda4af" stroke="#e11d48" strokeWidth="0.5" /><path d="M0 0 V6" stroke="#e11d48" strokeWidth="0.5" />
      </Pendu>
    </>),
  },
  rentree: {
    libelle: 'crayons, pommes, fanions',
    motif: (<>
      <Corde couleur="#1d4ed8" />
      <Fanions couleurs={['#dc2626', '#facc15', '#2563eb', '#16a34a']} />
      {[20, 60].map((x, i) => (
        <Pendu key={x} x={x} fil={3}>
          <rect x="-1.8" y="0" width="3.6" height="10" fill={i ? '#2563eb' : '#facc15'} stroke="#00000033" strokeWidth="0.4" />
          <path d="M-1.8 10 L0 13.5 L1.8 10 Z" fill="#fcd9a8" /><path d="M-0.6 12.2 L0 13.5 L0.6 12.2 Z" fill="#1f2937" />
          <rect x="-1.8" y="0" width="3.6" height="1.8" fill="#f87171" />
        </Pendu>
      ))}
      <Pendu x={40} y={2} fil={3}>
        <circle cx="-1.6" cy="4.5" r="3.2" fill="#dc2626" /><circle cx="1.6" cy="4.5" r="3.2" fill="#dc2626" />
        <path d="M0 1.5 Q2 -1 4 0 Q2 2 0 1.5 Z" fill="#16a34a" /><circle cx="-2.2" cy="3.5" r="0.8" fill="#fecaca" />
      </Pendu>
      <circle cx="31" cy="20" r="1.1" fill="#facc15" /><circle cx="49" cy="20" r="1.1" fill="#2563eb" /><circle cx="75" cy="20" r="1.1" fill="#dc2626" />
    </>),
  },
  halloween: {
    libelle: 'citrouilles, chauves-souris, araignées',
    motif: (<>
      <Corde couleur="#581c87" />
      <Fanions couleurs={['#f97316', '#1f2937', '#f97316', '#1f2937']} />
      {[20, 60].map(x => (
        <Pendu key={x} x={x} fil={3}>
          <ellipse cx="0" cy="6" rx="6" ry="5" fill="#f97316" stroke="#c2410c" strokeWidth="0.6" />
          <path d="M-2 1.5 V10.5 M2 1.5 V10.5" stroke="#c2410c" strokeWidth="0.6" fill="none" />
          <rect x="-0.8" y="-1.6" width="1.6" height="2.6" fill="#166534" />
          <path d="M-3.2 5 L-1.6 5 L-2.4 3.4 Z M3.2 5 L1.6 5 L2.4 3.4 Z M-2.6 8.2 L-1 7.4 L0 8.4 L1 7.4 L2.6 8.2 L1.4 9.4 L-1.4 9.4 Z" fill="#1f2937" />
        </Pendu>
      ))}
      <Pendu x={40} y={2} fil={3}>
        <path d="M0 3 Q-3 -1 -7 1 Q-5 3 -6 5 Q-3 4 -2 6 L0 4.5 L2 6 Q3 4 6 5 Q5 3 7 1 Q3 -1 0 3 Z" fill="#1f2937" />
        <circle cx="-1" cy="3.4" r="0.55" fill="#fde047" /><circle cx="1" cy="3.4" r="0.55" fill="#fde047" />
      </Pendu>
      <line x1="76" y1="6" x2="76" y2="15" stroke="#9ca3af" strokeWidth="0.5" />
      <circle cx="76" cy="17" r="2.2" fill="#111827" />
      <path d="M74 16 l-3 -2 M74 17 l-3.4 0.4 M74 18 l-3 2 M78 16 l3 -2 M78 17 l3.4 0.4 M78 18 l3 2" stroke="#111827" strokeWidth="0.6" fill="none" />
      <path d="M0 2 L0 11 M0 2 L9 2 M0 2 L7 7 M0 6 Q3 6 3 2 M0 9 Q5 9 6 3" stroke="#e5e7eb" strokeWidth="0.5" fill="none" />
    </>),
  },
  noel: {
    libelle: 'guirlande de sapin, boules, lumières',
    particules: 'neige',
    largeur: 90,
    hauteur: 28,
    motif: NOEL,
  },
}

/**
 * Guirlande qui pend sous la barre. Rien pour Neutre ou un thème sans décor.
 * Conteneur de 0 px de haut (aucun décalage de la mise en page), SVG en absolu par-dessus le contenu,
 * sans clic. Le parent doit être positionné ou précéder le contenu dans le flux.
 */
export function Frise({ theme }: { theme: string }) {
  const d = DECORS[theme]
  if (!d) return null
  const id = `frise-${theme}`
  const l = d.largeur ?? TUILE_L
  const h = d.hauteur ?? TUILE_H
  return (
    <div aria-hidden="true" data-frise={theme} className="hidden sm:block relative z-10 shrink-0 h-0 w-full pointer-events-none">
      <svg className="absolute left-0 -top-1.5 w-full pointer-events-none overflow-visible" width="100%" height={h} xmlns="http://www.w3.org/2000/svg">
        <defs>
          <pattern id={id} width={l} height={h} patternUnits="userSpaceOnUse">{d.motif}</pattern>
        </defs>
        <rect width="100%" height={h} fill={`url(#${id})`} />
      </svg>
    </div>
  )
}

const COULEURS_CONFETTIS = ['#f43f5e', '#eab308', '#22c55e', '#6366f1', '#06b6d4', '#a855f7']

/**
 * Neige ou confettis qui tombent ; positions fixes (pas de hasard d'un rendu à l'autre).
 * zone « ecran » (défaut) : sur toute la fenêtre ; zone « barre » : dans le calque de la barre (parent
 * positionné et clippé), derrière le texte et les boutons, chute courte et moins de grains.
 */
export function Particules({ theme, zone = 'ecran' }: { theme: string; zone?: 'ecran' | 'barre' }) {
  const type = DECORS[theme]?.particules
  if (!type) return null
  const barre = zone === 'barre'
  return (
    <div aria-hidden="true" data-particules={type} data-zone={zone}
      className={`particules pointer-events-none overflow-hidden ${barre ? 'absolute inset-0' : 'fixed inset-0 z-20'}`}>
      {Array.from({ length: barre ? 16 : 28 }, (_, i) => {
        const gauche = (i * 37) % 100
        const duree = barre ? 8 + ((i * 7) % 5) : 9 + ((i * 7) % 8)
        const retard = -((i * 13) % 17)
        const taille = type === 'neige' ? (barre ? 6 : 4) + (i % 4) : 6
        return (
          <span key={i} className={`particule particule-${type}${barre ? ' particule-barre' : ''}`} style={{
            left: `${gauche}%`, width: taille, height: type === 'neige' ? taille : taille * 0.5,
            animationDuration: `${duree}s`, animationDelay: `${retard}s`,
            background: type === 'neige' ? '#ffffff' : COULEURS_CONFETTIS[i % COULEURS_CONFETTIS.length],
          }} />
        )
      })}
    </div>
  )
}
