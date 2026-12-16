/**
 * Scènes animées dans la barre — de temps en temps, une petite scène traverse (ou s'anime dans) la barre
 * colorée : le Père Noël et ses rennes, des bonhommes qui se lancent des boules de neige, une chauve-souris…
 * ==============================================================================================
 * - Une scène à la fois, au hasard parmi celles du thème (`SCENES`), après un délai aléatoire :
 *   première apparition 8 à 30 s après l'affichage, puis 45 s à 3 min après la FIN de la précédente.
 * - Rien du tout si : thème sans scène (Neutre…), interrupteur « Scènes animées dans la barre » coupé,
 *   système qui demande de réduire les animations (testé au lancement, + règle CSS de repli),
 *   onglet caché (on ne lance rien, on replanifie).
 * - SVG dans le code de l'écran uniquement (CSP stricte, 100 % local) ; `pointer-events: none` partout
 *   et `aria-hidden` : une scène ne capte jamais un clic et n'est pas lue.
 * - Tous les minuteurs sont nettoyés au démontage / au changement de thème ou d'interrupteur.
 * - Le hasard est injectable (`alea`, par défaut Math.random) pour les tests.
 * Le parent (BarreNavigation) fournit le calque borné qui clippe la scène à la hauteur de la barre.
 * Les animations (keyframes) sont dans index.css (`.scene-*`).
 */
import { useEffect, useRef, useState, type ReactNode } from 'react'

export interface Scene {
  id: string
  /** Durée de l'animation, en secondes (8 à 12). */
  duree: number
  /** `traverse` : va d'un bord à l'autre ; `ponctuelle` : apparaît à un endroit au hasard puis disparaît. */
  mode: 'traverse' | 'ponctuelle'
  rendu: ReactNode
}

/** [min, max] en ms. */
export const DELAI_PREMIER_MS: [number, number] = [8_000, 30_000]
export const DELAI_ENTRE_MS: [number, number] = [45_000, 180_000]

/** Hauteur d'affichage des scènes (la barre fait ~44 px : on reste dessous). */
const H = 30

/** Enveloppe SVG commune : décorative, sans clic, sans lien ni image. */
function Svg({ largeur, hauteur, children }: { largeur: number; hauteur: number; children: ReactNode }) {
  return (
    <svg viewBox={`0 0 ${largeur} ${hauteur}`} height={H} width={(H * largeur) / hauteur}
      className="pointer-events-none overflow-visible" aria-hidden="true" focusable="false">
      {children}
    </svg>
  )
}

/* ─── Noël ─────────────────────────────────────────────────────────────────────────────────── */

/** Un renne tourné vers la droite, posé en (x, 0). */
function Renne({ x, nez = false }: { x: number; nez?: boolean }) {
  return (
    <g transform={`translate(${x} 0)`}>
      <g className="scene-galop">
        <ellipse cx="9" cy="23" rx="8" ry="4.6" fill="#92400e" />
        <path d="M4 26 L3 34 M8 27 L8 34 M13 27 L14 34 M17 26 L19 33" stroke="#78350f" strokeWidth="1.5" strokeLinecap="round" />
        <path d="M14 20 L19 14" stroke="#92400e" strokeWidth="3.2" strokeLinecap="round" />
        <circle cx="21" cy="13" r="3.2" fill="#a16207" />
        <path d="M19.5 10.5 L18 5 M18 5 L15.5 6 M18 5 L19 2.5 M22 10 L24 4.5 M24 4.5 L26.5 5.5 M24 4.5 L23.5 2" stroke="#78350f" strokeWidth="1" fill="none" strokeLinecap="round" />
        <circle cx="21.8" cy="12.4" r="0.6" fill="#111827" />
        <circle cx="24" cy="14.2" r={nez ? 1.5 : 0.9} fill={nez ? '#ef4444' : '#451a03'} />
      </g>
    </g>
  )
}

