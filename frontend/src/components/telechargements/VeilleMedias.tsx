/**
 * Veille — les veilles de lycostorrent et leurs propositions (plan lycostorrent + SeedMover, étape 7b, D4).
 * Matothèque AFFICHE et agit à la main : vérifier maintenant, pause/reprise, envoyer UNE proposition. Aucun envoi
 * automatique. Créer ou modifier une veille se fait dans lycostorrent (bouton « Ouvrir lycostorrent »).
 * Sortent sur Internet, donc confirmés à l'écran (D3) : « Vérifier maintenant » et l'envoi d'une proposition.
 */
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ExternalLink, Loader2, Pause, Play, RefreshCw, Send } from 'lucide-react'
import { extractApiError } from '../../api'
import { mediasApi, type PropositionVeille, type Veille } from '../../api/medias'
import { formatOctets } from '../../utils/format'
import { ConfirmationSortieInternet } from '../common/ConfirmationSortieInternet'
import { BadgePlex, BoiteErreur, EnvoiClient, MentionEnvoye, NotePlex, URL_WEB, statutHttp, useChargement, useEnvois, type Envois, type ResultatEnvoi } from './EnvoiClient'

const REGLAGE = '/settings?section=set-telechargements'
const STATUTS: Record<string, string> = { active: 'Active', paused: 'En pause', matched: 'Trouvée' }

/** Adresse de la page Veille de lycostorrent : seulement si l'adresse réglée n'a ni identifiants, ni query, ni fragment. */
export function lienVeille(url: string | undefined): string | null {
  if (!url) return null
  try {
    const u = new URL(url)
    if (!URL_WEB.test(u.href) || u.username || u.password || u.search || u.hash) return null
    return new URL('/veille/', u).href
  } catch { return null }
}

