/**
 * Fenetre — petite fenêtre modale (titre, ✕, Échap, clic dehors) : formulaires de l'Agenda, et les
 * fenêtres « Rendez-vous » / « Tâche » ouvertes depuis un mail (D5c / D6c). Sortie d'AgendaPage le 03/12/2026.
 */
import { useEffect, type ReactNode } from 'react'
import { X } from 'lucide-react'

export default function Fenetre({ titre, onFermer, children }: { titre: string; onFermer: () => void; children: ReactNode }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') onFermer() }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onFermer])
  return (
    <div className="fixed inset-0 z-40 bg-black/30 flex items-center justify-center p-4" onClick={onFermer}>
      <div role="dialog" aria-modal="true" aria-label={titre} onClick={e => e.stopPropagation()}
        className="bg-white rounded-lg shadow-xl w-full max-w-md max-h-[90vh] overflow-y-auto">
        <div className="flex items-center gap-2 px-4 py-3 border-b border-gray-100">
          <h2 className="text-base font-semibold text-gray-900 break-words flex-1">{titre}</h2>
          <button type="button" onClick={onFermer} aria-label="Fermer" className="text-gray-400 hover:text-gray-600"><X size={16} /></button>
        </div>
        <div className="p-4">{children}</div>
      </div>
    </div>
  )
}