const TRAINEAU = (
  <Svg largeur={132} hauteur={40}>
    <g className="scene-vol">
      {/* attelage */}
      <path d="M44 24 L60 22 L84 22" stroke="#78350f" strokeWidth="0.8" fill="none" />
      <Renne x={58} />
      <Renne x={98} nez />
      {/* traîneau */}
      <path d="M2 21 Q2 30 12 30 L36 30 Q43 30 43 20 Z" fill="#b91c1c" stroke="#7f1d1d" strokeWidth="0.8" />
      <path d="M0 34 Q22 37 42 34 Q47 34 46 29" stroke="#facc15" strokeWidth="1.6" fill="none" strokeLinecap="round" />
      <path d="M8 30 L8 34 M32 30 L32 34" stroke="#facc15" strokeWidth="1" />
      {/* hotte de cadeaux */}
      <path d="M4 21 Q6 10 15 12 Q16 18 14 21 Z" fill="#92400e" stroke="#451a03" strokeWidth="0.6" />
      <rect x="6" y="9" width="4" height="4" fill="#38bdf8" /><rect x="10" y="8" width="4" height="4" fill="#4ade80" />
      {/* Père Noël */}
      <circle cx="26" cy="17" r="7" fill="#dc2626" />
      <circle cx="26" cy="9.5" r="3.6" fill="#fcd9a8" />
      <path d="M22.4 11 Q26 17 29.6 11 Q26 13 22.4 11 Z" fill="#ffffff" />
      <path d="M22.5 8.5 Q26 1 30 8.5 Z" fill="#dc2626" /><circle cx="30.4" cy="3.6" r="1.5" fill="#ffffff" />
      <rect x="22" y="7.6" width="8" height="1.8" fill="#ffffff" />
      <path d="M31 16 L36 22" stroke="#dc2626" strokeWidth="2.4" strokeLinecap="round" />
    </g>
  </Svg>
)

/** Deux bonhommes de neige-en-bonnet qui se renvoient des boules (CSS : .scene-boule-a / -b). */
function Bonhomme({ x, couleur, retourne = false }: { x: number; couleur: string; retourne?: boolean }) {
  return (
    <g transform={`translate(${x} 0) ${retourne ? 'scale(-1 1)' : ''}`}>
      <circle cx="0" cy="12" r="4" fill="#fcd9a8" />
      <path d="M-4.2 10.5 Q0 3 4.2 10.5 Z" fill={couleur} /><circle cx="0" cy="4.4" r="1.4" fill="#ffffff" />
      <path d="M-6 31 Q-6 18 0 18 Q6 18 6 31 Z" fill={couleur} />
      <path d="M4 21 L10 17" stroke={couleur} strokeWidth="2.4" strokeLinecap="round" />
    </g>
  )
}

const BOULES_DE_NEIGE = (
  <Svg largeur={80} hauteur={40}>
    <ellipse cx="40" cy="35" rx="38" ry="4" fill="#ffffff" opacity="0.85" />
    <Bonhomme x={10} couleur="#dc2626" />
    <Bonhomme x={70} couleur="#16a34a" retourne />
    <circle className="scene-boule-a" cx="20" cy="17" r="2.4" fill="#ffffff" stroke="#94a3b8" strokeWidth="0.6" />
    <circle className="scene-boule-b" cx="60" cy="17" r="2.4" fill="#ffffff" stroke="#94a3b8" strokeWidth="0.6" />
  </Svg>
)

/* ─── Jour de l'an ─────────────────────────────────────────────────────────────────────────── */

/** Une gerbe qui éclate en (x, y) : rayons + paillettes, une couleur dominante et une pointe d'or.
 *  `retard` décale l'éclatement (CSS .scene-gerbe : grossit, brille, retombe en s'éteignant). */
