/**
 * Dossiers du serveur (plan mails-ecrire-boite, étape 1) : l'arbre de chaque boîte tel que `LIST` le donne, relu à
 * chaque relève. Un clic filtre la liste sur un dossier ; la case « suivre » (décision B5) relève ses mails à la
 * prochaine relève, qui part aussitôt ; décocher retire ses mails de Matothèque (jamais du serveur). La réception et
 * le Spam sont toujours relevés. Étape 3 : le menu « ⋯ » d'un dossier crée un sous-dossier, renomme (jamais un dossier
 * à usage spécial) ou supprime (vide seulement) — sur le serveur ; « Nouveau dossier » par boîte.
 */
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { clsx } from 'clsx'
import {
  Archive, ChevronDown, ChevronRight, FileEdit, Folder, FolderPlus, Inbox, Loader2, Mail, MoreHorizontal, Pencil, Send, ShieldAlert,
  Star, Trash2, X,
} from 'lucide-react'
import { extractApiError, mailApi, type MailDossier } from '../../api'
import { confirmerTexte, saisirTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'
import { lienAideWiki } from '../../utils/aideWiki'
import { PAGE_AIDE_ECRIRE_BOITE } from '../../utils/mails'
import { useAuthStore } from '../../stores/authStore'

export const CLE_DOSSIERS_OUVERT = 'mats.mails.dossiersOuvert'

interface Noeud { d: MailDossier; enfants: Noeud[] }

/** L'arbre d'UNE boîte depuis la liste plate (ordre du serveur, la réception en tête). Exporté pour les tests. */
export function arbreDe(dossiers: MailDossier[]): Noeud[] {
  const noeuds = new Map<string, Noeud>()
  dossiers.forEach(d => noeuds.set(d.nom, { d, enfants: [] }))
  const racines: Noeud[] = []
  dossiers.forEach(d => {
    const n = noeuds.get(d.nom)!
    const parent = d.parent_nom ? noeuds.get(d.parent_nom) : undefined
    if (parent && parent !== n) parent.enfants.push(n)
    else racines.push(n)
  })
  const tri = (liste: Noeud[]) => {
    liste.sort((a, b) => (a.d.usage === 'inbox' ? -1 : b.d.usage === 'inbox' ? 1 : (a.d.rang ?? 0) - (b.d.rang ?? 0)))
    liste.forEach(n => tri(n.enfants))
  }
  tri(racines)
  return racines
}

const ICONES: Record<string, typeof Folder> = {
  inbox: Inbox, trash: Trash2, junk: ShieldAlert, archive: Archive, sent: Send, drafts: FileEdit, flagged: Star, all: Mail,
}

interface Props {
  compteId: string
  boites: { id: string; libelle: string }[]
  /** Le dossier qui filtre la liste (ou null : la vue principale). */
  choisi: MailDossier | null
  onChoisir: (d: MailDossier | null) => void
  /** Après « suivre » / « ne plus suivre » : la page relit ses compteurs et sa liste. */
  onChange?: () => void
  onFermer: () => void
  /** Change à chaque rechargement de la page (relève, polling) : l'arbre est relu aussi. */
  cle?: number
}

export default function DossiersMails({ compteId, boites, choisi, onChoisir, onChange, onFermer, cle = 0 }: Props) {
  const toast = useToast()
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE_ECRIRE_BOITE)
  const [dossiers, setDossiers] = useState<MailDossier[] | null>(null)
  const [replies, setReplies] = useState<Set<string>>(() => new Set())
  const [enCours, setEnCours] = useState<string | null>(null)
  // Étape 3 : le menu « ⋯ » ouvert (id du dossier), et le geste en cours sur le serveur.
  const [menu, setMenu] = useState<string | null>(null)
  const [geste, setGeste] = useState(false)

  const charger = useCallback(() => mailApi.dossiers(compteId || undefined).then(setDossiers).catch(() => setDossiers([])), [compteId])
  useEffect(() => { void charger() }, [charger, cle])

  const parBoite = useMemo(() => {
    const groupes = new Map<string, MailDossier[]>()
    ;(dossiers ?? []).forEach(d => groupes.set(d.compte_id, [...(groupes.get(d.compte_id) ?? []), d]))
    return boites.filter(b => groupes.has(b.id)).map(b => ({ boite: b, arbre: arbreDe(groupes.get(b.id)!) }))
  }, [dossiers, boites])

  const basculerSuivi = async (d: MailDossier) => {
    if (d.toujours_suivi || !d.selectionnable || enCours) return
    if (d.suivi) {
      const ok = await confirmerTexte(
        `Ne plus suivre « ${d.chemin} » ? Ses ${d.nb} mail${d.nb > 1 ? 's' : ''} quitteront Matothèque (ils restent sur le serveur).`,
        'Ne plus suivre', 'Garder')
      if (!ok) return
    }
    setEnCours(d.id)
    try {
      const r = await mailApi.suivreDossier(d.id, !d.suivi)
      setDossiers(liste => (liste ?? []).map(x => x.id === d.id ? r.dossier : x))
      if (r.dossier.suivi) toast.info(r.releve_lancee ? `« ${d.chemin} » sera relevé dans un instant.` : `« ${d.chemin} » sera relevé à la prochaine relève.`)
      else {
        toast.info(`« ${d.chemin} » n’est plus suivi.`)
        if (choisi?.id === d.id) onChoisir(r.dossier)
      }
      onChange?.()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setEnCours(null)
    }
  }

  const basculerRepli = (nom: string) => setReplies(s => { const n = new Set(s); if (n.has(nom)) n.delete(nom); else n.add(nom); return n })

  // ─── Étape 3 : créer / renommer / supprimer, sur le serveur ─────────────────────────
  const agir = async (travail: () => Promise<string>) => {
    setGeste(true)
    setMenu(null)
    try {
      toast.success(await travail())
      await charger()
      onChange?.()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setGeste(false)
    }
  }
  const creer = async (compteId: string, parent?: MailDossier) => {
    setMenu(null)
    const libelle = await saisirTexte(parent ? `Nom du sous-dossier de « ${parent.chemin} » :` : 'Nom du nouveau dossier :')
    if (libelle === null || !libelle.trim()) return
    await agir(async () => {
      const d = await mailApi.creerDossier({ compte_id: compteId, libelle: libelle.trim(), parent_id: parent?.id })
      return `Dossier « ${d.chemin} » créé sur le serveur.`
    })
  }
  const renommer = async (d: MailDossier) => {
    setMenu(null)
    const libelle = await saisirTexte(`Nouveau nom de « ${d.chemin} » :`, d.libelle)
    if (libelle === null || !libelle.trim() || libelle.trim() === d.libelle) return
    await agir(async () => {
      const r = await mailApi.renommerDossier(d.id, libelle.trim())
      if (choisi?.id === d.id) onChoisir(r)
      return `Dossier renommé « ${r.chemin} ».`
    })
  }
  const supprimer = async (d: MailDossier) => {
    setMenu(null)
    const ok = await confirmerTexte(`Supprimer le dossier « ${d.chemin} » du serveur ? Seul un dossier vide peut l’être.`, 'Supprimer', 'Garder')
    if (!ok) return
    await agir(async () => {
      await mailApi.supprimerDossier(d.id)
      if (choisi?.id === d.id) onChoisir(null)
      return `Dossier « ${d.chemin} » supprimé.`
    })
  }

  const ligne = (n: Noeud, niveau: number): ReactNode => {
    const d = n.d
    const Icone = ICONES[d.usage ?? ''] ?? Folder
    const replie = replies.has(d.nom)
    const actif = choisi?.id === d.id
    return (
      <li key={d.id}>
        <div className={clsx('group flex items-center gap-1 rounded-md pr-1 text-sm', actif ? 'bg-blue-50 text-blue-800' : 'hover:bg-gray-50 text-gray-700')}
          style={{ paddingLeft: `${niveau * 12 + 4}px` }}>
          {n.enfants.length > 0 ? (
            <button type="button" onClick={() => basculerRepli(d.nom)} className="p-0.5 text-gray-400 hover:text-gray-700"
              aria-label={replie ? `Déplier ${d.libelle}` : `Replier ${d.libelle}`}>
              {replie ? <ChevronRight size={12} /> : <ChevronDown size={12} />}
            </button>
          ) : <span className="w-[17px] shrink-0" />}
          <button type="button" disabled={!d.selectionnable}
            onClick={() => onChoisir(actif ? null : d)}
            title={d.selectionnable ? (d.suivi ? `${d.chemin} — ${d.nb} mail${d.nb > 1 ? 's' : ''} relevé${d.nb > 1 ? 's' : ''}` : `${d.chemin} — non suivi : cochez la case pour relever ses mails`) : `${d.chemin} — ne contient que des sous-dossiers`}
            className={clsx('flex-1 min-w-0 flex items-center gap-1.5 py-1 text-left', !d.selectionnable && 'text-gray-400 cursor-default', !d.suivi && d.selectionnable && 'text-gray-500')}>
            <Icone size={14} className="shrink-0" />
            <span className={clsx('truncate', d.non_lus > 0 && 'font-semibold')}>{d.libelle}</span>
            {d.suivi && d.nb > 0 && (
              <span className={clsx('ml-auto text-xs tabular-nums', d.non_lus > 0 ? 'text-blue-700 font-semibold' : 'text-gray-400')}>
                {d.non_lus > 0 ? d.non_lus : d.nb}
              </span>
            )}
          </button>
          {d.selectionnable && !d.toujours_suivi && (
            enCours === d.id ? <Loader2 size={12} className="animate-spin text-gray-400" /> : (
              <input type="checkbox" checked={d.suivi} onChange={() => void basculerSuivi(d)}
                aria-label={`Suivre ${d.chemin}`} title={d.suivi ? 'Relevé : décocher pour ne plus le suivre' : 'Suivre ce dossier : relever ses mails'}
                className="h-3.5 w-3.5 accent-blue-600" />
            )
          )}
          <button type="button" onClick={() => setMenu(menu === d.id ? null : d.id)} disabled={geste}
            aria-label={`Gérer ${d.chemin}`} aria-expanded={menu === d.id} title="Nouveau sous-dossier, renommer, supprimer"
            className={clsx('p-0.5 text-gray-400 hover:text-gray-700', menu === d.id ? 'opacity-100' : 'opacity-0 group-hover:opacity-100 focus:opacity-100')}>
            <MoreHorizontal size={12} />
          </button>
        </div>
        {menu === d.id && (
          <div role="menu" aria-label={`Gérer ${d.chemin}`} className="my-0.5 mr-1 rounded-md border border-gray-200 bg-white shadow-sm text-xs flex flex-col"
            style={{ marginLeft: `${niveau * 12 + 21}px` }}>
            <button type="button" role="menuitem" disabled={!d.delimiteur} onClick={() => void creer(d.compte_id, d)}
              title={d.delimiteur ? 'Créer un dossier dans celui-ci, sur le serveur' : 'Ce serveur n’annonce pas de séparateur : pas de sous-dossier'}
              className="flex items-center gap-1.5 px-2 py-1 text-left hover:bg-gray-50 disabled:text-gray-300">
              <FolderPlus size={12} /> Nouveau sous-dossier…
            </button>
            <button type="button" role="menuitem" disabled={d.usage !== null} onClick={() => void renommer(d)}
              title={d.usage !== null ? 'Un dossier à usage spécial (réception, corbeille, indésirables…) ne se renomme pas' : 'Renommer sur le serveur ; le cache et les sous-dossiers suivent'}
              className="flex items-center gap-1.5 px-2 py-1 text-left hover:bg-gray-50 disabled:text-gray-300">
              <Pencil size={12} /> Renommer…
            </button>
            <button type="button" role="menuitem" disabled={d.usage !== null || n.enfants.length > 0 || d.nb > 0} onClick={() => void supprimer(d)}
              title={d.usage !== null ? 'Un dossier à usage spécial ne se supprime pas' : n.enfants.length > 0 ? 'Supprimez ses sous-dossiers d’abord' : d.nb > 0 ? 'Déplacez ses mails d’abord' : 'Supprimer ce dossier vide du serveur'}
              className="flex items-center gap-1.5 px-2 py-1 text-left hover:bg-red-50 text-red-700 disabled:text-gray-300">
              <Trash2 size={12} /> Supprimer
            </button>
          </div>
        )}
        {!replie && n.enfants.length > 0 && (
          <ul>{n.enfants.map(e => ligne(e, niveau + 1))}</ul>
        )}
      </li>
    )
  }

  return (
    <aside className="min-h-0 flex flex-col border border-gray-200 rounded-lg bg-white overflow-hidden lg:w-60" aria-label="Dossiers du serveur">
      <div className="flex items-center gap-2 px-3 py-2 border-b border-gray-100 text-xs text-gray-500">
        <Folder size={12} /> <span className="font-medium text-gray-700">Dossiers</span>
        {aide && (
          <a href={aide} target="_blank" rel="noopener noreferrer" className="ml-auto text-[11px] text-blue-700 underline underline-offset-2 hover:text-blue-900"
            title="Ouvre l'aide du wiki : dossiers du serveur, déplacer, corbeille, archiver dans la GED, désabonnement">
            Comment ça marche ?
          </a>
        )}
        <button type="button" onClick={onFermer} className={clsx('p-0.5 hover:text-gray-800', !aide && 'ml-auto')} aria-label="Masquer les dossiers"><X size={12} /></button>
      </div>
      <div className="lg:flex-1 lg:overflow-y-auto p-1.5 text-sm">
        <button type="button" onClick={() => onChoisir(null)}
          className={clsx('w-full text-left rounded-md px-2 py-1 mb-1 flex items-center gap-1.5', choisi ? 'hover:bg-gray-50 text-gray-700' : 'bg-blue-50 text-blue-800')}>
          <Mail size={14} /> Vue principale
        </button>
        {dossiers === null && <div className="p-2 text-xs text-gray-400 flex items-center gap-1"><Loader2 size={12} className="animate-spin" /> Chargement…</div>}
        {dossiers !== null && parBoite.length === 0 && (
          <p className="p-2 text-xs text-gray-400">Les dossiers du serveur apparaîtront après la prochaine relève.</p>
        )}
        {parBoite.map(({ boite, arbre }) => (
          <div key={boite.id} className="mb-2">
            {(parBoite.length > 1 || !compteId) && boites.length > 1 && (
              <div className="px-2 pt-1 pb-0.5 text-[11px] uppercase tracking-wide text-gray-400 truncate">{boite.libelle}</div>
            )}
            <ul>{arbre.map(n => ligne(n, 0))}</ul>
            <button type="button" onClick={() => void creer(boite.id)} disabled={geste}
              className="mt-0.5 ml-1 flex items-center gap-1 text-[11px] text-gray-500 hover:text-blue-700 disabled:text-gray-300"
              title="Créer un dossier à la racine de cette boîte, sur le serveur">
              {geste ? <Loader2 size={11} className="animate-spin" /> : <FolderPlus size={11} />} Nouveau dossier
            </button>
          </div>
        ))}
      </div>
      <p className="px-3 py-1.5 border-t border-gray-100 text-[11px] text-gray-400">
        Seuls les dossiers cochés sont relevés ; la réception et les indésirables le sont toujours.
      </p>
    </aside>
  )
}