export default function VeilleMedias({ envois }: { envois?: Envois } = {}) {
  const veilles = useChargement(() => mediasApi.veilles(), [])
  const reglage = useChargement(() => mediasApi.reglages(), [])
  const [aVerifier, setAVerifier] = useState<Veille | null>(null)
  const [aEnvoyer, setAEnvoyer] = useState<{ veille: Veille; proposition: PropositionVeille } | null>(null)
  const [occupee, setOccupee] = useState<number | null>(null)       // veille en cours d'action : une seule à la fois
  const [message, setMessage] = useState<{ ton: 'ok' | 'erreur'; texte: string } | null>(null)
  const local = useEnvois()
  const suivi = envois ?? local

  if (veilles.nonRegle) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 p-6 text-sm text-gray-600 text-center">
        lycostorrent n'est pas encore réglé. <Link to={REGLAGE} className="text-blue-600 underline">Indiquer son adresse et sa clé d'API</Link>.
      </div>
    )
  }
  const lien = lienVeille(reglage.donnees?.reglages?.url)

  const agir = async (v: Veille, action: () => Promise<string>) => {
    if (occupee !== null) return
    setOccupee(v.id); setMessage(null)
    try { setMessage({ ton: 'ok', texte: await action() }); veilles.recharger() }
    catch (e) {
      const st = statutHttp(e)
      setMessage({ ton: 'erreur', texte: st === 404 ? `${extractApiError(e, 'Veille introuvable.')} Recharge la liste.`
        : st === undefined || st === 504 || st === 524 ? "lycostorrent n'a pas répondu à temps : la vérification se poursuit peut-être chez lui, regarde la veille dans quelques minutes."
        : extractApiError(e, 'Action impossible') })
      if (st === 404) veilles.recharger()
    } finally { setOccupee(null) }
  }
  const verifier = (v: Veille) => {
    setAVerifier(null)
    void agir(v, async () => {
      const r = await mediasApi.verifierVeille(v.id)
      return r.occupe ? `« ${v.titre} » : une vérification est déjà en cours chez lycostorrent.`
        : r.trouve ? `« ${v.titre} » : une nouvelle proposition a été trouvée.` : `« ${v.titre} » : rien de nouveau.`
    })
  }
  const basculer = (v: Veille) => void agir(v, async () => {
    const r = v.statut === 'paused' ? await mediasApi.reprendreVeille(v.id) : await mediasApi.pauseVeille(v.id)
    return `« ${v.titre} » : ${STATUTS[r.statut]?.toLowerCase() ?? r.statut}.`
  })
  const envoyer = (clientId: string, categorie: string): Promise<ResultatEnvoi> => {
    if (!aEnvoyer) return Promise.resolve({ statut: 'ok' })
    const { proposition: p } = aEnvoyer
    return suivi.envoyer(`proposition:${p.id}`,
      () => mediasApi.envoyerProposition(p.id, { client_id: clientId, ...(categorie ? { categorie } : {}) }),
      () => { setAEnvoyer(null); veilles.recharger() },                              // la liste dit « envoyée » côté lycostorrent aussi
      e => { if (statutHttp(e) === 409) veilles.recharger() })                       // « déjà envoyée » : la liste se met à jour
  }
  const liste = veilles.donnees?.veilles ?? []

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-sm text-gray-500 flex-1 basis-64">Les veilles surveillent les sorties chez lycostorrent. Ici, tu les vérifies, les mets en pause et envoies une proposition au client torrent ; rien ne part tout seul.</p>
        {lien
          ? <a href={lien} target="_blank" rel="noopener noreferrer"
              className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg border border-gray-300 hover:bg-gray-50"><ExternalLink size={14} /> Ouvrir lycostorrent</a>
          : <span className="text-xs text-gray-400">Adresse de lycostorrent inconnue</span>}
      </div>
      {veilles.erreur && <BoiteErreur message={veilles.erreur} onReessayer={veilles.recharger} />}
      {message && <div role={message.ton === 'erreur' ? 'alert' : 'status'}
        className={message.ton === 'erreur' ? 'text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3 break-words' : 'text-sm text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-lg p-3 break-words'}>{message.texte}</div>}
      {veilles.enCours && !veilles.erreur && !veilles.donnees && <p role="status" className="flex items-center gap-2 text-sm text-gray-600"><Loader2 size={14} className="animate-spin" /> Lecture des veilles…</p>}
      {veilles.donnees && (
        <section className="flex flex-col gap-3">
          <NotePlex plex={veilles.donnees.plex} />
          {liste.length === 0 && <p className="text-sm text-gray-600 bg-white rounded-xl border border-gray-200 p-4">Aucune veille. Crée-en une dans lycostorrent (bouton « Ouvrir lycostorrent »).</p>}
          {liste.map(v => (
            <article key={v.id} className="bg-white rounded-xl border border-gray-200 p-3 sm:p-4" aria-label={`Veille ${v.titre}`}>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-sm font-semibold text-gray-800 break-words flex-1 basis-48">{v.titre}{v.annee ? ` (${v.annee})` : ''}</h2>
                <span className="text-[11px] px-1.5 py-0.5 rounded font-medium bg-gray-100 text-gray-700">{STATUTS[v.statut] ?? v.statut}{v.continue ? ' · continue' : ''}</span>
                <button type="button" disabled={occupee !== null} onClick={() => setAVerifier(v)} aria-label={`Vérifier « ${v.titre} » maintenant`}
                  className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-blue-200 text-blue-700 hover:bg-blue-50 disabled:opacity-40">
                  {occupee === v.id ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />} Vérifier maintenant</button>
                <button type="button" disabled={occupee !== null} onClick={() => basculer(v)}
                  aria-label={v.statut === 'paused' ? `Reprendre « ${v.titre} »` : `Mettre « ${v.titre} » en pause`}
                  className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-300 hover:bg-gray-50 disabled:opacity-40">
                  {v.statut === 'paused' ? <><Play size={12} /> Reprendre</> : <><Pause size={12} /> Pause</>}</button>
              </div>
              {v.derniere_verification && <p className="text-xs text-gray-400 mt-0.5">Dernière vérification : {v.derniere_verification}</p>}
              {v.propositions.length === 0
                ? <p className="text-xs text-gray-500 mt-2">Aucune proposition pour l'instant.</p>
                : <ul className="mt-2">
                    {v.propositions.map(p => {
                      const cle = `proposition:${p.id}`
                      const client = suivi.envoyes.get(cle)
                      return (
                        <li key={p.id} className="py-2 border-t border-gray-100 flex flex-wrap items-start gap-x-3 gap-y-1">
                          <div className="min-w-0 flex-1 basis-64">
                            <div className="text-sm text-gray-800 break-words">{p.titre}</div>
                            <div className="text-xs text-gray-500">{p.indexeur}{p.date && <> · {p.date}</>}</div>
                          </div>
                          {p.deja_possede === true && <BadgePlex type={p.possede_type} />}
                          <span className="text-xs text-gray-600 whitespace-nowrap">{formatOctets(p.taille)}</span>
                          <span className="text-xs text-gray-600 whitespace-nowrap">{p.sources} source{p.sources > 1 ? 's' : ''}</span>
                          {p.info_url && URL_WEB.test(p.info_url) && <a href={p.info_url} target="_blank" rel="noopener noreferrer"
                            className="flex items-center gap-1 text-xs text-blue-600 hover:underline"><ExternalLink size={12} /> Voir</a>}
                          {client !== undefined
                            ? <MentionEnvoye client={client} focaliser={cle === suivi.dernier} />
                            : p.envoyee
                              ? <span className="text-xs text-gray-500 whitespace-nowrap">Déjà envoyée</span>
                              : <button type="button" onClick={() => setAEnvoyer({ veille: v, proposition: p })} aria-label={`Envoyer « ${p.titre} » à un client torrent`}
                                  className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-blue-200 text-blue-700 hover:bg-blue-50">
                                  <Send size={12} /> Envoyer</button>}
                        </li>)
                    })}
                  </ul>}
            </article>))}
        </section>)}
      {aEnvoyer && <EnvoiClient titre={aEnvoyer.proposition.titre} enCours={suivi.enCours} onFermer={() => setAEnvoyer(null)} onEnvoyer={envoyer} />}
      {aVerifier && (
        <ConfirmationSortieInternet titre={`Vérifier « ${aVerifier.titre} » maintenant`}
          message={<p>lycostorrent va interroger ses trackers sur Internet pour cette veille ; la réponse peut prendre une minute. Rien n'est envoyé au client torrent : une trouvaille devient une proposition que tu valides toi-même.</p>}
          onAnnuler={() => setAVerifier(null)} onConfirmer={() => verifier(aVerifier)} />)}
    </div>
  )
}