function Gerbe({ x, y, couleur, retard }: { x: number; y: number; couleur: string; retard: number }) {
  const rayons = Array.from({ length: 12 }, (_, i) => (i * Math.PI) / 6)
  return (
    <g transform={`translate(${x} ${y})`}>
      {/* La fusée monte depuis le bas avant que la gerbe n'éclate. */}
      <line className="scene-fusee" x1="0" y1={40 - y} x2="0" y2={34 - y} stroke="#fde68a" strokeWidth="1"
        strokeLinecap="round" style={{ animationDelay: `${retard}s` }} />
      <g className="scene-gerbe" style={{ animationDelay: `${retard}s` }}>
        {rayons.map((a, i) => (
          <line key={i} x1={Math.cos(a) * 2.5} y1={Math.sin(a) * 2.5} x2={Math.cos(a) * 9} y2={Math.sin(a) * 9}
            stroke={i % 3 === 0 ? '#facc15' : couleur} strokeWidth="1.1" strokeLinecap="round" />
        ))}
        {rayons.map((a, i) => (
          <circle key={`p${i}`} cx={Math.cos(a + 0.26) * 11} cy={Math.sin(a + 0.26) * 11} r="0.8" fill={couleur} />
        ))}
        <circle cx="0" cy="0" r="1.4" fill="#ffffff" />
      </g>
    </g>
  )
}

const FEU_D_ARTIFICE = (
  <Svg largeur={90} hauteur={40}>
    <Gerbe x={18} y={14} couleur="#f43f5e" retard={0} />
    <Gerbe x={48} y={11} couleur="#38bdf8" retard={0.9} />
    <Gerbe x={74} y={16} couleur="#a3e635" retard={1.7} />
  </Svg>
)

/* ─── Mardi gras ───────────────────────────────────────────────────────────────────────────── */

/** Roue à rayons qui tourne sur place (CSS .scene-roue). */
function Roue({ x }: { x: number }) {
  return (
    <g className="scene-roue">
      <circle cx={x} cy="34" r="5" fill="#1f2937" />
      <circle cx={x} cy="34" r="3.6" fill="#facc15" />
      <path d={`M${x - 3.6} 34 H${x + 3.6} M${x} 30.4 V37.6`} stroke="#1f2937" strokeWidth="0.9" />
      <circle cx={x} cy="34" r="1" fill="#1f2937" />
    </g>
  )
}

/** Confettis qui sautillent derrière le char (il roule vers la droite) ; `retard` décale chacun. */
const CONFETTIS: { x: number; y: number; c: string; r: number }[] = [
  { x: 4, y: 8, c: '#f43f5e', r: 0 }, { x: 10, y: 15, c: '#22c55e', r: 0.3 }, { x: 3, y: 21, c: '#facc15', r: 0.6 },
  { x: 13, y: 5, c: '#6366f1', r: 0.9 }, { x: 8, y: 26, c: '#06b6d4', r: 0.45 }, { x: 16, y: 18, c: '#f97316', r: 0.75 },
]

const CHAR_CARNAVAL = (
  <Svg largeur={120} hauteur={40}>
    {CONFETTIS.map((k, i) => (
      <rect key={i} className="scene-confetti" x={k.x} y={k.y} width="2.4" height="1.6" rx="0.3" fill={k.c}
        style={{ animationDelay: `${k.r}s` }} />
    ))}
    <g className="scene-galop">
      {/* Serpentins qui flottent à l'arrière du char. */}
      <path d="M26 22 Q22 16 26 12 T24 4" fill="none" stroke="#22c55e" strokeWidth="1.1" strokeLinecap="round" />
      <path d="M30 22 Q27 17 31 14 T29 7" fill="none" stroke="#f43f5e" strokeWidth="1.1" strokeLinecap="round" />
      {/* Plateau violet à galon d'or, jupe à franges. */}
      <rect x="20" y="22" width="84" height="8" rx="1.5" fill="#7e22ce" />
      <rect x="20" y="22" width="84" height="1.8" fill="#facc15" />
      {Array.from({ length: 14 }, (_, i) => (
        <path key={i} d={`M${22 + i * 6} 30 l3 3.5 l3 -3.5 Z`} fill={i % 2 ? '#16a34a' : '#facc15'} />
      ))}
      {/* Le grand masque de carnaval, plumes comprises. */}
      <path d="M62 8 Q58 0 61 -4 M66 7 Q66 -2 70 -5 M70 8 Q74 1 78 0" fill="none" stroke="#16a34a" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M48 11 Q66 3 84 11 Q83 21 73 19.5 Q66 15 59 19.5 Q49 21 48 11 Z" fill="#7e22ce" stroke="#facc15" strokeWidth="1.2" />
      <ellipse cx="58" cy="13" rx="4" ry="2.4" fill="#faf5ff" />
      <ellipse cx="74" cy="13" rx="4" ry="2.4" fill="#faf5ff" />
      <circle cx="66" cy="9" r="1.4" fill="#f43f5e" />
      <path d="M66 22 V16" stroke="#a16207" strokeWidth="1.4" />
    </g>
    <Roue x={32} />
    <Roue x={92} />
  </Svg>
)

