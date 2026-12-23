/**
 * Découvrir — la grille de films ou de séries de lycostorrent (TMDB, mise en cache chez lui), la fiche d'un titre et ses
 * torrents (plan lycostorrent + SeedMover, étape 7b). Cartes de TEXTE : aucune affiche, le navigateur ne charge rien d'Internet.
 * Grille et torrents = lecture de caches de lycostorrent, sans confirmation. Réserve connue : sans cache, lycostorrent interroge
 * TMDB lui-même au premier appel de la grille, on ne peut pas le savoir avant ; la réponse le dit (`en_cache`) et l'écran l'indique.
 * La FICHE d'un titre, elle, fait appeler TMDB par lycostorrent à chaque ouverture : confirmation Internet AVANT le premier appel,
 * puis plus rien à confirmer pour ce titre tant que l'onglet vit (`fichesConfirmees`, tenu par la page). L'envoi est confirmé (D3).
 */
import { useState } from 'react'
import { Link } from 'react-router-dom'
import clsx from 'clsx'
import { Loader2 } from 'lucide-react'
import { mediasApi, type CarteDecouvrir, type TorrentCatalogue, type TypeMedia } from '../../api/medias'
import { BadgePlex, BoiteErreur, EnvoiClient, NotePlex, useChargement, useEnvois, type Envois, type ResultatEnvoi } from './EnvoiClient'
import { ConfirmationSortieInternet } from '../common/ConfirmationSortieInternet'
import Modale from '../common/Modale'
import { ListeTorrents } from './TorrentsMedias'

const REGLAGE = '/settings?section=set-telechargements'

export interface SuiviDecouvrir {
  /** Titres dont la fiche a déjà été confirmée (clé `type:tmdb_id`). */
  fichesConfirmees: Set<string>
  confirmerFiche: (cle: string) => void
}

export default function DecouvrirMedias({ envois, suivi }: { envois?: Envois; suivi?: SuiviDecouvrir } = {}) {
  const [categorie, setCategorie] = useState<'movies' | 'tv'>('movies')
  const grille = useChargement(() => mediasApi.grille(categorie), [categorie])
  const [titre, setTitre] = useState<CarteDecouvrir | null>(null)
  const localEnvois = useEnvois()
  const [localConfirmees, setLocalConfirmees] = useState<Set<string>>(new Set())
  const partage = envois ?? localEnvois
  const confirmees = suivi?.fichesConfirmees ?? localConfirmees
  const confirmer = suivi?.confirmerFiche ?? ((k: string) => setLocalConfirmees(s => new Set(s).add(k)))

  if (grille.nonRegle) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 p-6 text-sm text-gray-600 text-center">
        lycostorrent n'est pas encore réglé. <Link to={REGLAGE} className="text-blue-600 underline">Indiquer son adresse et sa clé d'API</Link>.
      </div>
    )
  }
  const items = grille.donnees?.items ?? []
  return (
    <div className="flex flex-col gap-3">
      <div role="group" aria-label="Catégorie" className="flex gap-2">
        {([['movies', 'Films'], ['tv', 'Séries']] as const).map(([id, libelle]) => (
          <button key={id} type="button" aria-pressed={categorie === id} onClick={() => setCategorie(id)}
            className={clsx('px-3 py-1 text-sm rounded-full border', categorie === id ? 'bg-indigo-50 border-indigo-200 text-indigo-800 font-medium' : 'border-gray-200 text-gray-600 hover:bg-gray-50')}>
            {libelle}</button>))}
      </div>
      {grille.erreur && <BoiteErreur message={grille.erreur} onReessayer={grille.recharger} />}
      {grille.enCours && !grille.erreur && <p role="status" className="flex items-center gap-2 text-sm text-gray-600"><Loader2 size={14} className="animate-spin" /> Chargement…</p>}
      {grille.donnees && (
        <section className="bg-white rounded-xl border border-gray-200 p-3 sm:p-4">
          <h2 className="text-sm font-semibold text-gray-800 mb-2">{items.length ? `${items.length} titre${items.length > 1 ? 's' : ''}` : 'Aucun titre'}</h2>
          <NotePlex plex={grille.donnees.plex} />
          {!grille.donnees.en_cache && <p className="text-xs text-gray-400 mb-2">lycostorrent n'avait pas encore cette grille en réserve : il vient de l'interroger.</p>}
          <ul className="grid gap-3 grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
            {items.map(c => (
              <li key={`${c.media_type}-${c.tmdb_id}`}>
                {/* Pas d'aria-label : le nom accessible est le texte de la carte (titre, année, note, torrents). */}
                <button type="button" onClick={() => setTitre(c)}
                  className="w-full h-full text-left border border-gray-100 rounded-lg p-2 hover:bg-gray-50 flex flex-col gap-1">
                  <span className="text-sm font-medium text-gray-800 break-words">{c.titre}{c.annee ? ` (${c.annee})` : ''}</span>
                  <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-gray-500">
                    {c.note ? <span>Note {c.note}</span> : null}
                    <span>{c.nb_torrents > 0 ? `${c.nb_torrents} torrent${c.nb_torrents > 1 ? 's' : ''}` : 'aucun torrent'}</span>
                    {c.deja_possede === true && <BadgePlex type={c.possede_type} />}
                  </span>
                </button>
              </li>))}
          </ul>
        </section>)}
      {titre && <FicheTitre carte={titre} envois={partage} confirmee={confirmees.has(`${titre.media_type}:${titre.tmdb_id}`)}
        onConfirmer={() => confirmer(`${titre.media_type}:${titre.tmdb_id}`)} onFermer={() => setTitre(null)} />}
    </div>
  )
}

