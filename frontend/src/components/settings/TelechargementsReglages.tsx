/**
 * Paramètres › Intégrations › Téléchargements : l'adresse de SeedMover sur le réseau local et le compte avec
 * lequel Matothèque s'y connecte (mot de passe chiffré, jamais réaffiché). Matothèque est cliente de SeedMover :
 * elle ne fait que ce que l'écran de SeedMover permet déjà.
 */
import { useCallback, useEffect, useState } from 'react'
import { Loader2, Trash2, Wifi } from 'lucide-react'
import { extractApiError } from '../../api'
import { telechargementsApi, type EtatSeedMover, type ReglagesSeedMover } from '../../api/telechargements'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import SecretEnregistre from '../common/SecretEnregistre'

interface Formulaire { url: string; mode: 'compte' | 'jeton'; compte: string }
const DEFAUT: Formulaire = { url: '', mode: 'compte', compte: '' }
const sansBarre = (u: string) => u.trim().replace(/\/+$/, '')

export default function TelechargementsReglages() {
  const toast = useToast()
  const [r, setR] = useState<ReglagesSeedMover | null>(null)
  const [f, setF] = useState<Formulaire>(DEFAUT)
  const [secret, setSecret] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [essai, setEssai] = useState<{ ok: boolean; message: string } | null>(null)

  const poser = useCallback((e: EtatSeedMover) => {
    setR(e.reglages)
    if (e.reglages) setF({ url: e.reglages.url, mode: e.reglages.mode, compte: e.reglages.compte ?? '' })
  }, [])
  useEffect(() => { telechargementsApi.reglages().then(poser).catch(e => toast.error(extractApiError(e))) }, [poser, toast])

  const agir = async (fn: () => Promise<void>) => {
    setOccupe(true)
    try { await fn() } catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(false) }
  }
  const tester = async () => { const t = await telechargementsApi.tester(); setEssai(t); setR(t.reglages) }
  const enregistrer = () => agir(async () => {
    poser(await telechargementsApi.regler({
      url: f.url.trim(), mode: f.mode, compte: f.mode === 'compte' ? f.compte.trim() : null,
      ...(secret.trim() ? { secret: secret.trim() } : {}),
    }))
    setSecret(''); setEssai(null)
    toast.success('Réglage enregistré')
    await tester()
  })
  const oublier = () => agir(async () => {
    if (!await confirmerTexte('Oublier SeedMover ?\nL\'adresse, le compte et le mot de passe sont effacés ici. Rien n\'est touché dans SeedMover.', 'Oublier')) return
    await telechargementsApi.oublier()
    setR(null); setF(DEFAUT); setSecret(''); setEssai(null)
  })

  const champ = 'border border-gray-200 rounded-md px-2 py-1.5 text-sm min-w-0'
  const second = 'flex items-center gap-1 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50'
  // Le secret enregistré ne part jamais vers une autre adresse ni pour un autre compte que ceux saisis avec lui.
  const ailleurs = !!r && (sansBarre(f.url) !== r.url || f.mode !== r.mode
    || (f.mode === 'compte' && f.compte.trim() !== (r.compte ?? '')))
  const libelleSecret = f.mode === 'compte' ? 'Mot de passe' : 'Jeton d\'API'
  const complet = !!f.url.trim() && (f.mode === 'jeton' || !!f.compte.trim())
    && !!(secret.trim() || (r?.secret_defini && !ailleurs))

  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="text-xs text-gray-500 leading-relaxed">
        Matothèque suit et pilote les transferts de SeedMover (seedbox → NAS) sans passer par Internet. Elle s'y connecte
        comme tu le ferais dans ton navigateur : crée-lui de préférence un compte à part dans SeedMover.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        <label className="flex flex-col gap-0.5 sm:col-span-2"><span className="text-xs font-medium text-gray-600">Adresse de SeedMover</span>
          <input value={f.url} onChange={e => setF({ ...f, url: e.target.value })} placeholder="http://192.168.…:8780" autoComplete="off" className={champ} /></label>
        <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Connexion</span>
          <select value={f.mode} onChange={e => setF({ ...f, mode: e.target.value as Formulaire['mode'] })} className={`${champ} bg-white`}>
            <option value="compte">Compte et mot de passe</option>
            <option value="jeton">Jeton d'API (conseillé — SeedMover 0.16.0 ou plus)</option>
          </select></label>
        {f.mode === 'compte' && <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Compte</span>
          <input value={f.compte} onChange={e => setF({ ...f, compte: e.target.value })} autoComplete="off" className={champ} /></label>}
        <label className="flex flex-col gap-0.5 sm:col-span-2"><span className="text-xs font-medium text-gray-600">{libelleSecret}</span>
          <input type="password" value={secret} onChange={e => setSecret(e.target.value)} autoComplete="new-password" className={champ} />
          {ailleurs ? <span className="text-xs text-amber-700">Adresse ou compte changé : ressaisis le {libelleSecret.toLowerCase()}.</span>
            : <SecretEnregistre defini={r?.secret_defini} />}</label>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => void enregistrer()} disabled={occupe || !complet}
          className="text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">Enregistrer</button>
        {r && <button type="button" onClick={() => void agir(tester)} disabled={occupe} className={second}>
          {occupe ? <Loader2 size={12} className="animate-spin" /> : <Wifi size={12} />} Tester</button>}
        {r && <button type="button" onClick={() => void oublier()} disabled={occupe} className={`${second} text-red-700`}><Trash2 size={12} /> Oublier</button>}
      </div>
      {essai && <p role="status" className={`text-xs ${essai.ok ? 'text-emerald-700' : r?.dernier_etat === 'injoignable' ? 'text-amber-700' : 'text-red-700'}`}>{essai.message}</p>}
      {!essai && r?.dernier_etat === 'ok' && r.version && <p className="text-xs text-emerald-700">Connecté à SeedMover {r.version}.</p>}
    </div>
  )
}