/* ─── Épiphanie ────────────────────────────────────────────────────────────────────────────── */

/** Un roi mage en marche (manteau, couronne d'or, présent dans les mains), posé en x ; `retard` décale son pas. */
function Roi({ x, manteau, peau, retard }: { x: number; manteau: string; peau: string; retard: number }) {
  return (
    <g className="scene-galop" style={{ animationDelay: `${retard}s` }}>
      <path d={`M${x - 6} 38 Q${x - 5} 20 ${x} 18 Q${x + 5} 20 ${x + 6} 38 Z`} fill={manteau} />
      <rect x={x - 6} y="30" width="12" height="1.6" fill="#facc15" />
      <circle cx={x} cy="14" r="3.6" fill={peau} />
      <path d={`M${x - 3.6} 11 L${x - 3.6} 7 L${x - 1.6} 9 L${x} 6.2 L${x + 1.6} 9 L${x + 3.6} 7 L${x + 3.6} 11 Z`} fill="#facc15" stroke="#a16207" strokeWidth="0.5" />
      <rect x={x + 3} y="22" width="4" height="3.4" rx="0.6" fill="#facc15" stroke="#a16207" strokeWidth="0.5" />
    </g>
  )
}

const ROIS_MAGES = (
  <Svg largeur={110} hauteur={40}>
    <Roi x={14} manteau="#1d4ed8" peau="#fcd9a8" retard={0} />
    <Roi x={38} manteau="#b91c1c" peau="#8d5524" retard={0.17} />
    <Roi x={62} manteau="#15803d" peau="#e0ac69" retard={0.34} />
    {/* L'étoile qui les guide, devant eux, avec sa traîne. */}
    <path d="M90 6 L78 13" stroke="#fde68a" strokeWidth="0.9" strokeLinecap="round" opacity="0.8" />
    <g className="scene-etoile">
      <path d="M92 0 L93.6 4.4 L98 4.6 L94.6 7.4 L95.8 11.8 L92 9.2 L88.2 11.8 L89.4 7.4 L86 4.6 L90.4 4.4 Z" fill="#facc15" stroke="#fef9c3" strokeWidth="0.5" />
    </g>
  </Svg>
)

/* ─── Chandeleur ───────────────────────────────────────────────────────────────────────────── */

const CREPE_SAUTEE = (
  <Svg largeur={60} hauteur={40}>
    {/* La crêpe monte, se retourne et retombe dans la poêle (CSS .scene-crepe). */}
    <g className="scene-crepe">
      <ellipse cx="24" cy="28" rx="10" ry="2.6" fill="#f5d08a" stroke="#c2853f" strokeWidth="0.7" />
      <circle cx="20" cy="27.6" r="0.9" fill="#c2853f" opacity="0.7" />
      <circle cx="27" cy="28.4" r="1" fill="#c2853f" opacity="0.6" />
    </g>
    <path d="M12 30 Q24 37 36 30 Z" fill="#374151" />
    <rect x="35" y="29.2" width="20" height="2.6" rx="1.3" fill="#78350f" transform="rotate(-8 35 30.5)" />
    <circle cx="8" cy="10" r="1.2" fill="#fef3c7" /><circle cx="44" cy="6" r="1" fill="#fef3c7" />
  </Svg>
)

/* ─── Rentrée ──────────────────────────────────────────────────────────────────────────────── */

