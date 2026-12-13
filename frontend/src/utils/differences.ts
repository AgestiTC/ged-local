/**
 * Différences entre deux textes, mot à mot, à accepter une par une (correction d'une note reMarkable).
 * Refuser tout redonne exactement `avant` ; accepter tout, exactement `apres`.
 */
export type Morceau =
  | { type: 'egal'; texte: string }
  | { type: 'change'; avant: string; apres: string }

// Au-delà (deux textes très longs et très différents), une seule différence plutôt qu'un écran figé.
const CASES_MAX = 4_000_000

export function comparer(avant: string, apres: string): Morceau[] {
  const a = avant.match(/\s+|\S+/g) ?? []
  const b = apres.match(/\s+|\S+/g) ?? []
  let d = 0
  while (d < a.length && d < b.length && a[d] === b[d]) d++
  let f = 0
  while (f < a.length - d && f < b.length - d && a[a.length - 1 - f] === b[b.length - 1 - f]) f++
  const ma = a.slice(d, a.length - f), mb = b.slice(d, b.length - f)

  const brut: Morceau[] = []
  const egal = (t: string) => {
    const p = brut[brut.length - 1]
    if (!t) return
    if (p?.type === 'egal') p.texte += t; else brut.push({ type: 'egal', texte: t })
  }
  const change = (x: string, y: string) => {
    const p = brut[brut.length - 1]
    if (!x && !y) return
    if (p?.type === 'change') { p.avant += x; p.apres += y } else brut.push({ type: 'change', avant: x, apres: y })
  }

  egal(a.slice(0, d).join(''))
  if (ma.length * mb.length > CASES_MAX) change(ma.join(''), mb.join(''))
  else {
    // Plus longue sous-suite commune, remplie depuis la fin pour la relire depuis le début.
    const L = mb.length + 1
    const t = new Uint32Array((ma.length + 1) * L)
    for (let i = ma.length - 1; i >= 0; i--)
      for (let j = mb.length - 1; j >= 0; j--)
        t[i * L + j] = ma[i] === mb[j] ? t[(i + 1) * L + j + 1] + 1 : Math.max(t[(i + 1) * L + j], t[i * L + j + 1])
    let i = 0, j = 0
    while (i < ma.length && j < mb.length) {
      if (ma[i] === mb[j]) { egal(ma[i]); i++; j++ }
      else if (t[(i + 1) * L + j] >= t[i * L + j + 1]) change(ma[i++], '')
      else change('', mb[j++])
    }
    change(ma.slice(i).join(''), mb.slice(j).join(''))
  }
  egal(a.slice(a.length - f).join(''))

  // Deux changements séparés par un simple espace n'en font qu'un (« a b » → « c d »).
  const sortie: Morceau[] = []
  for (const m of brut) {
    const p = sortie[sortie.length - 1], pp = sortie[sortie.length - 2]
    if (m.type === 'change' && p?.type === 'egal' && /^[^\S\n]+$/.test(p.texte) && pp?.type === 'change') {
      pp.avant += p.texte + m.avant
      pp.apres += p.texte + m.apres
      sortie.pop()
    } else sortie.push({ ...m })
  }
  return sortie
}

/** Le texte obtenu avec les différences acceptées (rangs dans la liste des morceaux). */
export function appliquer(morceaux: Morceau[], acceptees: ReadonlySet<number>): string {
  return morceaux.map((m, i) => (m.type === 'egal' ? m.texte : acceptees.has(i) ? m.apres : m.avant)).join('')
}

/**
 * La seconde lecture d'une page, mise en forme comme la première : un modèle ajoute volontiers tirets, gras et
 * apostrophes courbes. Sans ça, ces différences-là noient les mots lus autrement.
 */
export function commeLaPremiere(seconde: string, premiere: string): string {
  let t = seconde.replace(/^[ \t]+/gm, '')
  if (!premiere.includes('’')) t = t.replace(/’/g, "'")
  if (!premiere.includes('**')) t = t.replace(/\*\*/g, '')
  if (!/^\s*[-*] /m.test(premiere)) t = t.replace(/^[-*] (?:\[[ x]\] )?/gm, '')
  if (!/^\s*#/m.test(premiere)) t = t.replace(/^#+ /gm, '')
  return t
}
