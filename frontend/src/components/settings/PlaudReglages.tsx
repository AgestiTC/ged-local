/**
 * Paramètres › Intégrations › PLAUD : l'adresse d'OpenPlaud sur le réseau local, sa clé d'API en lecture seule
 * (chiffrée, jamais réaffichée) et le rythme. Rien n'est jamais écrit dans OpenPlaud.
 */
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Loader2, Trash2, Wifi } from 'lucide-react'
import { extractApiError } from '../../api'
import { plaudApi, type EtatPlaud, type ReglagesPlaud, type ReglagesPlaudEnvoi } from '../../api/plaud'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import Interrupteur from '../common/Interrupteur'
import SecretEnregistre from '../common/SecretEnregistre'

const DEFAUT: ReglagesPlaudEnvoi = { url: '', actif: true, intervalle_minutes: 15 }

export default function PlaudReglages() {
  const toast = useToast()
  const [r, setR] = useState<ReglagesPlaud | null>(null)
  const [voxtral, setVoxtral] = useState(true)
  const [f, setF] = useState<ReglagesPlaudEnvoi>(DEFAUT)
  const [cle, setCle] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [essai, setEssai] = useState<{ ok: boolean; message: string } | null>(null)

  const poser = useCallback((e: EtatPlaud) => {
    setR(e.reglages); setVoxtral(e.voxtral)
    if (e.reglages) setF({ url: e.reglages.url, actif: e.reglages.actif, intervalle_minutes: e.reglages.intervalle_minutes })
  }, [])
  useEffect(() => { plaudApi.reglages().then(poser).catch(e => toast.error(extractApiError(e))) }, [poser, toast])

  const agir = async (fn: () => Promise<void>) => {
    setOccupe(true)
    try { await fn() } catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(false) }
  }
  const tester = async () => { const t = await plaudApi.tester(); setEssai(t); setR(t.reglages) }
  const enregistrer = () => agir(async () => {
    poser(await plaudApi.regler({ ...f, url: f.url.trim(), ...(cle.trim() ? { cle: cle.trim() } : {}) }))
    setCle(''); setEssai(null)
    toast.success('Réglage enregistré')
    await tester()
  })
  const oublier = () => agir(async () => {
    if (!await confirmerTexte("Oublier OpenPlaud ?\nL'adresse et la clé sont effacées. Les enregistrements déjà reçus restent.", 'Oublier')) return
    await plaudApi.oublier()
    setR(null); setF(DEFAUT); setCle(''); setEssai(null)
  })
  const champ = 'border border-gray-200 rounded-md px-2 py-1.5 text-sm min-w-0'
  const second = 'flex items-center gap-1 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50'
  // La clé enregistrée ne part jamais vers une autre adresse que celle pour laquelle elle a été saisie.
  const ailleurs = !!r && f.url.trim().replace(/\/+$/, '') !== r.url

  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="text-xs text-gray-500 leading-relaxed">
        Matothèque lit les enregistrements reçus par OpenPlaud, sans passer par Internet et sans rien y écrire. Crée une clé
        d'API dans les réglages d'OpenPlaud, puis colle-la ici. Les réunions arrivent
        dans <Link to="/plaud" className="text-blue-600 underline">PLAUD</Link>.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Adresse d'OpenPlaud</span>
          <input value={f.url} onChange={e => setF({ ...f, url: e.target.value })} placeholder="http://192.168.…:3002" autoComplete="off" className={champ} /></label>
        <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Chercher du nouveau</span>
          <select value={f.intervalle_minutes} onChange={e => setF({ ...f, intervalle_minutes: Number(e.target.value) })} className={`${champ} bg-white`}>
            {Array.from(new Set([5, 15, 60, 240, 0, f.intervalle_minutes])).map(m =>
              <option key={m} value={m}>{m ? `Toutes les ${m} minutes` : 'Seulement à la demande'}</option>)}
          </select></label>
        <label className="flex flex-col gap-0.5 sm:col-span-2"><span className="text-xs font-medium text-gray-600">Clé d'API</span>
          <input type="password" value={cle} onChange={e => setCle(e.target.value)} autoComplete="new-password" className={champ} />
          {ailleurs ? <span className="text-xs text-amber-700">Nouvelle adresse : ressaisis la clé.</span> : <SecretEnregistre defini={r?.cle_definie} />}</label>
      </div>
      <div className="flex items-center gap-2 text-xs">
        <Interrupteur actif={f.actif} libelle="Synchronisation automatique" onChange={v => setF({ ...f, actif: v })} />
        Synchronisation automatique (sans bruit quand PC-GAME est éteint)
      </div>
      {!voxtral && <p className="text-xs text-amber-700">La transcription locale (Voxtral) n'est pas réglée : un enregistrement sans transcription dans OpenPlaud restera sans texte.</p>}
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => void enregistrer()} disabled={occupe || !f.url.trim() || !(cle.trim() || (r?.cle_definie && !ailleurs))}
          className="text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">Enregistrer</button>
        {r && <button type="button" onClick={() => void agir(tester)} disabled={occupe} className={second}>
          {occupe ? <Loader2 size={12} className="animate-spin" /> : <Wifi size={12} />} Tester</button>}
        {r && <button type="button" onClick={() => void oublier()} disabled={occupe} className={`${second} text-red-700`}><Trash2 size={12} /> Oublier</button>}
      </div>
      {essai && <p role="status" className={`text-xs ${essai.ok ? 'text-emerald-700' : r?.dernier_etat === 'injoignable' ? 'text-amber-700' : 'text-red-700'}`}>{essai.message}</p>}
    </div>
  )
}
