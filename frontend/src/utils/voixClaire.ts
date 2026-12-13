/**
 * « Voix plus claire » : rend une réunion lointaine ou étouffée plus facile à comprendre, à l'écoute seulement
 * (le fichier n'est pas modifié). Coupe le ronflement, relève les consonnes, puis rapproche les passages faibles
 * des passages forts. Web Audio marche aussi en HTTP, donc sur les deux adresses de Matothèque.
 */

/** Monte la chaîne dans `ctx` et rend son entrée et sa sortie. */
export function chaineVoix(ctx: BaseAudioContext): { entree: AudioNode; sortie: AudioNode } {
  const filtre = (type: BiquadFilterType, frequence: number, gain = 0, q = 0.7) => {
    const f = ctx.createBiquadFilter()
    f.type = type; f.frequency.value = frequence; f.gain.value = gain; f.Q.value = q
    return f
  }
  const compresseur = (seuil: number, taux: number, attaque: number, retour: number, genou: number) => {
    const c = ctx.createDynamicsCompressor()
    c.threshold.value = seuil; c.ratio.value = taux; c.attack.value = attaque; c.release.value = retour; c.knee.value = genou
    return c
  }
  const volume = ctx.createGain()
  volume.gain.value = 1.6   // mesuré : un son déjà fort ne baisse pas, et le limiteur qui suit évite la saturation
  const noeuds = [
    filtre('highpass', 110),
    filtre('peaking', 3000, 7, 0.8),
    compresseur(-45, 5, 0.005, 0.25, 15),
    volume,
    compresseur(-6, 20, 0.001, 0.1, 0),
  ]
  noeuds.reduce((a, b) => { a.connect(b); return b })
  return { entree: noeuds[0], sortie: noeuds[noeuds.length - 1] }
}

export interface Renfort { activer: (oui: boolean) => void; fermer: () => void }

/**
 * Prend en main le son d'un lecteur. À appeler depuis un clic ou le début de la lecture : le navigateur n'ouvre pas
 * de sortie son autrement. Une fois pris en main, le lecteur passe toujours par ici, renforcé ou non.
 */
export function renforcer(lecteur: HTMLAudioElement): Renfort {
  const ctx = new AudioContext()
  const source = ctx.createMediaElementSource(lecteur)
  const { entree, sortie } = chaineVoix(ctx)
  sortie.connect(ctx.destination)
  return {
    activer: oui => {
      source.disconnect()
      source.connect(oui ? entree : ctx.destination)
      void ctx.resume()
    },
    fermer: () => { void ctx.close() },
  }
}
