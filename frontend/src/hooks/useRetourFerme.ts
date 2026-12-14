/**
 * useRetourFerme — sur téléphone, le geste « retour » ferme ce qui est ouvert (fenêtre, mail, fiche, menu)
 * au lieu de quitter la page.
 *
 * Chaque élément ouvert ajoute UNE entrée d'historique à la même adresse ; « retour » la retire, et on ferme
 * le dernier ouvert. Fermé autrement (flèche, croix, enregistrement), son entrée est retirée à son tour, pour
 * que le « retour » suivant ne reste pas sans effet.
 *
 * L'ajustement est différé et compare « ce qui est ouvert » à « ce que porte l'entrée courante » : une fenêtre
 * remplacée par une autre dans le même geste, ou le double montage de React, ne dérèglent donc rien.
 * `idx`, la clé de react-router, est recopiée : pour lui, l'adresse n'a pas bougé.
 */
import { useEffect, useRef } from 'react'

const ouverts: { fermer: () => void }[] = []
let reculEnCours = false
let prevu: ReturnType<typeof setTimeout> | undefined
let branche = false

const portes = (): number => (window.history.state as { volets?: number } | null)?.volets ?? 0

function ajuster() {
  if (reculEnCours) return                       // le popstate à venir rappellera
  let n = portes()
  while (n < ouverts.length) window.history.pushState({ ...window.history.state, volets: ++n }, '')
  if (n > ouverts.length) { reculEnCours = true; window.history.go(ouverts.length - n) }
}
function prevoir(delai = 30) { clearTimeout(prevu); prevu = setTimeout(ajuster, delai) }

function brancher() {
  if (branche) return
  branche = true
  window.addEventListener('popstate', () => {
    const recul = reculEnCours
    reculEnCours = false
    if (!recul) ouverts.slice(portes()).reverse().forEach(o => o.fermer())
    // Fermeture refusée (envoi en cours) : l'entrée est remise. Délai large : sur un téléphone lent, l'écran
    // peut tarder à se redessiner, et l'élément qui se ferme passerait pour encore ouvert.
    prevoir(recul ? 30 : 400)
  })
}

const petitEcran = (max: number) => {
  try { return window.matchMedia(`(max-width: ${max}px)`).matches } catch { return false }
}

/** `largeurMax` : au-delà, « retour » garde son effet habituel (sur ordinateur, rien ne couvre la page). */
export function useRetourFerme(ouvert: boolean, fermer: () => void, largeurMax = 1023) {
  const courant = useRef(fermer)
  courant.current = fermer
  useEffect(() => {
    if (!ouvert || !petitEcran(largeurMax)) return
    brancher()
    const moi = { fermer: () => courant.current() }
    ouverts.push(moi)
    prevoir()
    return () => { ouverts.splice(ouverts.indexOf(moi), 1); prevoir() }
  }, [ouvert, largeurMax])
}
