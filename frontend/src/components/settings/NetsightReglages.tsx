/**
 * Paramètres › Intégrations › NetSight (MATO) : l'adresse du serveur NetSight sur le réseau local, le site dont le NAS
 * est lu, et la clé de lecture générée dans NetSight pour Matothèque (chiffrée en base, jamais réaffichée).
 * Le relevé (comptes, groupes, partages et leurs droits) sert au Rangement pour proposer une arborescence et des lecteurs réseau.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Download, FileUp, Loader2, Trash2, Wifi } from 'lucide-react'
import { extractApiError } from '../../api'
import { netsightApi, type EtatNetsight, type ReglagesNetsight, type ReleveNetsight } from '../../api/netsight'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import SecretEnregistre from '../common/SecretEnregistre'

const sansBarre = (u: string) => u.trim().replace(/\/+$/, '')
const ADRESSE_EXEMPLE = 'http://192.168.…:8095'

const quand = (iso: string | null) => iso ? new Date(iso).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '—'

function Releve({ r }: { r: ReleveNetsight }) {
  return (
    <div className="rounded-md border border-gray-200 bg-gray-50 px-3 py-2 text-xs text-gray-700 flex flex-col gap-0.5">
      <div className="font-medium text-gray-800">
        Dernier relevé · {r.site_nom ?? 'site'}{r.hostname ? ` (${r.hostname})` : ''} · {r.source === 'import' ? 'fichier déposé' : 'lu dans NetSight'}
      </div>
      <div>Relevé par le proxy le {quand(r.releve_le)} · reçu le {quand(r.recu_le)}</div>
      {r.actif
        ? <div>{r.nb_comptes ?? '?'} comptes · {r.nb_groupes ?? '?'} groupes · {r.nb_partages} partages
          {r.nb_alertes !== null && <> · <span className={r.nb_alertes ? 'text-amber-700' : 'text-emerald-700'}>{r.nb_alertes} alerte{r.nb_alertes > 1 ? 's' : ''} au diagnostic</span></>}</div>
        : <div className="text-amber-700">{r.raison ?? 'Le module « comptes et droits » n\'est pas actif sur le proxy de ce site.'}</div>}
    </div>
  )
}

export default function NetsightReglages() {
  const toast = useToast()
  const [r, setR] = useState<ReglagesNetsight | null>(null)
  const [releve, setReleve] = useState<ReleveNetsight | null>(null)
  const [url, setUrl] = useState('')
  const [site, setSite] = useState('')
  const [cle, setCle] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [essai, setEssai] = useState<{ ok: boolean; message: string } | null>(null)
  const fichier = useRef<HTMLInputElement>(null)

  const poser = useCallback((e: EtatNetsight) => {
    setR(e.reglages); setReleve(e.dernier_releve)
    if (e.reglages) { setUrl(e.reglages.url); setSite(String(e.reglages.site_id)) }
  }, [])
  useEffect(() => { netsightApi.reglages().then(poser).catch(e => toast.error(extractApiError(e))) }, [poser, toast])

  const agir = async (fn: () => Promise<void>) => {
    setOccupe(true)
    try { await fn() } catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(false) }
  }
  const tester = async () => { const t = await netsightApi.tester(); setEssai(t); setR(t.reglages) }
  const enregistrer = () => agir(async () => {
    poser(await netsightApi.regler({ url: url.trim(), site_id: Number(site), ...(cle.trim() ? { cle: cle.trim() } : {}) }))
    setCle(''); setEssai(null)
    toast.success('Réglage enregistré')
    await tester()
  })
  const relever = () => agir(async () => {
    const res = await netsightApi.relever()
    setReleve(res.releve); setEssai(null)
    poser(await netsightApi.reglages())
    toast.success(res.nouveau ? 'Relevé enregistré' : 'Rien de nouveau : le NAS n\'a pas changé depuis le dernier relevé')
  })
  const importer = (f: File | undefined) => { if (f) void agir(async () => {
    const res = await netsightApi.importer(f)
    setReleve(res.releve)
    toast.success(res.nouveau ? 'Relevé importé' : 'Ce fichier est identique au dernier relevé')
  }) }
  const oublier = () => agir(async () => {
    if (!await confirmerTexte('Oublier NetSight ?\nL\'adresse et la clé de lecture sont effacées ici ; les relevés déjà reçus restent. Rien n\'est touché dans NetSight.', 'Oublier')) return
    await netsightApi.oublier()
    setR(null); setUrl(''); setSite(''); setCle(''); setEssai(null)
  })

  const champ = 'border border-gray-200 rounded-md px-2 py-1.5 text-sm min-w-0'
  const second = 'flex items-center gap-1 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50'
  // La clé enregistrée ne part jamais vers une autre adresse que celle saisie avec elle.
  const ailleurs = !!r && !!url.trim() && sansBarre(url) !== r.url
  const siteOk = /^\d+$/.test(site.trim()) && Number(site) >= 1
  const complet = !!url.trim() && siteOk && !!(cle.trim() || (r?.cle_definie && !ailleurs))

  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="text-xs text-gray-500 leading-relaxed">
        Matothèque ne lit jamais le NAS elle-même : c'est <strong>NetSight</strong> qui relève les comptes, les groupes et
        les droits des partages, et Matothèque les lui demande en lecture seule. Dans NetSight ›
        <em> Paramètres › Intégrations › Lecture par Matothèque</em>, choisis le site du NAS et génère la clé ; saisis-la ici
        avec le <strong>numéro du site</strong> (affiché à côté de la clé). Le Rangement s'en sert pour proposer une
        arborescence, les lecteurs réseau et les droits par groupe.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-[1fr_8rem] gap-2">
        <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Adresse de NetSight</span>
          <input value={url} onChange={e => setUrl(e.target.value)} placeholder={ADRESSE_EXEMPLE} autoComplete="off" className={champ} /></label>
        <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Numéro du site</span>
          <input value={site} onChange={e => setSite(e.target.value)} inputMode="numeric" placeholder="ex. 3" autoComplete="off" className={champ} /></label>
        <label className="flex flex-col gap-0.5 sm:col-span-2"><span className="text-xs font-medium text-gray-600">Clé de lecture</span>
          <input type="password" value={cle} onChange={e => setCle(e.target.value)} autoComplete="new-password" className={champ} />
          {ailleurs ? <span className="text-xs text-amber-700">Adresse changée : ressaisis la clé de lecture.</span>
            : <SecretEnregistre defini={r?.cle_definie} />}</label>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => void enregistrer()} disabled={occupe || !complet}
          className="text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">Enregistrer</button>
        {r && <button type="button" onClick={() => void agir(tester)} disabled={occupe} className={second}>
          {occupe ? <Loader2 size={12} className="animate-spin" /> : <Wifi size={12} />} Tester</button>}
        {r && <button type="button" onClick={() => void relever()} disabled={occupe} className={second}><Download size={12} /> Relever maintenant</button>}
        <button type="button" onClick={() => fichier.current?.click()} disabled={occupe} className={second} title="Le JSON téléchargé depuis NetSight (route export-droits), quand NetSight est arrêté">
          <FileUp size={12} /> Déposer un relevé JSON</button>
        <input ref={fichier} type="file" accept="application/json,.json" className="hidden" aria-label="Relevé JSON"
          onChange={e => { importer(e.target.files?.[0]); e.target.value = '' }} />
        {r && <button type="button" onClick={() => void oublier()} disabled={occupe} className={`${second} text-red-700`}><Trash2 size={12} /> Oublier</button>}
      </div>
      {essai && <p role="status" className={`text-xs ${essai.ok ? 'text-emerald-700' : r?.dernier_etat === 'injoignable' ? 'text-amber-700' : 'text-red-700'}`}>{essai.message}</p>}
      {!essai && r?.dernier_etat === 'ok' && <p className="text-xs text-emerald-700">Connecté à NetSight.</p>}
      {!essai && r?.dernier_etat && r.dernier_etat !== 'ok' && <p className="text-xs text-amber-700">Dernier essai ({quand(r.dernier_essai)}) : {r.dernier_etat}.</p>}
      {releve && <Releve r={releve} />}
    </div>
  )
}
