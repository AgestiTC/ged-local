/**
 * Fenetre — petite fenêtre modale (titre, ✕, Échap, clic dehors) : formulaires de l'Agenda, et les
 * fenêtres « Rendez-vous » / « Tâche » ouvertes depuis un mail (D5c / D6c). Enveloppe de `Modale`
 * depuis l'étape 9 du plan cohérence-structure (même API qu'avant).
 */
import type { ReactNode } from 'react'
import Modale from './Modale'

export default function Fenetre({ titre, onFermer, children }: { titre: string; onFermer: () => void; children: ReactNode }) {
  return <Modale titre={titre} etiquette={titre} onFermer={onFermer} z={40} largeur="md" classeFond="bg-black/30">{children}</Modale>
}