const AVION_PAPIER = (
  <Svg largeur={90} hauteur={30}>
    <path d="M2 22 Q14 14 26 20 T50 16" fill="none" stroke="#ffffff" strokeWidth="1" strokeDasharray="2 3" opacity="0.8" />
    <g className="scene-vol">
      <path d="M54 15 L86 8 L66 24 Z" fill="#ffffff" stroke="#94a3b8" strokeWidth="0.6" />
      <path d="M66 24 L70 16 L86 8 Z" fill="#e2e8f0" stroke="#94a3b8" strokeWidth="0.6" />
      <path d="M54 15 L70 16" stroke="#94a3b8" strokeWidth="0.6" />
      <path d="M60 14.6 L66 14.4" stroke="#60a5fa" strokeWidth="0.5" />
    </g>
  </Svg>
)

/* ─── Autres thèmes ────────────────────────────────────────────────────────────────────────── */

const CHAUVE_SOURIS = (
  <Svg largeur={44} hauteur={26}>
    <g className="scene-vol">
      <g className="scene-aile">
        <path d="M22 12 Q14 0 1 5 Q6 8 5 14 Q10 11 13 16 Q18 12 22 15 Z" fill="#1f2937" />
        <path d="M22 12 Q30 0 43 5 Q38 8 39 14 Q34 11 31 16 Q26 12 22 15 Z" fill="#1f2937" />
      </g>
      <ellipse cx="22" cy="14" rx="4" ry="5.5" fill="#111827" />
      <path d="M19.5 9.5 L19 5.5 L22 8 L25 5.5 L24.5 9.5 Z" fill="#111827" />
      <circle cx="20.6" cy="12" r="0.9" fill="#fde047" /><circle cx="23.4" cy="12" r="0.9" fill="#fde047" />
    </g>
  </Svg>
)

const CLOCHE_VOLANTE = (
  <Svg largeur={44} hauteur={34}>
    <g className="scene-vol">
      <g className="scene-aile">
        <ellipse cx="9" cy="12" rx="8" ry="4" fill="#ffffff" stroke="#cbd5e1" strokeWidth="0.6" transform="rotate(-25 9 12)" />
        <ellipse cx="35" cy="12" rx="8" ry="4" fill="#ffffff" stroke="#cbd5e1" strokeWidth="0.6" transform="rotate(25 35 12)" />
      </g>
      <path d="M22 3 Q12 4 11 22 L33 22 Q32 4 22 3 Z" fill="#facc15" stroke="#a16207" strokeWidth="0.8" />
      <circle cx="22" cy="25" r="2.2" fill="#a16207" />
      <circle cx="22" cy="2.5" r="1.4" fill="#a16207" />
      <path d="M16 11 Q22 8 28 11" stroke="#fef08a" strokeWidth="1" fill="none" />
    </g>
  </Svg>
)

const AVION_BANDEROLE = (
  <Svg largeur={120} hauteur={30}>
    <g className="scene-vol">
      {/* banderole à rayures, traînée derrière l'avion */}
      <path d="M44 15 L52 14" stroke="#6b7280" strokeWidth="0.8" />
      <rect x="2" y="9" width="42" height="12" rx="1.5" fill="#fef3c7" stroke="#a16207" strokeWidth="0.6" />
      {[8, 16, 24, 32].map((x, i) => <rect key={x} x={x} y="11" width="4" height="8" fill={['#f97316', '#06b6d4', '#ec4899', '#22c55e'][i]} />)}
      {/* avion */}
      <path d="M52 15 Q56 10 70 11 L96 12 Q106 13 110 16 Q106 20 96 19 L70 19 Q56 20 52 15 Z" fill="#ef4444" stroke="#991b1b" strokeWidth="0.7" />
      <path d="M52 14 L47 6 L56 12 Z" fill="#ef4444" stroke="#991b1b" strokeWidth="0.6" />
      <path d="M72 15 L80 3 L86 4 L82 15 Z M72 16 L80 27 L86 26 L82 16 Z" fill="#fca5a5" stroke="#991b1b" strokeWidth="0.6" />
      <ellipse cx="96" cy="14" rx="4" ry="2.4" fill="#bae6fd" stroke="#0369a1" strokeWidth="0.5" />
      <g className="scene-helice"><path d="M111 10 L111 22" stroke="#374151" strokeWidth="1.6" strokeLinecap="round" /></g>
    </g>
  </Svg>
)

