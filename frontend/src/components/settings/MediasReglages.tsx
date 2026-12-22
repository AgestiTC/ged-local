/**
 * Paramètres › Intégrations › Recherche de médias : l'adresse de lycostorrent sur le réseau local et sa clé d'API
 * (créée dans lycostorrent, Paramètres › API). La clé est chiffrée en base et jamais réaffichée.
 */
import { useCallback, useEffect, useState } from 'react'
import { Loader2, Trash2, Wifi } from 'lucide-react'
import { extractApiError } from '../../api'
import { mediasApi, type EtatLyco, type ReglagesLyco } from '../../api/medias'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import SecretEnregistre from '../common/SecretEnregistre'

const sansBarre = (u: string) => u.trim().replace(/\/+$/, '')
const ADRESSE_EXEMPLE = 'http://192.168.…:5002'

export default function MediasReglages() {
  const toast = useToast()
  const [r, setR] = useState<ReglagesLyco | null>(null)
  const [url, setUrl] = useState('')
  const [cle, setCle] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [essai, setEssai] = useState<{ ok: boolean; message: string } | null>(null)

  const poser = useCallback((e: EtatLyco) => { setR(e.reglages); if (e.reglages) setUrl(e.reglages.url) }, [])
  useEffect(() => { mediasApi.reglages().then(poser).catch(e => toast.error(extractApiError(e))) }, [poser, toast])

  const agir = async (fn: () => Promise<void>) => {
    setOccupe(true)
    try { await fn() } catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(false) }
  }
  const tester = async () => { const t = await mediasApi.tester(); setEssai(t); setR(t.reglages) }
  const enregistrer = () => agir(async () => {
    poser(await mediasApi.regler({ url: url.trim(), ...(cle.trim() ? { cle: cle.trim() } : {}) }))
    setCle(''); setEssai(null)
    toast.success('Réglage enregistré')
    await tester()
  })
  const oublier = () => agir(async () => {
    if (!await confirmerTexte('Oublier lycostorrent ?\nL\'adresse et la clé d\'API sont effacées ici. Rien n\'est touché dans lycostorrent.', 'Oublier')) return
    await mediasApi.oublier()
    setR(null); setUrl(''); setCle(''); setEssai(null)
  })

  const champ = 'border border-gray-200 rounded-md px-2 py-1.5 text-sm min-w-0'
  const second = 'flex items-center gap-1 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50'
  // La clé enregistrée ne part jamais vers une autre adresse que celle saisie avec elle.
  const ailleurs = !!r && !!url.trim() && sansBarre(url) !== r.url
  const complet = !!url.trim() && !!(cle.trim() || (r?.cle_definie && !ailleurs))

  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="text-xs text-gray-500 leading-relaxed">
        Matothèque cherche des médias par lycostorrent (sans passer elle-même par Internet : c'est lycostorrent qui interroge
        ses indexeurs, après ta confirmation). Elle s'y identifie par une <strong>clé d'API</strong> qui lui est propre : crée-la dans
        lycostorrent (Paramètres › API, une ligne par appli), puis colle-la ici. Si elle est refusée, régénère-la au même endroit.
      </p>
      <div className="grid grid-cols-1 gap-2">
        <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Adresse de lycostorrent</span>
          <input value={url} onChange={e => setUrl(e.target.value)} placeholder={ADRESSE_EXEMPLE} autoComplete="off" className={champ} /></label>
        <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Clé d'API</span>
          <input type="password" value={cle} onChange={e => setCle(e.target.value)} autoComplete="new-password" className={champ} />
          {ailleurs ? <span className="text-xs text-amber-700">Adresse changée : ressaisis la clé d'API.</span>
            : <SecretEnregistre defini={r?.cle_definie} />}</label>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => void enregistrer()} disabled={occupe || !complet}
          className="text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">Enregistrer</button>
        {r && <button type="button" onClick={() => void agir(tester)} disabled={occupe} className={second}>
          {occupe ? <Loader2 size={12} className="animate-spin" /> : <Wifi size={12} />} Tester</button>}
        {r && <button type="button" onClick={() => void oublier()} disabled={occupe} className={`${second} text-red-700`}><Trash2 size={12} /> Oublier</button>}
      </div>
      {essai && <p role="status" className={`text-xs ${essai.ok ? 'text-emerald-700' : r?.dernier_etat === 'injoignable' ? 'text-amber-700' : 'text-red-700'}`}>{essai.message}</p>}
      {!essai && r?.dernier_etat === 'ok' && <p className="text-xs text-emerald-700">Connecté à lycostorrent{r.nb_trackers !== null ? ` · ${r.nb_trackers} trackers` : ''}.</p>}
    </div>
  )
}
