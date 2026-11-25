/**
 * Proposition de rangement d'un scan par l'IA (plan scans, phase 5.4)
 * ===================================================================
 * Ce que l'IA a reconnu, où elle propose de ranger, sous quel nom, avec quelle confiance et pourquoi.
 * L'IA LOCALE propose d'elle-même ; GECO donne un second avis sur demande (administrateur, bouton
 * « IA GECO » activé). Rien ne se range sans un clic sur « Confirmer » (ou « Modifier » puis Ranger).
 */
import { AlertTriangle, Check, Globe, Loader2, Pencil, RefreshCw, Sparkles, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { clsx } from 'clsx'
import type { ScanItem, ScanPropositionIA } from '../../api'
import {
  cheminCourt, confirmable, enAttenteIA, lienNouveauProfil, memeAvis, pourcent, texteReconnaissance,
} from '../../utils/scanProposition'

interface Props {
  item: ScanItem
  /** Administrateur ET bouton « IA GECO » activé : le second avis est proposé. */
  gecoPossible: boolean
  busy: boolean
  onConfirmer: (p: ScanPropositionIA) => void
  onModifier: (p: ScanPropositionIA) => void
  onIgnorer: () => void
  onReproposer: () => void
  onGeco: () => void
}

function Avis({ p, titre, accord, sure, busy, onConfirmer, onModifier }: {
  p: ScanPropositionIA; titre: string; accord?: boolean; sure?: boolean; busy: boolean
  onConfirmer: (p: ScanPropositionIA) => void; onModifier: (p: ScanPropositionIA) => void
}) {
  const reconnu = texteReconnaissance(p)
  return (
    <div className={clsx('rounded-md border p-2 text-sm', p.par === 'geco' ? 'border-amber-300 bg-amber-50/60' : 'border-violet-200 bg-violet-50/60')}>
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        {p.par === 'geco' ? <Globe size={13} className="text-amber-700" /> : <Sparkles size={13} className="text-violet-700" />}
        <strong className={p.par === 'geco' ? 'text-amber-900' : 'text-violet-900'}>{titre}</strong>
        {/* Sans profil, rien n'est rangeable : une confiance (0 %) n'aurait pas de sens. */}
        {p.profil_id
          ? <span className="text-gray-500" title={`Modèle : ${p.modele}`}>· confiance {pourcent(p.confiance)}</span>
          : <span className="text-gray-500" title={`Modèle : ${p.modele}`}>· à classer à la main</span>}
        {sure && <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800">sûre</span>}
        {p.accord_mots_cles && <span className="px-1.5 py-0.5 rounded bg-gray-100 text-gray-700" title="Les mots-clés du profil désignent le même profil">mots-clés d'accord</span>}
        {accord && <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800">les deux IA sont d'accord</span>}
      </div>
      {reconnu && <div className="mt-1 text-gray-800">Reconnu : <strong>{reconnu}</strong></div>}
      {p.profil_id ? (
        <div className="mt-0.5 text-gray-800">
          Ranger dans <strong>{cheminCourt(p.destination)}</strong>
          <span className="text-gray-500"> (profil {p.profil_nom})</span>
        </div>
      ) : (
        <div className="mt-0.5 text-gray-700">Aucun profil ne convient : choisis-en un avec « Modifier ».</div>
      )}
      {p.nom && (
        <div className="mt-0.5 text-gray-800 break-all">
          Nom : <code className="text-xs bg-white px-1 rounded">{p.nom}</code>
          {p.nom_par === 'gabarit' && <span className="text-xs text-gray-500"> (selon le profil)</span>}
        </div>
      )}
      {p.tags.length > 0 && (
        <div className="mt-1">{p.tags.map(t => <span key={t} className="inline-block mr-1 px-1.5 py-0.5 bg-white rounded text-[11px] border border-gray-200">{t}</span>)}</div>
      )}
      {p.raison && <div className="mt-1 text-xs text-gray-600 italic">Pourquoi : {p.raison}</div>}
      {p.destination_rejetee && (
        <div className="mt-1 text-xs text-amber-800 flex items-center gap-1">
          <AlertTriangle size={12} /> L'IA visait « {cheminCourt(p.destination_rejetee)} », hors des dossiers du profil : ignoré.
        </div>
      )}
      {p.nouveau_profil && (
        <div className="mt-1 text-xs text-gray-700 flex flex-wrap items-center gap-1.5">
          <span>
            Suggestion : créer le profil <strong>{p.nouveau_profil.nom}</strong>
            {p.nouveau_profil.destination && <> → <code>{p.nouveau_profil.destination}</code></>}
          </span>
          <Link to={lienNouveauProfil(p.nouveau_profil)}
            className="px-2 py-0.5 rounded border border-gray-300 bg-white hover:bg-gray-50 text-gray-800">
            Créer ce profil
          </Link>
        </div>
      )}
      <div className="mt-2 flex flex-wrap gap-1.5">
        <button type="button" onClick={() => onConfirmer(p)} disabled={busy || !confirmable(p)}
          className="text-xs px-2.5 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 flex items-center gap-1">
          {busy ? <Loader2 size={12} className="animate-spin" /> : <Check size={12} />} Confirmer
        </button>
        <button type="button" onClick={() => onModifier(p)} disabled={busy}
          className="text-xs px-2.5 py-1 rounded-md border border-gray-300 bg-white hover:bg-gray-50 flex items-center gap-1">
          <Pencil size={12} /> Modifier
        </button>
      </div>
    </div>
  )
}

export default function PropositionScanIA({ item, gecoPossible, busy, onConfirmer, onModifier, onIgnorer, onReproposer, onGeco }: Props) {
  const local = item.proposition_ia?.local
  const geco = item.proposition_ia?.geco
  const accord = memeAvis(local, geco)
  const doublon = item.proposition_ia?.doublon
  return (
    <div className="space-y-2">
      {doublon && (
        <div role="status" className="rounded-md border border-amber-300 bg-amber-50 px-2 py-1.5 text-xs text-amber-900 flex flex-wrap items-center gap-1.5">
          <AlertTriangle size={13} />
          <span>
            Ce papier semble <strong>déjà présent</strong> ({pourcent(doublon.similarite)} de ressemblance) :
            <strong> {doublon.nom}</strong> <span className="text-amber-800">({cheminCourt(doublon.chemin)})</span>.
            Vérifiez avant de ranger ; si c'est le même, retirez ce scan de la boîte.
          </span>
          <Link to={`/ged?doc=${doublon.document_id}`} className="underline">voir l'autre</Link>
        </div>
      )}
      {enAttenteIA(item) && (
        <p className="text-xs text-violet-700 flex items-center gap-1.5"><Loader2 size={12} className="animate-spin" /> L'IA locale lit ce scan pour proposer un nom et un dossier…</p>
      )}
      {local && <Avis p={local} titre="Proposition de l'IA locale" sure={item.proposition_sure} accord={accord}
        busy={busy} onConfirmer={onConfirmer} onModifier={onModifier} />}
      {geco && <Avis p={geco} titre="Avis de GECO" accord={accord} busy={busy} onConfirmer={onConfirmer} onModifier={onModifier} />}
      <div className="flex flex-wrap gap-1.5 text-xs">
        {local && (
          <button type="button" onClick={onIgnorer} className="px-2 py-1 rounded-md text-gray-600 hover:bg-gray-100 flex items-center gap-1" title="Ranger à la main">
            <X size={12} /> Ignorer
          </button>
        )}
        <button type="button" onClick={onReproposer} disabled={busy} className="px-2 py-1 rounded-md text-gray-600 hover:bg-gray-100 flex items-center gap-1 disabled:opacity-50">
          <RefreshCw size={12} /> {local ? 'Reproposer' : 'Proposer'}
        </button>
        {gecoPossible && (
          <button type="button" onClick={onGeco} disabled={busy}
            className="px-2 py-1 rounded-md text-amber-800 hover:bg-amber-50 flex items-center gap-1 disabled:opacity-50"
            title="Envoie le texte de ce scan à l'IA externe GECO (confirmation demandée)">
            <Globe size={12} /> Demander l'avis de GECO
          </button>
        )}
      </div>
    </div>
  )
}