function FicheTitre({ carte, envois, confirmee, onConfirmer, onFermer }:
  { carte: CarteDecouvrir; envois: Envois; confirmee: boolean; onConfirmer: () => void; onFermer: () => void }) {
  const type: TypeMedia = carte.media_type
  // La fiche n'est demandée qu'APRÈS la confirmation Internet (lycostorrent appelle TMDB) ; les torrents sont un cache : tout de suite.
  const fiche = useChargement(() => (confirmee ? mediasApi.fiche(type, carte.tmdb_id).then(r => r.fiche) : Promise.resolve(null)), [type, carte.tmdb_id, confirmee])
  const torrents = useChargement(() => mediasApi.torrentsDecouvrir(type, carte.tmdb_id).then(r => r.torrents), [type, carte.tmdb_id])
  const [aEnvoyer, setAEnvoyer] = useState<TorrentCatalogue | null>(null)
  const [aConfirmerFiche, setAConfirmerFiche] = useState(false)
  const prefixe = `${type}:${carte.tmdb_id}`
  const envoyer = (clientId: string, categorie: string): Promise<ResultatEnvoi> => {
    if (!aEnvoyer) return Promise.resolve({ statut: 'ok' })
    return envois.envoyer(`${prefixe}:${aEnvoyer.guid}`,
      () => mediasApi.envoyerDecouvrir({ media_type: type, tmdb_id: carte.tmdb_id, guid: aEnvoyer.guid ?? '', client_id: clientId, ...(categorie ? { categorie } : {}) }),
      () => setAEnvoyer(null))
  }
  const f = fiche.donnees
  return (
    <Modale titre={`${carte.titre}${carte.annee ? ` (${carte.annee})` : ''}`} onFermer={onFermer} largeur="3xl" classePanneau="p-5 overflow-y-auto">
      <div className="text-sm text-gray-700">
        {!confirmee && (
          <button type="button" onClick={() => setAConfirmerFiche(true)}
            className="text-sm px-3 py-1.5 rounded-lg border border-blue-200 text-blue-700 hover:bg-blue-50">Voir la fiche détaillée</button>)}
        {confirmee && fiche.enCours && !fiche.erreur && <p role="status" className="flex items-center gap-2 text-gray-600"><Loader2 size={14} className="animate-spin" /> Chargement de la fiche…</p>}
        {fiche.erreur && <BoiteErreur message={fiche.erreur} onReessayer={fiche.recharger} />}
        {f && <>
          {f.genres.length > 0 && <p className="text-xs text-gray-500 mb-1">{f.genres.join(' · ')}{f.note ? ` · note ${f.note}` : ''}</p>}
          <p className="break-words">{f.resume || 'Synopsis non disponible.'}</p>
          {f.deja_possede === true && <p className="mt-2"><BadgePlex type={f.possede_type} /></p>}
        </>}
      </div>
      <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Torrents</h3>
      {torrents.erreur && <BoiteErreur message={torrents.erreur} onReessayer={torrents.recharger} />}
      {torrents.enCours && !torrents.erreur && <p role="status" className="flex items-center gap-2 text-sm text-gray-600"><Loader2 size={14} className="animate-spin" /> Chargement…</p>}
      {torrents.donnees && (
        torrents.donnees.length === 0
          ? <p className="text-sm text-gray-500">Ce titre n'est pas (encore) dans les Nouveautés de lycostorrent : aucun torrent à proposer. Cherche-le depuis l'onglet Recherche.</p>
          : <ListeTorrents torrents={torrents.donnees} prefixe={prefixe} envoyes={envois.envoyes} dernier={envois.dernier} onEnvoyer={setAEnvoyer} />)}
      {aEnvoyer && <EnvoiClient z={60} titre={aEnvoyer.titre} enCours={envois.enCours} onFermer={() => setAEnvoyer(null)} onEnvoyer={envoyer} />}
      {aConfirmerFiche && (
        <ConfirmationSortieInternet titre={`Voir la fiche de « ${carte.titre} »`}
          message={<p>lycostorrent va interroger TMDB sur Internet pour afficher cette fiche. Seul l'identifiant du titre est utilisé. Tu ne seras plus sollicité pour ce titre tant que cet onglet reste ouvert.</p>}
          onAnnuler={() => setAConfirmerFiche(false)} onConfirmer={() => { setAConfirmerFiche(false); onConfirmer() }} />)}
    </Modale>
  )
}
