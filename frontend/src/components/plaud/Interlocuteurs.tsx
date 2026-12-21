/** Nommer les interlocuteurs d'un enregistrement : « Participant 2 » devient « Marie », partout (écran, GED, PDF). */
import { useState } from 'react'
import { Loader2, Users } from 'lucide-react'
import type { Locuteur } from './locuteurs'

const bouton = 'flex items-center gap-1 text-xs px-2 py-1.5 rounded-md border border-gray-300 hover:bg-gray-50 disabled:opacity-50'

export default function Interlocuteurs({ locuteurs, occupe, onEnregistrer }: {
  locuteurs: Locuteur[]; occupe: boolean; onEnregistrer: (noms: Record<string, string>) => Promise<void>
}) {
  const [edition, setEdition] = useState(false)
  const [noms, setNoms] = useState<Record<string, string>>({})
  if (!locuteurs.length) return null
  const ouvrir = () => { setNoms(Object.fromEntries(locuteurs.map(l => [l.cle, l.nom]))); setEdition(true) }
  const enregistrer = async () => { await onEnregistrer(noms); setEdition(false) }

  return (
    <section>
      <h3 className="text-sm font-semibold mb-1 flex items-center gap-1.5"><Users size={14} /> Interlocuteurs</h3>
      {edition ? (
        <form className="space-y-1.5" onSubmit={e => { e.preventDefault(); void enregistrer() }}>
          {locuteurs.map((l, i) => (
            <label key={l.cle} className="flex flex-wrap items-center gap-2 text-sm">
              <span className="w-32 shrink-0 text-gray-600 truncate" title={l.cle}>{l.cle}</span>
              <input value={noms[l.cle] ?? ''} onChange={e => setNoms(n => ({ ...n, [l.cle]: e.target.value }))} maxLength={80}
                autoFocus={i === 0} placeholder="Prénom ou nom" aria-label={`Nom pour ${l.cle}`}
                className="flex-1 min-w-[10rem] border border-gray-300 rounded-md px-2 py-1 text-sm bg-white" />
              <span className="text-xs text-gray-400">{l.prises} prise{l.prises > 1 ? 's' : ''}</span>
            </label>
          ))}
          <div className="flex gap-2 pt-1">
            <button type="submit" disabled={occupe} className={`${bouton} bg-teal-700 border-teal-700 text-white hover:bg-teal-800`}>
              {occupe ? <Loader2 size={13} className="animate-spin" /> : null} Enregistrer les noms</button>
            <button type="button" disabled={occupe} className={bouton} onClick={() => setEdition(false)}>Annuler</button>
          </div>
          <p className="text-xs text-gray-500">Un champ vide garde l'étiquette d'origine. La transcription n'est pas modifiée : on peut toujours corriger.</p>
        </form>
      ) : (
        <div className="flex flex-wrap items-center gap-1.5 text-sm">
          {locuteurs.map(l => (
            <span key={l.cle} className={`px-2 py-0.5 rounded-full border ${l.nom ? 'bg-teal-50 border-teal-200 text-teal-800' : 'bg-gray-50 border-gray-200 text-gray-600'}`}
              title={l.nom ? `${l.cle} · ${l.prises} prise(s) de parole` : `${l.prises} prise(s) de parole`}>{l.nom || l.cle}</span>
          ))}
          <button type="button" className={bouton} disabled={occupe} onClick={ouvrir}>Nommer les interlocuteurs</button>
        </div>
      )}
    </section>
  )
}
