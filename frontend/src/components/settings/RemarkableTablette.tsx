/**
 * Paramètres › Intégrations › reMarkable : l'adresse Wi-Fi de la tablette, son mot de passe SSH (chiffré,
 * jamais réaffiché) et le rythme des essais. Réseau local seulement ; la synchronisation ne fait que lire.
 */
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Loader2, Trash2, Wifi } from 'lucide-react'
import { extractApiError } from '../../api'
import { remarkableApi, type AppareilRemarkable, type AppareilReglage, type EssaiTablette } from '../../api/remarkable'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import Interrupteur from '../common/Interrupteur'
import SecretEnregistre from '../common/SecretEnregistre'

const DEFAUT: AppareilReglage = { nom: 'reMarkable 2', adresse: '', port: 22, actif: true, intervalle_minutes: 30 }

export default function RemarkableTablette() {
  const toast = useToast()
  const [a, setA] = useState<AppareilRemarkable | null>(null)
  const [f, setF] = useState<AppareilReglage>(DEFAUT)
  const [mdp, setMdp] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [essai, setEssai] = useState<EssaiTablette | null>(null)

  const poser = useCallback((x: AppareilRemarkable | null) => {
    setA(x)
    if (x) setF({ nom: x.nom, adresse: x.adresse, port: x.port, actif: x.actif, intervalle_minutes: x.intervalle_minutes })
  }, [])
  useEffect(() => { remarkableApi.appareil().then(poser).catch(e => toast.error(extractApiError(e))) }, [poser, toast])

  const agir = async (fn: () => Promise<void>) => {
    setOccupe(true)
    try { await fn() } catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(false) }
  }
  const essayer = async () => { const r = await remarkableApi.tester(); setEssai(r); setA(r.appareil) }
  const enregistrer = () => agir(async () => {
    poser(await remarkableApi.regler({ ...f, adresse: f.adresse.trim(), ...(mdp.trim() ? { mot_de_passe: mdp.trim() } : {}) }))
    setMdp(''); setEssai(null)
    toast.success('Tablette enregistrée')
  })
  const oublierCle = () => agir(async () => {
    if (!await confirmerTexte("Accepter cette tablette ?\nÀ faire seulement si tu l'as remplacée, réinitialisée ou mise à jour. Sinon, un autre appareil a peut-être pris son adresse.", 'Accepter')) return
    await remarkableApi.oublierCle()
    await essayer()
  })
  const oublier = () => agir(async () => {
    if (!await confirmerTexte('Oublier cette tablette ?\nSon adresse et son mot de passe sont effacés. Les notes déjà copiées restent.', 'Oublier')) return
    await remarkableApi.oublier()
    setA(null); setF(DEFAUT); setMdp(''); setEssai(null)
  })
  const champ = 'border border-gray-200 rounded-md px-2 py-1.5 text-sm'
  const second = 'flex items-center gap-1 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50'

  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="text-xs text-gray-500 leading-relaxed">
        Matothèque copie les notes par le Wi-Fi de la maison, sans passer par Internet et sans rien modifier sur la tablette.
        Seul le bouton « Envoyer sur la reMarkable » d'une fiche de la GED y ajoute un document, après confirmation.
        L'adresse et le mot de passe s'affichent sur la reMarkable 2, dans <strong>Réglages › Aide › Copyrights et licences</strong>,
        en bas de la page « GPLv3 Compliance ». Sur les versions récentes, l'accès par le Wi-Fi est coupé d'origine : branche-la une fois
        en USB à un ordinateur et lance <code className="bg-gray-100 px-1 rounded [overflow-wrap:anywhere]">ssh root@10.11.99.1 "rm-ssh-over-wlan on"</code>. Les notes arrivent dans <Link to="/remarkable" className="text-blue-600 underline">REMARKABLE</Link>.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Nom</span>
          <input value={f.nom} onChange={e => setF({ ...f, nom: e.target.value })} className={champ} /></label>
        <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Adresse sur le Wi-Fi</span>
          <input value={f.adresse} onChange={e => setF({ ...f, adresse: e.target.value })} placeholder="192.168.…" autoComplete="off" className={champ} /></label>
        <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Mot de passe SSH</span>
          <input type="password" value={mdp} onChange={e => setMdp(e.target.value)} autoComplete="new-password" className={champ} />
          <SecretEnregistre defini={a?.mot_de_passe_defini} /></label>
        <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Chercher la tablette</span>
          <select value={f.intervalle_minutes} onChange={e => setF({ ...f, intervalle_minutes: Number(e.target.value) })} className={`${champ} bg-white`}>
            {Array.from(new Set([10, 30, 60, 240, 0, f.intervalle_minutes])).map(m =>
              <option key={m} value={m}>{m ? `Toutes les ${m} minutes` : 'Seulement à la demande'}</option>)}
          </select></label>
      </div>
      <div className="flex items-center gap-2 text-xs">
        <Interrupteur actif={f.actif} libelle="Synchronisation automatique" onChange={v => setF({ ...f, actif: v })} />
        Synchronisation automatique (sans bruit quand la tablette est en veille)
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => void enregistrer()} disabled={occupe || !f.adresse.trim() || !f.nom.trim() || !(a?.mot_de_passe_defini || mdp.trim())}
          className="text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">Enregistrer</button>
        {a && <button type="button" onClick={() => void agir(essayer)} disabled={occupe} className={second}>
          {occupe ? <Loader2 size={12} className="animate-spin" /> : <Wifi size={12} />} Tester</button>}
        {a && <button type="button" onClick={() => void oublier()} disabled={occupe} className={`${second} text-red-700`}><Trash2 size={12} /> Oublier</button>}
      </div>
      {essai && (
        <p role="status" className={`text-xs ${essai.ok ? 'text-emerald-700' : essai.en_veille ? 'text-amber-700' : 'text-red-700'}`}>
          {essai.message}
          {essai.cle_changee && <> <button type="button" onClick={() => void oublierCle()} className="underline">C'est bien ma tablette</button></>}
        </p>
      )}
    </div>
  )
}
