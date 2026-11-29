/**
 * MesModelesMail — Mes mails › « Modèles » (plan mails, étape 16, 29/11/2026).
 *
 * Dans « Mes mails » et pas dans Paramètres : Paramètres est réservé aux administrateurs, or chacun a ses
 * modèles.
 *
 * Les modèles proposés dans la fenêtre de rédaction (« Insérer un modèle… »). Personnels. Les modèles par
 * défaut se retouchent ; ↺ « Revenir au défaut » rend leur texte d'origine. Les modèles à soi se créent et
 * se suppriment. Marqueurs `[[PRENOM]]`… remplis à l'insertion ; un marqueur inconnu est refusé.
 */
import { useEffect, useState } from 'react'
import { FileText, Loader2, Plus, RotateCcw, Trash2, X } from 'lucide-react'
import { extractApiError, mailApi, type MailModele, type MailModeles } from '../../api'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'

type Brouillon = { id: string | null; nom: string; objet: string; texte: string }

const NOUVEAU: Brouillon = { id: null, nom: '', objet: '', texte: '' }

export default function MesModelesMail({ onFermer }: { onFermer: () => void }) {
  const toast = useToast()
  const [donnees, setDonnees] = useState<MailModeles | null>(null)
  const [indisponible, setIndisponible] = useState<string | null>(null)
  const [edition, setEdition] = useState<Brouillon | null>(null)
  const [enCours, setEnCours] = useState(false)

  useEffect(() => {
    mailApi.modeles().then(setDonnees).catch(e => setIndisponible(extractApiError(e, 'Modèles indisponibles')))
  }, [])

  // Échap ferme, sauf pendant un enregistrement.
  useEffect(() => {
    const touche = (e: KeyboardEvent) => { if (e.key === 'Escape' && !enCours) onFermer() }
    window.addEventListener('keydown', touche)
    return () => window.removeEventListener('keydown', touche)
  }, [enCours, onFermer])

  const ouvrir = (m: MailModele) => setEdition({ id: m.id, nom: m.nom, objet: m.objet, texte: m.texte })

  const enregistrer = async () => {
    if (!edition) return
    setEnCours(true)
    try {
      const corps = { nom: edition.nom, objet: edition.objet, texte: edition.texte }
      setDonnees(edition.id ? await mailApi.modifierModele(edition.id, corps) : await mailApi.creerModele(corps))
      toast.success('Modèle enregistré')
      setEdition(null)
    } catch (e) {
      toast.error(extractApiError(e, 'Modèle non enregistré'))
    } finally {
      setEnCours(false)
    }
  }

  const retirer = async (m: MailModele) => {
    const question = m.a_moi ? `Supprimer le modèle « ${m.nom} » ?`
      : `Revenir au texte par défaut de « ${m.nom} » ?\nVotre version sera perdue.`
    if (!await confirmerTexte(question, m.a_moi ? 'Supprimer' : 'Revenir au défaut')) return
    try {
      setDonnees(await mailApi.supprimerModele(m.id))
      if (edition?.id === m.id) setEdition(null)
      toast.success(m.a_moi ? 'Modèle supprimé' : 'Modèle revenu au défaut')
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }

  const champ = 'border border-gray-200 rounded-md px-2 py-1.5 text-sm'
  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4"
      onMouseDown={e => { if (e.target === e.currentTarget && !enCours) onFermer() }}>
      <div role="dialog" aria-modal="true" aria-label="Mes modèles de mail"
        className="w-full max-w-2xl max-h-[92vh] overflow-y-auto bg-white rounded-lg shadow-xl p-4 flex flex-col text-sm">
      <h2 className="text-lg font-semibold text-teal-700 flex items-center gap-2">
        <FileText size={18} /> Mes modèles de mail
        <button type="button" onClick={onFermer} aria-label="Fermer" className="ml-auto p-1 text-gray-400 hover:text-gray-700">
          <X size={16} />
        </button>
      </h2>
      {indisponible && <p className="text-xs text-gray-500 mt-2">{indisponible}</p>}
      {!donnees && !indisponible && (
        <p className="text-xs text-gray-400 mt-2 flex items-center gap-1"><Loader2 size={12} className="animate-spin" /> Modèles…</p>
      )}
      {donnees && <>
      <p className="text-xs text-gray-500 mt-1">
        Proposés dans la fenêtre de rédaction (« Insérer un modèle… »). Vos modèles et vos retouches ne sont visibles que
        par vous. Marqueurs remplis à l'insertion :{' '}
        {donnees.marqueurs.map((x, i) => (
          <span key={x.cle}>{i > 0 && ', '}<code className="text-[11px] bg-gray-100 rounded px-1">[[{x.cle}]]</code> {x.libelle}</span>
        ))}.
      </p>

      <ul className="mt-3 flex flex-col gap-1" aria-label="Mes modèles de mail">
        {donnees.modeles.map(m => (
          <li key={m.id} className="flex items-center gap-2 text-sm">
            <button type="button" onClick={() => ouvrir(m)} className="text-left text-teal-700 hover:underline">{m.nom}</button>
            <span className="text-[11px] text-gray-400">
              {m.a_moi ? 'à vous' : m.modifie ? 'par défaut, retouché' : 'par défaut'}
            </span>
            {(m.a_moi || m.modifie) && (
              <button type="button" onClick={() => void retirer(m)}
                title={m.a_moi ? 'Supprimer ce modèle' : 'Revenir au texte par défaut'}
                aria-label={m.a_moi ? `Supprimer ${m.nom}` : `Revenir au défaut : ${m.nom}`}
                className="p-1 text-gray-400 hover:text-red-600">
                {m.a_moi ? <Trash2 size={13} /> : <RotateCcw size={13} />}
              </button>
            )}
          </li>
        ))}
      </ul>

      {!edition && (
        <button type="button" onClick={() => setEdition({ ...NOUVEAU })}
          className="mt-2 flex items-center gap-1 text-xs px-3 py-1.5 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50">
          <Plus size={12} /> Nouveau modèle
        </button>
      )}

      {edition && (
        <div className="mt-3 flex flex-col gap-2 border border-gray-200 rounded-md p-3 bg-gray-50">
          <input value={edition.nom} onChange={e => setEdition({ ...edition, nom: e.target.value })} maxLength={100}
            aria-label="Nom du modèle" placeholder="Nom du modèle" className={champ} />
          <input value={edition.objet} onChange={e => setEdition({ ...edition, objet: e.target.value })} maxLength={300}
            aria-label="Objet du modèle" placeholder="Objet (facultatif, utilisé pour un nouveau mail)" className={champ} />
          <textarea value={edition.texte} onChange={e => setEdition({ ...edition, texte: e.target.value })} rows={7}
            aria-label="Texte du modèle" placeholder="Bonjour [[EXPEDITEUR]],…" className={`${champ} resize-y`} />
          <p className="text-[11px] text-gray-500">La signature de la boîte est ajoutée sous le mail : inutile de la mettre ici.</p>
          <div className="flex gap-2">
            <button type="button" onClick={() => void enregistrer()}
              disabled={enCours || !edition.nom.trim() || !edition.texte.trim()}
              className="text-xs px-3 py-1.5 rounded-md bg-teal-600 text-white hover:bg-teal-700 disabled:opacity-50">
              {enCours ? 'Enregistrement…' : 'Enregistrer le modèle'}
            </button>
            <button type="button" onClick={() => setEdition(null)} disabled={enCours}
              className="text-xs px-3 py-1.5 rounded-md border border-gray-300 text-gray-700 hover:bg-white">
              Annuler
            </button>
          </div>
        </div>
      )}
      </>}
      </div>
    </div>
  )
}
