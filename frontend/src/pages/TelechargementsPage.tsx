/**
 * Téléchargements — Matothèque cliente de SeedMover (plan lycostorrent + SeedMover, étape 3 : lecture seule).
 * La file en cours, les règles de récupération, l'historique et les connexions, relus régulièrement.
 * Une panne de SeedMover laisse à l'écran la dernière lecture réussie.
 */
import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import clsx from 'clsx'
import { Compass, Download, ExternalLink, Eye, FlaskConical, Loader2, Pause, Pencil, Play, Plus, Rocket, Search, Settings, Sparkles, X } from 'lucide-react'
import { extractApiError } from '../api'
import {
  lireEtatTelechargements, seedmoverActions, type EssaiABlanc, type EtatTelechargements, type RegleRecuperation, type Transfert,
} from '../api/telechargements'
import { usePolling } from '../hooks/usePolling'
import { formatOctets } from '../utils/format'
import { useToast } from '../components/common/Toast'
import { confirmerTexte } from '../components/common/Confirmation'
import { ConfirmationSortieInternet } from '../components/common/ConfirmationSortieInternet'
import Interrupteur from '../components/common/Interrupteur'
import FormulaireRegle from '../components/telechargements/FormulaireRegle'
import { useEnvois } from '../components/telechargements/EnvoiClient'
import RechercheMedias from '../components/telechargements/RechercheMedias'
import Nouveautes from '../components/telechargements/Nouveautes'
import DecouvrirMedias from '../components/telechargements/DecouvrirMedias'
import VeilleMedias from '../components/telechargements/VeilleMedias'
import BoutonOuvrirLyco from '../components/telechargements/BoutonOuvrirLyco'

const REGLAGE = '/settings?section=set-telechargements'

const STATUTS: Record<string, { libelle: string; cls: string }> = {
  queued: { libelle: 'En attente', cls: 'bg-gray-100 text-gray-700' },
  running: { libelle: 'En cours', cls: 'bg-blue-100 text-blue-800' },
  paused: { libelle: 'En pause', cls: 'bg-amber-100 text-amber-800' },
  done: { libelle: 'Terminé', cls: 'bg-emerald-100 text-emerald-800' },
  cancelled: { libelle: 'Annulé', cls: 'bg-gray-100 text-gray-600' },
  error: { libelle: 'Échec', cls: 'bg-red-100 text-red-800' },
}
export const statutLisible = (s: string) => STATUTS[s] ?? { libelle: s, cls: 'bg-gray-100 text-gray-700' }

/** « 2026-12-16 10:01:00 » (heure de SeedMover) → « 16/12 10:01 ». */
export function quand(d: string | null): string {
  const m = d?.match(/^\d{4}-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/)
  return m ? `${m[2]}/${m[1]} ${m[3]}:${m[4]}` : (d ?? '')
}

export const pourcentage = (t: Transfert) =>
  t.octets_total > 0 ? Math.min(100, Math.round((t.octets_faits / t.octets_total) * 100)) : null

function Pastille({ statut }: { statut: string }) {
  const s = statutLisible(statut)
  return <span className={clsx('text-[11px] px-1.5 py-0.5 rounded font-medium whitespace-nowrap', s.cls)}>{s.libelle}</span>
}