/**
 * Scènes par thème : chaque fête décorée a la sienne. Pas d'entrée = pas de scène (Neutre).
 * L'ordre compte pour le hasard (alea bas = première, alea haut = dernière) : le traîneau passe en premier.
 */
export const SCENES: Record<string, Scene[]> = {
  noel: [
    { id: 'traineau', duree: 11, mode: 'traverse', rendu: TRAINEAU },
    { id: 'boules-de-neige', duree: 9, mode: 'ponctuelle', rendu: BOULES_DE_NEIGE },
  ],
  halloween: [{ id: 'chauve-souris', duree: 9, mode: 'traverse', rendu: CHAUVE_SOURIS }],
  paques: [{ id: 'cloche-volante', duree: 10, mode: 'traverse', rendu: CLOCHE_VOLANTE }],
  ete: [{ id: 'avion-banderole', duree: 12, mode: 'traverse', rendu: AVION_BANDEROLE }],
  'nouvel-an': [{ id: 'feu-d-artifice', duree: 8, mode: 'ponctuelle', rendu: FEU_D_ARTIFICE }],
  'mardi-gras': [{ id: 'char-carnaval', duree: 12, mode: 'traverse', rendu: CHAR_CARNAVAL }],
  epiphanie: [{ id: 'rois-mages', duree: 12, mode: 'traverse', rendu: ROIS_MAGES }],
  chandeleur: [{ id: 'crepe-sautee', duree: 8, mode: 'ponctuelle', rendu: CREPE_SAUTEE }],
  rentree: [{ id: 'avion-papier', duree: 9, mode: 'traverse', rendu: AVION_PAPIER }],
}

/** Le système demande de réduire les animations ? (matchMedia absent = non). */
function mouvementReduit(): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    && !!window.matchMedia('(prefers-reduced-motion: reduce)')?.matches
}

interface Courante { scene: Scene; cle: number; x: number }

interface Props {
  theme: string
  /** Interrupteur « Scènes animées dans la barre » (Paramètres › Apparence). */
  actif: boolean
  /** Hasard injectable (0 ≤ n < 1) ; Math.random par défaut. */
  alea?: () => number
}

export default function ScenesBarre({ theme, actif, alea = () => Math.random() }: Props) {
  const aleaRef = useRef(alea)
  aleaRef.current = alea
  const [courante, setCourante] = useState<Courante | null>(null)
  const liste = SCENES[theme]

  useEffect(() => {
    setCourante(null)
    if (!actif || !liste?.length || mouvementReduit()) return
    let minuteur: ReturnType<typeof setTimeout> | undefined
    let compteur = 0
    const dans = ([min, max]: [number, number]) => min + aleaRef.current() * (max - min)

    const planifier = (plage: [number, number]) => { minuteur = setTimeout(lancer, dans(plage)) }
    function lancer() {
      // Onglet caché ou réduction demandée depuis : on ne lance rien, on retente plus tard.
      if (document.hidden || mouvementReduit()) { planifier(DELAI_ENTRE_MS); return }
      const scene = liste[Math.min(liste.length - 1, Math.floor(aleaRef.current() * liste.length))]
      setCourante({ scene, cle: ++compteur, x: 5 + aleaRef.current() * 70 })
      minuteur = setTimeout(() => { setCourante(null); planifier(DELAI_ENTRE_MS) }, scene.duree * 1000)
    }
    planifier(DELAI_PREMIER_MS)
    return () => { if (minuteur !== undefined) clearTimeout(minuteur) }
  }, [actif, theme, liste])

  if (!courante) return null
  const { scene, cle, x } = courante
  return (
    <div key={cle} data-scene={scene.id} aria-hidden="true"
      className={`scene-barre scene-${scene.mode} pointer-events-none absolute inset-y-0 flex items-center`}
      style={{ animationDuration: `${scene.duree}s`, ...(scene.mode === 'ponctuelle' ? { left: `${x}%` } : {}) }}>
      {scene.rendu}
    </div>
  )
}
