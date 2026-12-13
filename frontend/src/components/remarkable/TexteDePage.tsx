/**
 * La transcription d'une page : on la corrige directement, elle s'enregistre seule. À monter avec une `key`
 * par page : en quittant la page, ce qui n'est pas encore enregistré part aussitôt.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, Check, Loader2, RotateCcw, Sparkles } from 'lucide-react'
import { extractApiError, suivreJob } from '../../api'
import { remarkableApi, type PageRemarkable } from '../../api/remarkable'
import { useToast } from '../common/Toast'
import { commeLaPremiere } from '../../utils/differences'
import DifferencesIA from './DifferencesIA'

const DELAI_MS = 1200

export default function TexteDePage({ noteId, page, onChange }: {
  noteId: string; page: PageRemarkable; onChange: (p: Partial<PageRemarkable>) => void
}) {
  const toast = useToast()
  const [texte, setTexte] = useState(page.texte)
  const [etat, setEtat] = useState<'ok' | 'attente' | 'echec'>('ok')
  const [ia, setIa] = useState(false)
  const [propose, setPropose] = useState<string | null>(null)
  const [seconde, setSeconde] = useState(false)   // l'autre lecture, mot à mot
  const courant = useRef(page.texte)
  const enregistre = useRef(page.texte)
  const monte = useRef(true)
  const file = useRef<Promise<unknown>>(Promise.resolve())
  const surChange = useRef(onChange)
  surChange.current = onChange

  // Un envoi à la fois, dans l'ordre : une réponse lente n'écrase jamais une saisie plus récente.
  // `force` : un choix explicite part même si le texte est identique à celui du serveur.
  const envoyer = useCallback((valeur: string | null, force = false) => {
    file.current = file.current.then(async () => {
      if (valeur !== null && !force && valeur === enregistre.current) return
      try {
        const r = await remarkableApi.corriger(noteId, page.numero, valeur)
        enregistre.current = r.texte
        if (valeur === null && monte.current) { courant.current = r.texte; setTexte(r.texte) }
        surChange.current({ texte: r.texte, corrigee: r.corrigee, texte_precedent: null })
        if (monte.current) setEtat(courant.current === enregistre.current ? 'ok' : 'attente')
      } catch (e) {
        if (monte.current) setEtat('echec')
        toast.error(extractApiError(e, "La correction n'a pas pu être enregistrée"))
      }
    })
    return file.current
  }, [noteId, page.numero, toast])

  useEffect(() => {
    if (texte === enregistre.current) return
    const m = setTimeout(() => { void envoyer(texte) }, DELAI_MS)
    return () => clearTimeout(m)
  }, [texte, envoyer])
  const envoi = useRef(envoyer)
  envoi.current = envoyer
  useEffect(() => {
    monte.current = true
    return () => { monte.current = false; void envoi.current(courant.current) }
  }, [])

  const saisir = (t: string) => { courant.current = t; setTexte(t); setEtat(t === enregistre.current ? 'ok' : 'attente') }

  const proposer = async () => {
    setIa(true)
    try {
      await envoyer(courant.current)
      const job = await suivreJob(await remarkableApi.proposerCorrection(noteId, page.numero),
        () => { if (!monte.current) throw new Error('démonté') }, 1500)
      if (job.statut === 'completed') setPropose(String(job.resultat?.propose ?? ''))
      else toast.error(job.erreur || "L'IA n'a pas pu proposer de correction")
    } catch (e) { if (monte.current) toast.error(extractApiError(e)) } finally { if (monte.current) setIa(false) }
  }

  const verifiee = async () => {
    try {
      await envoyer(courant.current)
      await remarkableApi.verifiee(noteId, page.numero)
      surChange.current({ doute: null })
      if (monte.current) setSeconde(false)
    } catch (e) { toast.error(extractApiError(e, "La page n'a pas pu être marquée comme vérifiée")) }
  }

  if (!page.lue) return <p className="text-sm text-gray-500 p-3">Cette page n'est pas encore lue par l'IA.</p>
  if (page.vide && !page.texte && !page.doute) return <p className="text-sm text-gray-500 p-3">Page vide.</p>
  const aTrancher = page.texte_precedent !== null

  return (
    <div className="flex flex-col gap-2 min-h-0">
      {aTrancher && (
        <div className="border border-amber-300 bg-amber-50 text-amber-900 rounded-lg p-3 text-xs space-y-2">
          <p>Cette page a changé sur la tablette. L'IA l'a relue ci-dessous, et ta correction d'avant est gardée : choisis laquelle conserver.</p>
          <details><summary className="cursor-pointer">Voir ma correction d'avant</summary>
            <p className="whitespace-pre-wrap mt-1 text-sm max-h-48 overflow-y-auto">{page.texte_precedent}</p></details>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="px-2 py-1 rounded border border-gray-300 bg-white"
              onClick={() => { const t = page.texte_precedent ?? ''; saisir(t); void envoyer(t, true) }}>Reprendre ma correction</button>
            <button type="button" className="px-2 py-1 rounded border border-gray-300 bg-white"
              onClick={() => void envoyer(null)}>Garder la nouvelle lecture</button>
          </div>
        </div>
      )}
      {page.doute && !aTrancher && (
        <div className="border border-amber-300 bg-amber-50 text-amber-900 rounded-lg p-3 text-xs space-y-2">
          <p className="flex items-start gap-1.5"><AlertTriangle size={14} className="shrink-0" />
            <span><strong>À vérifier.</strong> {page.doute} Compare avec le manuscrit : l'IA a pu inventer.</span></p>
          {page.texte_relu && (
            <details><summary className="cursor-pointer">Voir la seconde lecture ({page.modele_relu})</summary>
              <p className="whitespace-pre-wrap mt-1 text-sm max-h-48 overflow-y-auto">{page.texte_relu}</p></details>
          )}
          <div className="flex flex-wrap gap-2">
            <button type="button" className="px-2 py-1 rounded border border-gray-300 bg-white flex items-center gap-1"
              onClick={() => void verifiee()}><Check size={12} /> C'est vérifié</button>
            {page.texte_relu && !seconde && propose === null && (
              <button type="button" className="px-2 py-1 rounded border border-gray-300 bg-white disabled:opacity-50" disabled={ia}
                onClick={() => setSeconde(true)}>Choisir mot à mot</button>
            )}
          </div>
        </div>
      )}
      {seconde && page.texte_relu ? (
        <DifferencesIA avant={texte} propose={commeLaPremiere(page.texte_relu, texte)} seconde onFermer={() => setSeconde(false)}
          onAppliquer={t => { setSeconde(false); saisir(t); void envoyer(t) }} />
      ) : propose !== null ? (
        <DifferencesIA avant={texte} propose={propose} onFermer={() => setPropose(null)}
          onAppliquer={t => { setPropose(null); saisir(t); void envoyer(t) }} />
      ) : (
        <textarea value={texte} onChange={e => saisir(e.target.value)} onBlur={() => void envoyer(courant.current)} disabled={ia || aTrancher}
          aria-label={`Transcription de la page ${page.numero}`} spellCheck lang="fr"
          className="w-full min-h-[50vh] flex-1 border border-gray-300 rounded-lg p-3 text-sm leading-relaxed bg-white disabled:opacity-60" />
      )}
      <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500">
        <span className="flex-1" role="status">
          {etat === 'attente' ? 'Enregistrement…' : etat === 'echec' ? <span className="text-red-700">Pas enregistré</span>
            : page.corrigee ? 'Corrigée, enregistrée' : page.modele ? `Lue par ${page.modele}${page.modele_relu ? `, contrôlée par ${page.modele_relu}` : ''}` : 'Texte déjà présent, repris tel quel'}
        </span>
        {page.corrigee && propose === null && !seconde && (
          <button type="button" onClick={() => void envoyer(null)} disabled={ia} className="flex items-center gap-1 px-2 py-1 rounded border border-gray-300"
            title="Effacer ma correction et revenir au premier texte lu"><RotateCcw size={12} /> Revenir au texte lu</button>
        )}
        {propose === null && !seconde && !aTrancher && (
          <button type="button" onClick={() => void proposer()} disabled={ia || !texte.trim()}
            className="flex items-center gap-1 px-2 py-1 rounded border border-violet-300 text-violet-700 disabled:opacity-50">
            {ia ? <Loader2 size={12} className="animate-spin" /> : <Sparkles size={12} />} Proposer une correction (IA)
          </button>
        )}
      </div>
    </div>
  )
}
