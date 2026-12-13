/**
 * La correction proposée par l'IA, en différences à accepter une par une. Rien n'est retenu au départ :
 * on clique ce qu'on accepte, puis on applique.
 */
import { useMemo, useState } from 'react'
import { Check, X } from 'lucide-react'
import { clsx } from 'clsx'
import { appliquer, comparer } from '../../utils/differences'

// Un changement d'espaces ou de saut de ligne ne se verrait pas : on l'écrit.
const visible = (t: string) => (t.trim() ? t : t.replace(/\n/g, '↵').replace(/ /g, '␣'))

export default function DifferencesIA({ avant, propose, seconde = false, onAppliquer, onFermer }: {
  /** `seconde` : `propose` est l'autre lecture de la page, pas une correction. */
  avant: string; propose: string; seconde?: boolean; onAppliquer: (texte: string) => void; onFermer: () => void
}) {
  const morceaux = useMemo(() => comparer(avant, propose), [avant, propose])
  const rangs = useMemo(() => morceaux.flatMap((m, i) => (m.type === 'change' ? [i] : [])), [morceaux])
  const [ok, setOk] = useState<ReadonlySet<number>>(new Set())
  const basculer = (i: number) => setOk(s => { const n = new Set(s); if (!n.delete(i)) n.add(i); return n })

  if (!rangs.length) {
    return (
      <div className="border border-emerald-200 bg-emerald-50 rounded-lg p-3 text-sm flex items-center justify-between gap-2">
        <span>{seconde ? 'Les deux lectures sont identiques.' : "L'IA n'a rien à corriger sur cette page."}</span>
        <button type="button" onClick={onFermer} className="text-xs px-2 py-1 rounded border border-gray-300 bg-white">Fermer</button>
      </div>
    )
  }
  return (
    <div className="border border-violet-200 rounded-lg bg-white flex flex-col min-h-0">
      <div className="px-3 py-2 border-b border-violet-100 text-xs text-gray-600 flex flex-wrap items-center gap-2">
        <span className="flex-1 min-w-[12rem]">{seconde
          ? `${rangs.length} différence(s) avec la seconde lecture. Clique celles où elle a raison.`
          : `${rangs.length} correction(s) proposée(s). Clique celles que tu acceptes.`}</span>
        <button type="button" onClick={() => setOk(new Set(rangs))} className="underline">Tout accepter</button>
        {ok.size > 0 && <button type="button" onClick={() => setOk(new Set())} className="underline">Tout refuser</button>}
      </div>
      <div className="p-3 text-sm leading-relaxed whitespace-pre-wrap break-words overflow-y-auto max-h-[60vh]">
        {morceaux.map((m, i) => m.type === 'egal' ? <span key={i}>{m.texte}</span> : (
          <button key={i} type="button" aria-pressed={ok.has(i)} onClick={() => basculer(i)}
            aria-label={`Remplacer « ${visible(m.avant)} » par « ${visible(m.apres)} »`}
            className={clsx('inline rounded px-0.5 border text-left whitespace-pre-wrap',
              ok.has(i) ? 'border-emerald-500 bg-emerald-50' : 'border-dashed border-violet-400 bg-violet-50')}>
            {m.avant && <del className="text-red-700 opacity-80">{visible(m.avant)}</del>}
            {m.avant && m.apres && ' '}
            {m.apres && <ins className="text-emerald-700 no-underline font-medium">{visible(m.apres)}</ins>}
            {ok.has(i) && <Check size={11} className="inline ml-0.5 text-emerald-600" />}
          </button>
        ))}
      </div>
      <div className="px-3 py-2 border-t border-violet-100 flex justify-end gap-2">
        <button type="button" onClick={onFermer} className="text-xs px-3 py-1.5 rounded-md border border-gray-300 flex items-center gap-1"><X size={12} /> Ne rien changer</button>
        <button type="button" disabled={!ok.size} onClick={() => onAppliquer(appliquer(morceaux, ok))}
          className="text-xs px-3 py-1.5 rounded-md bg-violet-600 text-white disabled:opacity-50 flex items-center gap-1">
          <Check size={12} /> Appliquer ({ok.size})
        </button>
      </div>
    </div>
  )
}
