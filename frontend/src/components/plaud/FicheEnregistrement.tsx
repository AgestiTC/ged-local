/**
 * Un enregistrement PLAUD : écouter, lire le résumé et la transcription, transformer une action en tâche.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, Check, CheckSquare, Eye, FileDown, FilePlus2, Loader2, RefreshCw, Sparkles, X } from 'lucide-react'
import { extractApiError } from '../../api'
import { plaudApi, type ActionPlaud, type FichePlaud } from '../../api/plaud'
import { usePolling } from '../../hooks/usePolling'
import { useIaDestinationStore } from '../../stores/iaDestinationStore'
import { useToast } from '../common/Toast'
import { duree, jour } from './format'
import LecteurSon from './LecteurSon'
import Interlocuteurs from './Interlocuteurs'
import Synthese from './Synthese'
import { nommerProse, nomsChoisis } from './locuteurs'

const bouton = 'flex items-center gap-1 text-xs px-2 py-1.5 rounded-md border border-gray-300 hover:bg-gray-50 disabled:opacity-50'
const ORIGINE = { openplaud: 'faite par OpenPlaud', plaud: 'faite par Plaud', voxtral: "faite par Voxtral, l'IA locale", geco: 'faite par IA GECO' }

export default function FicheEnregistrement({ id, version, voxtral, onFermer, onChange }: {
  id: string
  /** Change quand la liste a vu l'enregistrement évoluer : on relit. */
  version: string
  voxtral: boolean
  onFermer: () => void; onChange: () => void
}) {
  const toast = useToast()
  const destination = useIaDestinationStore(s => s.destination)   // bouton « IA LOCAL | IA GECO » de l'en-tête
  const basculeAuto = useIaDestinationStore(s => s.basculeAuto && !!s.gecoModele)
  const geco = destination === 'geco'
  const [f, setF] = useState<FichePlaud | null>(null)
  const [echec, setEchec] = useState<string | null>(null)
  const [occupe, setOccupe] = useState<string | null>(null)
  const [sonAbsent, setSonAbsent] = useState(false)
  const transcriptionRef = useRef<HTMLDivElement>(null)

  const charger = useCallback(async () => {
    try { setF(await plaudApi.detail(id)); setEchec(null) } catch (e) { setEchec(extractApiError(e, 'Enregistrement introuvable')) }
  }, [id])
  useEffect(() => { void charger() }, [charger, version])
  usePolling(charger, { intervalle: 5000, desactive: !(f?.transcription_en_cours || f?.synthese_en_cours), immediat: false })

  const agir = async (quoi: string, fn: () => Promise<unknown>) => {
    setOccupe(quoi)
    try { await fn() } catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(null) }
  }
  const remplacer = (quoi: string, fn: () => Promise<FichePlaud>) => agir(quoi, async () => { setF(await fn()); onChange() })
  const surAction = (a: ActionPlaud, fn: () => Promise<ActionPlaud>) => agir(a.id, async () => {
    const n = await fn()
    setF(x => x && { ...x, actions: x.actions.map(y => (y.id === n.id ? n : y)) })
    onChange()
  })

  if (!f) return echec ? <p className="text-sm text-red-700">{echec} <button type="button" className="underline" onClick={onFermer}>Fermer</button></p>
    : <div className="py-16 text-center text-gray-400"><Loader2 className="animate-spin mx-auto" /></div>
  const sousTitre = [jour(f.enregistre_le), duree(f.duree_ms), f.appareil].filter(Boolean).join(' · ')
  const noms = nomsChoisis(f.locuteurs)
  // Les passages et leurs numéros viennent du serveur : la synthèse et le PDF citent les mêmes.
  const lignes = f.passages.map(p => ({ qui: p.cle ? (noms[p.cle] || p.cle) : null, texte: p.texte }))
  const allerAu = (n: number) => {
    const cible = transcriptionRef.current?.querySelector<HTMLElement>(`[data-passage="${n}"]`)
    cible?.scrollIntoView({ block: 'center' }); cible?.focus()
  }

  const boutonTranscrire = (libelle: string) => !f.transcription_en_cours && (voxtral || geco) && f.presente && (<>
    <button type="button" className={bouton} disabled={!!occupe} title="Suit le bouton IA LOCAL | IA GECO de l'en-tête"
      onClick={() => void agir('transcrire', async () => { await plaudApi.transcrire(id); await charger(); onChange() })}>{libelle} {geco ? 'IA GECO' : "l'IA locale"}</button>
    {destination === 'local' && basculeAuto && (
      <p className="text-xs text-gray-600">Si PC-GAME est trop occupé, le son part sur IA GECO.</p>
    )}
  </>)

  return (
    <article className="flex flex-col gap-4 min-w-0">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={onFermer} className={`${bouton} lg:hidden`}><ArrowLeft size={13} /> Enregistrements</button>
        <div className="flex-1 min-w-[10rem]">
          <h2 className="font-semibold break-words">{f.titre}</h2>
          <p className="text-xs text-gray-500">{sousTitre}{!f.presente && ' · supprimé à la source'}</p>
        </div>
        {f.document_id && <Link to={`/ged?doc=${f.document_id}`} className={bouton}><Eye size={13} /> Voir dans la GED</Link>}
        {!f.document_id && f.publie && (
          <button type="button" className={bouton} disabled={!!occupe} title="Son document a été supprimé de la GED"
            onClick={() => void remplacer('publier', () => plaudApi.publier(id))}><FilePlus2 size={13} /> Remettre dans la GED</button>
        )}
        {(f.transcription || f.resume) && (
          <button type="button" className={bouton} disabled={!!occupe} title="La fiche de réunion en PDF : synthèse, interlocuteurs, transcription"
            onClick={() => void agir('pdf', () => plaudApi.telechargerFiche(id, f.titre))}>
            {occupe === 'pdf' ? <Loader2 size={13} className="animate-spin" /> : <FileDown size={13} />} PDF</button>
        )}
        {f.presente && (
          <button type="button" className={bouton} disabled={!!occupe} title="Relire cet enregistrement dans OpenPlaud"
            onClick={() => void remplacer('relire', () => plaudApi.relire(id))}>
            <RefreshCw size={13} className={occupe === 'relire' ? 'animate-spin' : undefined} /> Relire</button>
        )}
      </div>

      {f.erreur && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-2 break-words">{f.erreur}</p>}

      {f.presente && (sonAbsent
        ? <p className="text-xs text-amber-700">Son indisponible : OpenPlaud ne répond pas (PC-GAME éteint ?). <button type="button" className="underline" onClick={() => setSonAbsent(false)}>Réessayer</button></p>
        : <LecteurSon src={plaudApi.urlSon(id)} titre={f.titre} onAbsent={() => setSonAbsent(true)} />)}

      {f.actions.length > 0 && (
        <section>
          <h3 className="text-sm font-semibold mb-1">Actions</h3>
          <ul className="space-y-1.5">
            {f.actions.map(a => (
              <li key={a.id} className="flex flex-wrap items-center gap-2 text-sm border border-gray-200 rounded-lg p-2 bg-white">
                <span className={`flex-1 min-w-[12rem] break-words ${a.etat === 'ecartee' ? 'text-gray-400 line-through' : ''}`}>{a.texte}</span>
                {a.etat === 'proposee' && (
                  <span className="flex gap-1.5">
                    <button type="button" className={bouton} disabled={!!occupe} onClick={() => void surAction(a, () => plaudApi.creerTache(a.id))}>
                      {occupe === a.id ? <Loader2 size={13} className="animate-spin" /> : <CheckSquare size={13} />} Créer la tâche</button>
                    <button type="button" className={bouton} disabled={!!occupe} aria-label={`Écarter : ${a.texte}`}
                      onClick={() => void surAction(a, () => plaudApi.ecarter(a.id, true))}><X size={13} /> Écarter</button>
                  </span>
                )}
                {a.etat === 'creee' && <span className="flex items-center gap-1 text-xs text-emerald-700"><Check size={13} /> dans <Link to="/taches" className="underline">Tâches</Link></span>}
                {a.etat === 'ecartee' && <button type="button" className="text-xs text-gray-500 underline" disabled={!!occupe}
                  onClick={() => void surAction(a, () => plaudApi.ecarter(a.id, false))}>Reprendre</button>}
              </li>
            ))}
          </ul>
        </section>
      )}

      <Interlocuteurs locuteurs={f.locuteurs} occupe={!!occupe} onEnregistrer={noms => remplacer('nommer', () => plaudApi.nommer(id, noms))} />

      {(f.synthese || f.synthese_possible) && (
        <section>
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <h3 className="text-sm font-semibold">Synthèse</h3>
            {f.synthese_en_cours ? <span className="flex items-center gap-1 text-xs text-gray-500"><Loader2 size={12} className="animate-spin" /> en cours…</span>
              : f.synthese_possible && (
                <button type="button" className={bouton} disabled={!!occupe} title="Suit le bouton IA LOCAL | IA GECO de l'en-tête"
                  onClick={() => void agir('synthese', async () => { await plaudApi.synthetiser(id); await charger(); onChange() })}>
                  <Sparkles size={13} /> {f.synthese ? 'Refaire la synthèse' : 'Créer la synthèse'} avec {geco ? 'IA GECO' : "l'IA locale"}</button>
              )}
          </div>
          {f.synthese ? <Synthese s={f.synthese} onAller={allerAu} />
            : !f.synthese_en_cours && <p className="text-sm text-gray-600">Chiffres clés, thèmes et décisions, avec renvois à la transcription. {geco ? 'La transcription entière est envoyée à GECO.' : 'Tout reste sur le PC-GAME.'}</p>}
        </section>
      )}

      {f.resume && <section><h3 className="text-sm font-semibold mb-1">Résumé</h3><p className="text-sm whitespace-pre-wrap break-words">{nommerProse(f.resume, noms)}</p></section>}
      {f.points_cles.length > 0 && (
        <section><h3 className="text-sm font-semibold mb-1">Points clés</h3>
          <ul className="list-disc pl-5 text-sm space-y-0.5">{f.points_cles.map(p => <li key={p} className="break-words">{nommerProse(p, noms)}</li>)}</ul></section>
      )}

      <section>
        <h3 className="text-sm font-semibold mb-1">Transcription {f.origine_texte && <span className="font-normal text-xs text-gray-500">{ORIGINE[f.origine_texte]}</span>}</h3>
        {(f.transcription_en_boucle || f.transcription_a_trous) && (
          <div className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-2 mb-2 space-y-2">
            <p>{f.transcription_en_cours ? 'Nouvelle transcription en cours…'
              : !f.transcription_en_boucle
                ? "Il manque des passages : l'IA n'a pas réussi à les lire, ils sont signalés dans le texte. Refaite, la nouvelle transcription remplacera celle-ci."
              : "Transcription inutilisable en partie : l'IA s'est mise à répéter le même passage. Ce texte reste ici tant qu'une meilleure n'est pas prête."}</p>
            {boutonTranscrire('Refaire la transcription avec')}
          </div>
        )}
        {f.transcription
          ? (
            <div ref={transcriptionRef} className="text-sm bg-white border border-gray-200 rounded-lg p-3 max-h-[60vh] overflow-y-auto space-y-1.5" tabIndex={0}>
              {lignes.map((l, i) => (
                <p key={i} data-passage={i + 1} tabIndex={-1} className="break-words whitespace-pre-wrap rounded focus:bg-teal-50 focus:outline-none">
                  <span className="text-[10px] text-gray-400 mr-1.5 select-none">{i + 1}</span>
                  {l.qui && <strong className="text-teal-800">{l.qui} : </strong>}{l.texte}
                </p>
              ))}
            </div>
          )
          : (
            <div className="text-sm text-gray-600 space-y-2">
              <p>{f.transcription_en_cours ? 'Transcription en cours…'
                : f.statut === 'sans_parole' ? 'Aucune parole reconnue dans cet enregistrement.'
                  : voxtral ? "Pas encore de transcription. Sans nouvelle d'OpenPlaud, l'IA locale s'en charge au bout de 30 minutes."
                    : "Pas de transcription dans OpenPlaud, et la transcription locale (Voxtral) n'est pas réglée."}</p>
              {boutonTranscrire('Transcrire maintenant avec')}
            </div>
          )}
      </section>
    </article>
  )
}
