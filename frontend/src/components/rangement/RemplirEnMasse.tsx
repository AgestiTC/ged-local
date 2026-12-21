/**
 * Rangement › Plan — « Remplir en masse… » (docs/plan-metadonnees-en-masse.md, étape 4) : donner une date, un lieu,
 * un évènement, des étiquettes ou des personnes à tout un dossier. Rien ne s'écrit sans être passé par l'aperçu.
 */
import { useRef, useState } from 'react'
import { Loader2, PenLine } from 'lucide-react'
import { extractApiError } from '../../api'
import {
  infosApi, type ApercuRemplissage, type ChampRempli, type DemandeRemplissage, type GroupeVise, type NiveauRemplissage,
} from '../../api/infosFichiers'
import Modale from '../common/Modale'
import { dateSaisie, etatLisible, LIBELLES, liste, nombre as n, valeurLisible } from './infosTexte'

const NIVEAUX: [NiveauRemplissage, string][] = [
  ['vides', 'Seulement ce qui est vide'],
  ['propositions', 'Aussi ce qui est proposé ou à vérifier'],
  ['tout', 'Tout, même ce qui est déjà connu'],
]
const ETAPES: [string, string][] = [
  ['vides', 'vide(s) rempli(s)'], ['propositions', 'proposition(s) remplacée(s)'], ['connues', 'valeur(s) connue(s) remplacée(s)'],
  ['saisies', 'saisie(s) à la main remplacée(s)'], ['ajouts', 'fichier(s) complété(s)'], ['gardees', 'gardée(s)'],
  ['identiques', 'déjà bonne(s)'],
]
const champ = 'w-full border border-gray-300 rounded px-2 py-1.5 text-sm'
const lien = 'text-xs text-blue-700 underline disabled:opacity-50'

const VIDE = { date: '', lieu: '', pays: '', evenement: '', tags: '', personnes: '' }
type Formulaire = typeof VIDE

/** « 120 vide(s) rempli(s), 4 gardée(s) ». */
export function phraseCompte(compte: Record<string, number>): string {
  return ETAPES.filter(([k]) => compte[k]).map(([k, texte]) => `${n(compte[k])} ${texte}`).join(', ') || 'rien à changer'
}