function Bloc({ titre, nombre, action, children }: { titre: string; nombre?: number; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="bg-white rounded-xl border border-gray-200 p-3 sm:p-4">
      <div className="flex items-center justify-between gap-2 mb-2">
        <h2 className="text-sm font-semibold text-gray-800">{titre}{nombre !== undefined && <span className="ml-1.5 text-gray-400 font-normal">{nombre}</span>}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

function LigneTransfert({ t, enCours, onAnnuler, occupe }: { t: Transfert; enCours: boolean; onAnnuler?: () => void; occupe?: boolean }) {
  const pc = pourcentage(t)
  return (
    <li className="py-2 border-b border-gray-100 last:border-0">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <div className="text-sm font-medium text-gray-800 break-words">{t.nom}</div>
          <div className="text-xs text-gray-500 break-words">
            {t.source} → {t.destination}{t.chemin_destination && <> › {t.chemin_destination}</>}
          </div>
        </div>
        <Pastille statut={t.statut} />
        {onAnnuler && <button type="button" onClick={onAnnuler} disabled={occupe} title="Annuler ce transfert" aria-label={`Annuler ${t.nom}`}
          className="p-1 -m-0.5 rounded text-gray-400 hover:text-red-700 hover:bg-red-50 disabled:opacity-40"><X size={14} /></button>}
      </div>
      {enCours && t.statut === 'queued' && <div className="text-xs text-gray-400 mt-0.5">En file depuis {quand(t.mis_en_file)}{t.octets_total > 0 && <> · {formatOctets(t.octets_total)}</>}</div>}
      {enCours && t.statut !== 'queued' && pc !== null && (
        <div className="mt-1.5 flex items-center gap-2">
          <div className="h-1.5 flex-1 rounded-full bg-gray-100 overflow-hidden" role="progressbar" aria-valuenow={pc} aria-valuemin={0} aria-valuemax={100} aria-label={`${t.nom} : ${pc} %`}>
            <div className="h-full bg-blue-600" style={{ width: `${pc}%` }} />
          </div>
          <span className="text-xs text-gray-500 whitespace-nowrap">{pc} % · {formatOctets(t.octets_faits)} / {formatOctets(t.octets_total)}</span>
        </div>
      )}
      {!enCours && <div className="text-xs text-gray-400 mt-0.5">{quand(t.fin || t.mis_en_file)}{t.octets_total > 0 && <> · {formatOctets(t.octets_total)}</>}</div>}
      {t.erreur && <div className="text-xs text-red-700 mt-0.5 break-words">{t.erreur}</div>}
    </li>
  )
}

function Transferts() {
  const [etat, setEtat] = useState<EtatTelechargements | null>(null)
  const [lu, setLu] = useState<EtatTelechargements | null>(null)   // dernière lecture réussie
  const [echec, setEchec] = useState<string | null>(null)
  const toast = useToast()
  const [occupe, setOccupe] = useState<string | null>(null)       // clé de l'action en cours
  const [aConfirmer, setAConfirmer] = useState<{ regle: RegleRecuperation; quoi: 'essai' | 'lancer' } | null>(null)
  const [essais, setEssais] = useState<Record<number, EssaiABlanc>>({})
  /** undefined = fermé, null = nouvelle règle. */
  const [edition, setEdition] = useState<RegleRecuperation | null | undefined>(undefined)

  const charger = useCallback(async () => {
    try {
      const e = await lireEtatTelechargements()
      setEtat(e); setEchec(null)
      if (e.reglee && !e.erreur) setLu(e)
    } catch (e) { setEchec(extractApiError(e, 'Chargement impossible')) }
  }, [])
  useEffect(() => { void charger() }, [charger])
  const actif = !!lu?.file?.some(t => t.statut === 'running' || t.statut === 'queued')
  usePolling(charger, { intervalle: 5000, intervalleAuRepos: 60_000, actif, immediat: false })

  const agir = async (cle: string, fn: () => Promise<unknown>, reussite?: string) => {
    setOccupe(cle)
    try { await fn(); if (reussite) toast.success(reussite) } catch (e) { toast.error(extractApiError(e)) }
    finally { setOccupe(null); void charger() }
  }
  const annuler = async (t: Transfert) => {
    if (!await confirmerTexte(`Annuler « ${t.nom} » ?\nSeedMover arrête ce transfert. Ce qui est déjà copié reste sur le NAS.`, 'Annuler le transfert', 'Garder')) return
    await agir(`annuler-${t.id}`, () => seedmoverActions.annuler(t.id), 'Transfert annulé')
  }
  const confirmer = async () => {
    if (!aConfirmer) return
    const { regle, quoi } = aConfirmer
    setAConfirmer(null)
    if (quoi === 'essai') {
      await agir(`essai-${regle.id}`, async () => { const e = await seedmoverActions.essai(regle.id); setEssais(x => ({ ...x, [regle.id]: e })) })
    } else {
      await agir(`lancer-${regle.id}`, async () => {
        const b = await seedmoverActions.lancer(regle.id)
        const texte = `${b.ajoutes} ajouté${b.ajoutes > 1 ? 's' : ''} à la file sur ${b.trouves} trouvé${b.trouves > 1 ? 's' : ''}`
          + (b.deja_vus + b.deja_presents ? ` (${b.deja_vus + b.deja_presents} déjà récupéré${b.deja_vus + b.deja_presents > 1 ? 's' : ''})` : '')
        if (b.erreurs.length) toast.error(`${texte} — ${b.erreurs.length} erreur${b.erreurs.length > 1 ? 's' : ''} : ${b.erreurs[0]}`)
        else toast.success(texte)
      })
    }
  }

  const d = lu
  const ligne = echec ?? (etat?.erreur
    ? `SeedMover ne répond pas : ${etat.erreur}${d ? ' — dernière lecture affichée.' : ''}`
    : d ? `SeedMover ${d.version ?? ''}${d.en_pause ? ' · file en pause' : ''}` : null)

  return (
    <div className="p-3 sm:p-6 max-w-7xl mx-auto">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-xl font-bold flex items-center gap-2"><Download size={20} className="text-indigo-600" /> Téléchargements</h1>
          <p className="text-sm text-gray-500">Les transferts de SeedMover, de la seedbox vers le NAS.</p>
          {ligne && <p className={clsx('text-xs mt-1 break-words', echec || etat?.erreur ? 'text-amber-700' : 'text-gray-500')}>{ligne}</p>}
        </div>
        <div className="flex items-center gap-2">
          <Link to={REGLAGE} className="p-2 rounded-md border border-gray-300 hover:bg-gray-50" title="Régler SeedMover" aria-label="Régler SeedMover"><Settings size={14} /></Link>
          {d && !etat?.erreur && <button type="button" disabled={occupe !== null}
            onClick={() => void agir('pause', () => seedmoverActions.pause(!d.en_pause), d.en_pause ? 'File reprise' : 'File en pause')}
            className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg border border-gray-300 hover:bg-gray-50 disabled:opacity-50">
            {occupe === 'pause' ? <Loader2 size={14} className="animate-spin" /> : d.en_pause ? <Play size={14} /> : <Pause size={14} />}
            {d.en_pause ? 'Reprendre la file' : 'Mettre en pause'}</button>}
          {etat?.url && <a href={etat.url} target="_blank" rel="noopener noreferrer"
            className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg border border-gray-300 hover:bg-gray-50">
            <ExternalLink size={14} /> Ouvrir SeedMover</a>}
        </div>
      </div>

      {!etat && !echec && <div className="flex justify-center py-12 text-gray-400"><Loader2 className="animate-spin" /></div>}

      {etat && !etat.reglee && (
        <div className="bg-white rounded-xl border border-gray-200 p-6 text-sm text-gray-600 text-center">
          SeedMover n'est pas encore réglé. <Link to={REGLAGE} className="text-blue-600 underline">Indiquer son adresse et le compte</Link>.
        </div>
      )}

      {d && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Bloc titre="En cours" nombre={d.file?.length ?? 0}>
            {d.file?.length ? <ul>{d.file.map(t => <LigneTransfert key={t.id} t={t} enCours occupe={occupe !== null}
              onAnnuler={etat?.erreur ? undefined : () => void annuler(t)} />)}</ul>
              : <p className="text-sm text-gray-400">Rien en cours.</p>}
          </Bloc>
          <Bloc titre="Règles de récupération" nombre={d.regles?.length ?? 0}
            action={!etat?.erreur && <button type="button" onClick={() => setEdition(null)} disabled={occupe !== null}
              className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50"><Plus size={12} /> Nouvelle règle</button>}>
            {d.regles?.length ? (
              <ul>{d.regles.map(r => (
                <li key={r.id} className="py-2 border-b border-gray-100 last:border-0">
                  <div className="flex items-start gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-medium text-gray-800">{r.nom}</div>
                      <div className="text-xs text-gray-500 break-words">{r.source} → {r.destination}</div>
                      {r.filtre && r.filtre !== '.*' && <div className="text-xs text-gray-400 break-all">Noms : <code>{r.filtre}</code></div>}
                    </div>
                    <span className="flex items-center gap-1.5 text-xs text-gray-600">
                      <Interrupteur actif={r.active} libelle={`Règle ${r.nom} active`} desactive={occupe !== null || !!etat?.erreur}
                        occupe={occupe === `active-${r.id}`}
                        onChange={v => void agir(`active-${r.id}`, () => seedmoverActions.activer(r.id, v), v ? `Règle « ${r.nom} » active` : `Règle « ${r.nom} » arrêtée`)} />
                      {r.active ? 'Active' : 'Arrêtée'}</span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 mt-1">
                    <span className="text-xs text-gray-400 mr-auto">{r.deja_vus} élément{r.deja_vus > 1 ? 's' : ''} déjà récupéré{r.deja_vus > 1 ? 's' : ''}</span>
                    <button type="button" disabled={occupe !== null || !!etat?.erreur} onClick={() => setEdition(r)} aria-label={`Modifier la règle ${r.nom}`}
                      className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50"><Pencil size={12} /> Modifier</button>
                    <button type="button" disabled={occupe !== null || !!etat?.erreur} onClick={() => setAConfirmer({ regle: r, quoi: 'essai' })}
                      className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50">
                      {occupe === `essai-${r.id}` ? <Loader2 size={12} className="animate-spin" /> : <FlaskConical size={12} />} Essai à blanc</button>
                    <button type="button" disabled={occupe !== null || !!etat?.erreur} onClick={() => setAConfirmer({ regle: r, quoi: 'lancer' })}
                      className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50">
                      {occupe === `lancer-${r.id}` ? <Loader2 size={12} className="animate-spin" /> : <Rocket size={12} />} Lancer maintenant</button>
                  </div>
                  {essais[r.id] && <ResultatEssai essai={essais[r.id]} onFermer={() => setEssais(x => { const y = { ...x }; delete y[r.id]; return y })} />}
                </li>))}</ul>
            ) : <p className="text-sm text-gray-400">Aucune règle.</p>}
          </Bloc>
          <Bloc titre="Derniers transferts" nombre={d.historique?.length ?? 0}>
            {d.historique?.length ? <ul>{d.historique.map(t => <LigneTransfert key={t.id} t={t} enCours={false} />)}</ul>
              : <p className="text-sm text-gray-400">Aucun transfert terminé.</p>}
          </Bloc>
          <Bloc titre="Connexions de SeedMover" nombre={d.connexions?.length ?? 0}>
            <ul className="flex flex-wrap gap-2">{d.connexions?.map(c => (
              <li key={c.id ?? c.nom} className="text-xs px-2 py-1 rounded-md bg-gray-50 border border-gray-200">
                {c.nom} <span className="text-gray-400">· {c.type}{c.lecture_seule ? ' · lecture seule' : ''}</span></li>))}</ul>
          </Bloc>
        </div>
      )}

      {edition !== undefined && (
        <FormulaireRegle regle={edition} onFermer={() => setEdition(undefined)}
          onFait={() => { setEdition(undefined); void charger() }} />
      )}

      {aConfirmer && (
        <ConfirmationSortieInternet
          titre={aConfirmer.quoi === 'essai' ? `Essai à blanc de « ${aConfirmer.regle.nom} »` : `Lancer « ${aConfirmer.regle.nom} » maintenant`}
          message={aConfirmer.quoi === 'essai'
            ? <p>SeedMover va lister la seedbox ({aConfirmer.regle.source}) pour montrer ce que la règle prendrait. Rien n'est copié.</p>
            : <p>SeedMover va lister la seedbox ({aConfirmer.regle.source}) et mettre en file ce que la règle prend, vers {aConfirmer.regle.destination}. Ce qui est déjà récupéré est sauté.</p>}
          onAnnuler={() => setAConfirmer(null)} onConfirmer={() => void confirmer()} />
      )}
    </div>
  )
}

function ResultatEssai({ essai, onFermer }: { essai: EssaiABlanc; onFermer: () => void }) {
  return (
    <div className="mt-2 rounded-md bg-gray-50 border border-gray-200 p-2 text-xs" role="status">
      <div className="flex items-center justify-between gap-2 mb-1">
        <span className="font-medium text-gray-700">
          {essai.erreur ? 'Essai impossible' : `Essai à blanc : ${essai.elements.length} élément${essai.elements.length > 1 ? 's' : ''} pris`}
        </span>
        <button type="button" onClick={onFermer} aria-label="Fermer le résultat de l'essai" className="p-0.5 rounded text-gray-400 hover:text-gray-700"><X size={12} /></button>
      </div>
      {essai.erreur && <p className="text-red-700 break-words">{essai.erreur}</p>}
      {!essai.erreur && essai.elements.length === 0 && <p className="text-gray-500">La règle ne prendrait rien aujourd'hui.</p>}
      <ul className="max-h-48 overflow-y-auto">{essai.elements.map(e => (
        <li key={e.nom + e.destination} className="py-0.5">
          <span className="text-gray-800 break-words">{e.nom}</span> <span className="text-gray-400">· {formatOctets(e.taille)}</span>
          <div className="text-gray-500 break-all">→ {e.destination}{e.rangement_par_defaut && <span className="text-amber-700"> (rangement par défaut)</span>}</div>
        </li>))}</ul>
    </div>
  )
}

type Onglet = 'transferts' | 'recherche' | 'nouveautes' | 'decouvrir' | 'veille'
const CHEMIN_MEDIAS = '/medias'
/** L'adresse d'un onglet : l'entrée du menu qui s'allume suit l'onglet montré (SeedMover pour les transferts, lycostorrent pour le reste). */
export const adresseOnglet = (cle: Onglet) =>
  cle === 'transferts' ? '/telechargements' : cle === 'recherche' ? CHEMIN_MEDIAS : `${CHEMIN_MEDIAS}?onglet=${cle}`
const ONGLETS: { cle: Onglet; libelle: string }[] = [
  { cle: 'transferts', libelle: 'Transferts' }, { cle: 'recherche', libelle: 'Recherche' }, { cle: 'nouveautes', libelle: 'Nouveautés' },
  { cle: 'decouvrir', libelle: 'Découvrir' }, { cle: 'veille', libelle: 'Veille' },
]
const TITRES: Record<Exclude<Onglet, 'transferts'>, { titre: string; aide: string; icone: typeof Search }> = {
  recherche: { icone: Search, titre: 'Recherche de médias', aide: 'Cherche sur les indexeurs de lycostorrent, puis envoie un résultat au client torrent.' },
  nouveautes: { icone: Sparkles, titre: 'Nouveautés', aide: 'Les dernières sorties vues par lycostorrent. Envoie celle qui t\'intéresse au client torrent.' },
  decouvrir: { icone: Compass, titre: 'Découvrir', aide: 'Films et séries à l\'affiche ; ouvre un titre pour voir ses torrents.' },
  veille: { icone: Eye, titre: 'Veille', aide: 'Les veilles de lycostorrent et leurs propositions.' },
}

/** Les transferts de SeedMover, et les médias de lycostorrent : recherche (étape 6), nouveautés, découvrir et veille (étape 7b). */
export default function TelechargementsPage() {
  const [params] = useSearchParams()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const demande = params.get('onglet')
  // Deux adresses pour la même page (une par entrée du menu) : /medias s'ouvre sur la recherche, /telechargements sur les transferts.
  const defaut: Onglet = pathname === CHEMIN_MEDIAS ? 'recherche' : 'transferts'
  const courant: Onglet = ONGLETS.some(o => o.cle === demande) ? (demande as Onglet) : defaut
  // Montés ICI, au-dessus des onglets : « Envoyé à … » et les fiches déjà confirmées survivent à un changement d'onglet et à la fermeture d'une fiche.
  const envois = useEnvois()
  const [fichesConfirmees, setFichesConfirmees] = useState<Set<string>>(new Set())
  const suiviDecouvrir = { fichesConfirmees, confirmerFiche: (k: string) => setFichesConfirmees(s => new Set(s).add(k)) }
  const onglet = (cle: Onglet, libelle: string) => {
    const actif = cle === courant
    return (
      <button key={cle} type="button" aria-pressed={actif}
        onClick={() => navigate(adresseOnglet(cle), { replace: true })}
        className={clsx('px-3 py-1.5 text-sm rounded-lg border', actif ? 'bg-indigo-50 border-indigo-200 text-indigo-800 font-medium' : 'border-gray-200 text-gray-600 hover:bg-gray-50')}>
        {libelle}</button>
    )
  }
  return (
    <div>
      <div role="group" aria-label="Section" className="px-3 sm:px-6 pt-3 sm:pt-6 max-w-7xl mx-auto flex flex-wrap gap-2">
        {ONGLETS.map(o => onglet(o.cle, o.libelle))}
      </div>
      {courant !== 'transferts'
        ? <div className="p-3 sm:p-6 max-w-7xl mx-auto">
            {/* En-tête : titre à gauche, « Ouvrir lycostorrent » à droite — comme « Ouvrir SeedMover » sur les transferts */}
            <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <h1 className="text-xl font-bold flex items-center gap-2">{(() => { const Icone = TITRES[courant].icone; return <Icone size={20} className="text-indigo-600" aria-hidden /> })()} {TITRES[courant].titre}</h1>
                <p className="text-sm text-gray-500">{TITRES[courant].aide}</p>
              </div>
              <BoutonOuvrirLyco chemin={courant === 'veille' ? '/veille/' : '/'} />
            </div>
            {courant === 'recherche' && <RechercheMedias envois={envois} />}
            {courant === 'nouveautes' && <Nouveautes envois={envois} />}
            {courant === 'decouvrir' && <DecouvrirMedias envois={envois} suivi={suiviDecouvrir} />}
            {courant === 'veille' && <VeilleMedias envois={envois} />}
          </div>
        : <Transferts />}
    </div>
  )
}
