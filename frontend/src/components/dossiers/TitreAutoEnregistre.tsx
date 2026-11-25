/**
 * Nom d'un dossier modifiable, ENREGISTRÉ TOUT SEUL (26/11/2026).
 *
 * Plus de bouton « valider » : le nom part 0,8 s après la dernière frappe, et au plus tard quand on
 * quitte le champ (clic ailleurs ou Entrée). Échap annule : l'ancien nom est remis, en base aussi s'il
 * avait déjà été enregistré. Un échec (serveur qui redémarre, réseau…) laisse le champ OUVERT avec la
 * raison, pour réessayer : rien n'est perdu en silence. Le slug, donc l'adresse, ne change jamais.
 */
import { useEffect, useRef, useState } from 'react'
import { Check, X } from 'lucide-react'
import { clsx } from 'clsx'
import LoadingSpinner from '../common/LoadingSpinner'
import { motifEchecEnregistrement, titreARenommer, TITRE_MAX } from '../../utils/dossierSections'

export const DELAI_AUTO_MS = 800

type Etat = 'saisie' | 'enregistrement' | 'enregistre' | 'echec'

export default function TitreAutoEnregistre({ initial, enregistrer, onFermer, grand = false }: {
  initial: string
  enregistrer: (titre: string) => Promise<void>
  onFermer: () => void
  grand?: boolean
}) {
  const [valeur, setValeur] = useState(initial)
  const [etat, setEtat] = useState<Etat>('saisie')
  const [erreur, setErreur] = useState<string | null>(null)
  const dernier = useRef(initial)          // dernier nom ENREGISTRÉ
  const minuterie = useRef<ReturnType<typeof setTimeout> | null>(null)
  const enCours = useRef<Promise<boolean> | null>(null)

  const annulerMinuterie = () => { if (minuterie.current) { clearTimeout(minuterie.current); minuterie.current = null } }
  useEffect(() => annulerMinuterie, [])

  /** Enregistre si besoin. Rend true si le nom affiché est enregistré (ou n'avait rien à enregistrer). */
  const sauver = async (texte: string): Promise<boolean> => {
    annulerMinuterie()
    if (enCours.current) await enCours.current
    if (!texte.trim()) { setEtat('echec'); setErreur('Le nom ne peut pas être vide.'); return false }
    const titre = titreARenommer(texte, dernier.current)
    if (titre === null) return true                      // inchangé
    setEtat('enregistrement'); setErreur(null)
    const tache = enregistrer(titre).then(
      () => { dernier.current = titre; setEtat('enregistre'); return true },
      (e: unknown) => { setEtat('echec'); setErreur(motifEchecEnregistrement(e)); return false },
    )
    enCours.current = tache
    try { return await tache } finally { enCours.current = null }
  }

  const changer = (texte: string) => {
    setValeur(texte)
    setEtat('saisie')
    annulerMinuterie()
    if (texte.trim()) minuterie.current = setTimeout(() => { void sauver(texte) }, DELAI_AUTO_MS)
  }

  const terminer = async () => { if (await sauver(valeur)) onFermer() }

  const annuler = async () => {
    annulerMinuterie()
    if (enCours.current) await enCours.current
    if (dernier.current !== initial) {
      try { await enregistrer(initial); dernier.current = initial } catch (e) {
        setEtat('echec'); setErreur(motifEchecEnregistrement(e)); return
      }
    }
    onFermer()
  }

  return (
    <div className="space-y-1">
      <div className="flex items-center gap-1.5">
        <input autoFocus value={valeur} maxLength={TITRE_MAX}
          onChange={e => changer(e.target.value)}
          onBlur={() => { void terminer() }}
          onKeyDown={e => {
            if (e.key === 'Enter') { e.preventDefault(); void terminer() }
            if (e.key === 'Escape') { e.preventDefault(); void annuler() }
          }}
          aria-label="Nom du dossier (enregistré automatiquement)"
          className={clsx('flex-1 min-w-0 border rounded-md px-2 py-1 focus:outline-none focus:ring-2',
            etat === 'echec' ? 'border-red-300 focus:ring-red-200' : 'border-blue-300 focus:ring-blue-200',
            grand ? 'text-xl font-semibold text-gray-900' : 'text-sm')} />
        {/* mousedown empêché : sinon le champ perd le focus, enregistre et se ferme avant le clic. */}
        <button type="button" onMouseDown={e => e.preventDefault()} onClick={() => { void annuler() }}
          title="Annuler (Échap) : remet l'ancien nom" aria-label="Annuler le renommage"
          className="p-1.5 rounded-md text-gray-500 hover:bg-gray-100"><X size={14} /></button>
      </div>
      <div role="status" aria-live="polite" className={clsx('text-[11px] flex items-center gap-1',
        etat === 'echec' ? 'text-red-600' : 'text-gray-400')}>
        {etat === 'enregistrement' && <><LoadingSpinner size={11} /> Enregistrement…</>}
        {etat === 'enregistre' && <><Check size={11} className="text-green-600" /> Enregistré</>}
        {etat === 'echec' && erreur}
        {etat === 'saisie' && 'Enregistré automatiquement · Échap pour annuler'}
      </div>
    </div>
  )
}