export default function RemplirEnMasse({ emplacementId, dossier, groupe, photos, documents, onFermer, onFait }: {
  emplacementId: number
  dossier: string
  /** Une ligne de « Voir » : seulement ses fichiers. */
  groupe?: GroupeVise
  photos: number
  documents: number
  onFermer: () => void
  onFait: (message: string) => void
}) {
  const [f, setF] = useState<Formulaire>({ ...VIDE, evenement: groupe?.champ === 'evenement' ? groupe.valeur ?? '' : '' })
  const [nature, setNature] = useState<'tout' | 'photos' | 'documents'>(photos === 0 ? 'documents' : documents === 0 ? 'photos' : 'tout')
  const [niveau, setNiveau] = useState<NiveauRemplissage>(groupe ? 'propositions' : 'vides')
  const [saisiesAussi, setSaisiesAussi] = useState(false)
  const [apercu, setApercu] = useState<ApercuRemplissage | null>(null)
  // « Tout décocher » : on ne garde que les cochés ; sinon, tout sauf les décochés.
  const [choix, setChoix] = useState<{ seulement: boolean; ids: Set<string> }>({ seulement: false, ids: new Set() })
  const [erreur, setErreur] = useState<string | null>(null)
  const [occupe, setOccupe] = useState<'apercu' | 'remplir' | null>(null)
  // Un aperçu demandé avant une modification ne doit pas revenir après elle.
  const demandeEnCours = useRef(0)

  /** Toute modification périme l'aperçu. */
  const change = (fn: () => void) => {
    fn(); demandeEnCours.current++
    setApercu(null); setErreur(null); setChoix({ seulement: false, ids: new Set() })
  }
  const saisir = (c: keyof Formulaire) => (e: React.ChangeEvent<HTMLInputElement>) => {
    const v = e.target.value
    change(() => setF(x => ({ ...x, [c]: v })))
  }

  const demande = (): DemandeRemplissage | null => {
    const date = f.date.trim() ? dateSaisie(f.date) : ''
    if (date === null) { setErreur('Date illisible : écris 2019, 07/2019 ou 14/07/2019.'); return null }
    return {
      nature: groupe ? 'tout' : nature, groupe, niveau, saisies_aussi: niveau === 'tout' && saisiesAussi,
      date, lieu: f.lieu.trim(), pays: f.pays.trim(), evenement: f.evenement.trim(), tags: liste(f.tags), personnes: liste(f.personnes),
    }
  }
  const executer = async (quoi: 'apercu' | 'remplir', fn: (d: DemandeRemplissage) => Promise<void>) => {
    const d = demande()
    if (!d) return
    setOccupe(quoi); setErreur(null)
    try { await fn(d) } catch (err) { setErreur(extractApiError(err, 'Action impossible')) } finally { setOccupe(null) }
  }
  const voir = () => executer('apercu', async d => {
    const moi = ++demandeEnCours.current
    const r = await infosApi.apercuRemplissage(emplacementId, dossier, d)
    if (moi === demandeEnCours.current) setApercu(r)
  })
  const remplir = () => executer('remplir', async d => {
    const ids = [...choix.ids]
    const r = await infosApi.remplir(emplacementId, dossier, { ...d, ...(choix.seulement ? { seulement: ids } : { exclure: ids }) })
    onFait(`${n(r.fichiers)} fichier(s) rempli(s).`)
  })

  const coche = (id: string) => choix.ids.has(id) === choix.seulement
  const basculer = (id: string) => setChoix(c => {
    const ids = new Set(c.ids)
    if (!ids.delete(id)) ids.add(id)
    return { ...c, ids }
  })
  const aFaire = !apercu ? 0 : choix.seulement ? choix.ids.size : apercu.changes - choix.ids.size
  const vide = !Object.entries(f).some(([k, v]) => k !== 'pays' && v.trim())
  const ou = groupe ? groupe.dossier || '(racine)' : dossier || "tout l'emplacement"

  return (
    <Modale titre={groupe ? 'Corriger ces fichiers' : 'Remplir en masse'} icone={<PenLine size={16} className="text-gray-500 shrink-0" />}
      largeur="3xl" onFermer={onFermer} occupe={occupe === 'remplir'}
      actions={<>
        <button type="button" onClick={onFermer} disabled={occupe === 'remplir'} className="text-sm px-3 py-1.5 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50">Fermer</button>
        {apercu && <button type="button" onClick={() => void remplir()} disabled={!!occupe || aFaire === 0}
          className="flex items-center gap-1 text-sm px-3 py-1.5 bg-green-600 text-white rounded hover:bg-green-700 disabled:opacity-50">
          {occupe === 'remplir' && <Loader2 size={14} className="animate-spin" />} Remplir {n(aFaire)} fichier(s)</button>}
      </>}>
      <form className="space-y-3" onSubmit={e => { e.preventDefault(); if (!vide && !occupe) void voir() }}>
        <p className="text-sm text-gray-600 [overflow-wrap:anywhere]">
          Dans <strong>« {ou} »</strong>{groupe ? ', seulement les fichiers de cette ligne' : ', sous-dossiers compris'}.
          Laisse vide ce que tu ne veux pas toucher. Tes fichiers ne sont pas modifiés.</p>

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-xs text-gray-600">Date ou année
            <input value={f.date} onChange={saisir('date')} maxLength={10} placeholder="2019, 07/2019 ou 14/07/2019" className={champ} /></label>
          <label className="text-xs text-gray-600">Évènement
            <input value={f.evenement} onChange={saisir('evenement')} maxLength={200} placeholder="Vacances en Bretagne" className={champ} /></label>
          <label className="text-xs text-gray-600">Commune
            <input value={f.lieu} onChange={saisir('lieu')} maxLength={120} placeholder="Quiberon" className={champ} /></label>
          <label className="text-xs text-gray-600">Pays
            <input value={f.pays} onChange={saisir('pays')} maxLength={80} placeholder="France" className={champ} /></label>
          <label className="text-xs text-gray-600">Étiquettes à ajouter, séparées par des virgules
            <input value={f.tags} onChange={saisir('tags')} placeholder="mer, vélo" className={champ} /></label>
          <label className="text-xs text-gray-600">Personnes à ajouter, séparées par des virgules
            <input value={f.personnes} onChange={saisir('personnes')} placeholder="Alice, Bob" className={champ} /></label>
        </div>

        {!groupe && <div className="grid gap-3 sm:grid-cols-2">
          {photos > 0 && documents > 0 && (
            <label className="text-xs text-gray-600">Quels fichiers
              <select value={nature} onChange={e => { const v = e.target.value as typeof nature; change(() => setNature(v)) }} className={champ}>
                <option value="tout">Photos et documents</option><option value="photos">Photos seulement</option>
                <option value="documents">Documents seulement</option></select></label>)}
          <label className="text-xs text-gray-600">Date, lieu et évènement : que remplacer
            <select value={niveau} onChange={e => { const v = e.target.value as NiveauRemplissage; change(() => setNiveau(v)) }} className={champ}>
              {NIVEAUX.map(([v, texte]) => <option key={v} value={v}>{texte}</option>)}</select></label>
          {niveau === 'tout' && <label className="flex items-center gap-2 text-sm text-gray-700 sm:col-span-2">
            <input type="checkbox" checked={saisiesAussi} onChange={e => { const v = e.target.checked; change(() => setSaisiesAussi(v)) }} />
            Remplacer aussi ce qui a été saisi à la main</label>}
        </div>}
        {(f.tags.trim() || f.personnes.trim()) && <p className="text-xs text-gray-500">
          Étiquettes et personnes s'ajoutent à celles qui existent. L'IA ne les changera plus sur ces fichiers.</p>}

        <button type="submit" disabled={vide || !!occupe}
          className="flex items-center gap-1 text-sm px-3 py-1.5 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50">
          {occupe === 'apercu' && <Loader2 size={14} className="animate-spin" />} Voir l'aperçu</button>
        {erreur && <p role="alert" className="text-sm text-red-700">{erreur}</p>}
      </form>

      {apercu && (
        <section aria-label="Aperçu" className="mt-4 border-t border-gray-200 pt-3 space-y-2">
          <p className="text-sm text-gray-700"><strong>{n(apercu.changes)}</strong> fichier(s) à changer sur {n(apercu.fichiers)}.</p>
          <ul className="text-xs text-gray-600">
            {(Object.entries(apercu.champs) as [ChampRempli, Record<string, number>][]).map(([c, compte]) =>
              <li key={c}><strong>{LIBELLES[c]}</strong> : {phraseCompte(compte)}.</li>)}</ul>
          {apercu.photos_non_lues > 0 && <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded p-2">
            {n(apercu.photos_non_lues)} photo(s) n'ont pas encore été lues. Si tu les dates maintenant, la date écrite par
            l'appareil ne sera plus retenue. Mieux vaut attendre la fin de la lecture, sauf si tu es sûr de la date.</p>}
          {apercu.photos_avec_position > 0 && <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded p-2">
            {n(apercu.photos_avec_position)} photo(s) portent une position GPS : leur commune sera bientôt trouvée toute seule.
            Un lieu saisi maintenant passera devant.</p>}
          {apercu.lignes.length > 0 && <>
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" className={lien} onClick={() => setChoix({ seulement: false, ids: new Set() })}>Tout cocher</button>
              <button type="button" className={lien} onClick={() => setChoix({ seulement: true, ids: new Set() })}>Tout décocher</button>
              {apercu.changes > apercu.lignes.length && <span className="text-xs text-gray-500">
                {choix.seulement ? `Seuls les fichiers cochés parmi ces ${n(apercu.lignes.length)} seront remplis.`
                  : `Les ${n(apercu.lignes.length)} premiers sont montrés ; les autres seront remplis aussi.`}</span>}
            </div>
            <ul className="space-y-1 max-h-72 overflow-auto">
              {apercu.lignes.map(l => (
                <li key={l.id}>
                  <label className="flex items-start gap-2 text-xs border border-gray-100 rounded px-2 py-1 hover:bg-gray-50">
                    <input type="checkbox" className="mt-0.5" checked={coche(l.id)} onChange={() => basculer(l.id)} aria-label={`Remplir ${l.nom}`} />
                    <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">
                      <span className="font-mono" title={l.dossier}>{l.nom}</span>
                      {(Object.entries(l.changements) as [ChampRempli, NonNullable<typeof l.changements.date>][]).map(([c, x]) => {
                        const etat = etatLisible(x.avant)
                        return <span key={c} className="block text-gray-600">{LIBELLES[c]} : {valeurLisible(c, x.avant)}{etat && ` (${etat})`} →{' '}
                          <strong className="text-blue-700">{valeurLisible(c, x.apres)}</strong></span>
                      })}
                    </span>
                  </label>
                </li>))}
            </ul></>}
        </section>)}
    </Modale>
  )
}
