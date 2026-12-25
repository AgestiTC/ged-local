/**
 * BoitesMail — Mes mails › Mes boîtes (`/mails/boites`, ouvert à tous) et Paramètres › Boîtes mail (admins)
 * (plan mails, étape 13, 25/11/2026 ; ouvert aux non-administrateurs le 29/11/2026). Seul l'encart
 * « Application Microsoft », un réglage système, reste réservé aux administrateurs.
 *
 * Reprend l'écran « Connecter ma boîte » de l'outil professionnel de Thomas : choisir son
 * fournisseur remplit serveurs, ports et chiffrement ; « Tester et connecter » n'enregistre la boîte
 * que si elle répond. Les boîtes sont personnelles. Une boîte chez un fournisseur extérieur est une
 * SORTIE INTERNET : elle est confirmée avant la première connexion.
 */
import { useCallback, useEffect, useState } from 'react'
import { Download, Inbox, Loader2, Plug, Trash2, Wifi } from 'lucide-react'
import { clsx } from 'clsx'
import { extractApiError, mailApi, systemApi, type FournisseurMail, type MailCompte } from '../../api'
import { useToast } from '../common/Toast'
import { useAuthStore } from '../../stores/authStore'
import { estAdmin } from '../../utils/acces'
import { confirmerTexte } from '../common/Confirmation'
import PartageBoite from './PartageBoite'

/** Début du refus 409 du serveur quand l'adresse est déjà connectée par un autre compte (routers/mail.py). */
const DEJA_CONNECTEE = 'Cette boîte est déjà connectée'

type Form = {
  fournisseur: string; libelle: string; adresse: string
  imap_hote: string; imap_port: string; imap_chiffrement: 'ssl' | 'starttls'; imap_verifier_tls: boolean
  identifiant: string; secret: string
  smtp_hote: string; smtp_port: string; smtp_chiffrement: 'ssl' | 'starttls'
  fenetre_jours: string
}

function depuis(f: FournisseurMail): Form {
  return {
    fournisseur: f.cle, libelle: f.cle === 'imap' ? '' : f.nom, adresse: '',
    imap_hote: f.imap_hote, imap_port: String(f.imap_port), imap_chiffrement: f.imap_chiffrement, imap_verifier_tls: true,
    identifiant: '', secret: '',
    smtp_hote: f.smtp_hote, smtp_port: String(f.smtp_port), smtp_chiffrement: f.smtp_chiffrement,
    fenetre_jours: '7',
  }
}

const CHIFFREMENTS = [{ v: 'ssl', l: 'SSL' }, { v: 'starttls', l: 'STARTTLS' }] as const

export default function BoitesMail() {
  // L'application Microsoft (Entra) est un réglage SYSTÈME : son encart n'est montré qu'aux administrateurs.
  const admin = useAuthStore(estAdmin)
  const toast = useToast()
  const [fournisseurs, setFournisseurs] = useState<FournisseurMail[]>([])
  const [comptes, setComptes] = useState<MailCompte[] | null>(null)
  const [indisponible, setIndisponible] = useState<string | null>(null)
  const [form, setForm] = useState<Form | null>(null)
  const [enCours, setEnCours] = useState<string | null>(null)

  const charger = useCallback(() => {
    mailApi.comptes().then(c => { setComptes(c); setIndisponible(null) })
      .catch(e => { setComptes([]); setIndisponible(extractApiError(e)) })
  }, [])
  useEffect(() => {
    mailApi.fournisseurs().then(setFournisseurs).catch(() => {})
    charger()
    // Retour de la connexion Microsoft (OAuth) : le serveur redirige ici avec le résultat.
    const p = new URLSearchParams(window.location.search)
    if (p.get('mail') === 'ok') toast.success('Boîte Microsoft connectée')
    if (p.get('mail_erreur')) toast.error(p.get('mail_erreur') as string)
    // Boîte commune : l'adresse choisie chez Microsoft est déjà connectée par quelqu'un d'autre → rien n'a été
    // enregistré ; proposer le partage, ou relancer la connexion avec l'accord explicite.
    const deja = p.get('mail_deja')
    if (deja) {
      void confirmerTexte(`${DEJA_CONNECTEE} par ${deja}. Demandez-lui de la partager avec vous (Mes boîtes › « Partager cette boîte ») : `
        + 'connectée deux fois, elle serait relevée et triée deux fois.\n\nConnecter quand même cette boîte une deuxième fois ? '
        + 'Vous repasserez par la page de connexion Microsoft.', 'Connecter quand même')
        .then(async oui => {
          if (!oui) return
          try { window.location.href = await mailApi.demarrerMicrosoft(true) } catch (e) { toast.error(extractApiError(e)) }
        })
    }
    if (p.has('mail') || p.has('mail_erreur') || p.has('mail_deja')) window.history.replaceState(null, '', window.location.pathname + window.location.hash)
  }, [charger, toast])

  const connecterMicrosoft = async () => {
    if (!await confirmerTexte('Vous allez être envoyé sur la page de connexion Microsoft pour autoriser Matothèque '
      + "à lire (et envoyer depuis) VOTRE boîte. Aucun mot de passe n'est stocké. Continuer ?")) return
    try { window.location.href = await mailApi.demarrerMicrosoft() } catch (e) { toast.error(extractApiError(e)) }
  }

  const choisi = fournisseurs.find(f => f.cle === form?.fournisseur)
  const maj = (champ: keyof Form, v: string | boolean) => setForm(f => f && ({ ...f, [champ]: v }))

  const connecter = async () => {
    if (!form) return
    if (!choisi?.local && !await confirmerTexte(
      `Matothèque va se connecter à ${form.imap_hote} par Internet pour lire cette boîte (et ${form.smtp_hote || 'aucun SMTP'} pour l'envoi).`
      + " Les mails restent dans la boîte ; rien n'est envoyé sans votre action. Continuer ?")) return
    setEnCours('nouveau')
    const corps = {
        fournisseur: form.fournisseur, libelle: form.libelle.trim() || form.adresse.trim(), adresse: form.adresse.trim(),
        imap_hote: form.imap_hote.trim(), imap_port: Number(form.imap_port), imap_chiffrement: form.imap_chiffrement,
        imap_verifier_tls: form.imap_verifier_tls, identifiant: form.identifiant.trim() || form.adresse.trim(),
        secret: form.secret,
        smtp_hote: form.smtp_hote.trim() || null, smtp_port: form.smtp_hote.trim() ? Number(form.smtp_port) : null,
        smtp_chiffrement: form.smtp_hote.trim() ? form.smtp_chiffrement : null,
        fenetre_jours: Number(form.fenetre_jours) || 7,
    }
    try {
      try {
        await mailApi.connecter(corps)
      } catch (e) {
        // Boîte commune, étape 4 : l'adresse est déjà connectée par quelqu'un d'autre → proposer le partage d'abord.
        const detail = extractApiError(e)
        if (!detail.startsWith(DEJA_CONNECTEE)) throw e
        if (!await confirmerTexte(`${detail}\n\nConnecter quand même cette boîte une deuxième fois ? Les deux connexions resteront indépendantes (tri, statuts et réglages séparés).`,
          'Connecter quand même')) return
        await mailApi.connecter({ ...corps, malgre_doublon: true })
      }
      toast.success('Boîte connectée')
      setForm(null)
      charger()
    } catch (e) { toast.error(extractApiError(e)) } finally { setEnCours(null) }
  }

  if (indisponible) return <p className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-md p-2">{indisponible}</p>
  if (comptes === null) return <p className="text-sm text-gray-400 flex items-center gap-1.5"><Loader2 size={14} className="animate-spin" /> Chargement…</p>

  const champ = (cle: keyof Form, label: string, type = 'text', aide = '') => (
    <label className="flex flex-col gap-0.5">
      <span className="text-xs font-medium text-gray-600">{label}</span>
      <input type={type} value={String(form?.[cle] ?? '')} placeholder={aide}
        autoComplete={type === 'password' ? 'new-password' : 'off'}
        onChange={e => maj(cle, e.target.value)}
        className="border border-gray-200 rounded-md px-2 py-1.5 bg-white text-sm" />
    </label>
  )

  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="text-xs text-gray-500 leading-relaxed">
        Matothèque lit les nouveaux mails (extrait, 7 jours), les trie par l'IA et pose la catégorie.
        Les mails restent dans votre boîte ; rien n'est envoyé sans votre action. Une boîte n'est
        visible que par vous, sauf si vous la partagez (« Partager cette boîte »).
      </p>

      {comptes.map(c => (
        <div key={c.id} className="border border-gray-200 rounded-lg p-3 flex flex-col gap-1.5">
          <div className="flex items-center gap-2 flex-wrap">
            <Inbox size={14} className="text-teal-600" />
            <span className="font-medium text-gray-800">{c.libelle}</span>
            <span className="text-xs text-gray-500 flex-1">{c.adresse}</span>
            <button type="button" disabled={enCours === c.id}
              onClick={async () => {
                setEnCours(c.id)
                try {
                  const r = await mailApi.tester(c.id)
                  if (r.ok) toast.success('Connexion réussie'); else toast.error(r.erreur ?? 'Connexion impossible')
                  charger()
                } catch (e) { toast.error(extractApiError(e)) } finally { setEnCours(null) }
              }}
              className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50">
              {enCours === c.id ? <Loader2 size={12} className="animate-spin" /> : <Wifi size={12} />} Tester
            </button>
            <button type="button"
              onClick={async () => {
                try {
                  const r = await mailApi.relever(c.id)
                  toast.success(r.deja ? 'Une relève est déjà en cours' : 'Relève lancée — les mails arrivent dans quelques instants')
                } catch (e) { toast.error(extractApiError(e)) }
              }}
              className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50">
              <Download size={12} /> Relever maintenant
            </button>
            <button type="button" aria-label={`Retirer la boîte ${c.libelle}`}
              onClick={async () => {
                if (!await confirmerTexte(`Retirer la boîte « ${c.libelle} » de Matothèque ? Rien n'est effacé chez le fournisseur.`)) return
                try { await mailApi.supprimer(c.id); charger() } catch (e) { toast.error(extractApiError(e)) }
              }}
              className="text-gray-400 hover:text-rose-600"><Trash2 size={14} /></button>
          </div>
          {c.erreur
            ? <p className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-md px-2 py-1">{c.erreur}</p>
            : <p className="text-[11px] text-gray-400">
                {c.resume.inbox ?? 0} mail(s) dans la boîte de réception · {c.resume.dossiers ?? 0} dossier(s)
                {c.smtp_hote ? ' · envoi configuré' : ' · lecture seule'}
                {c.derniere_releve ? ` · relevée le ${new Date(c.derniere_releve).toLocaleString('fr-FR')}`
                  : c.verifie_le ? ` · vérifiée le ${new Date(c.verifie_le).toLocaleString('fr-FR')}` : ''}
              </p>}
          <SignatureBoite compte={c} onEnregistre={charger} />
          <TraitementAutoBoite compte={c} onEnregistre={charger} />
          <PartageBoite compteId={c.id} libelle={c.libelle} />
        </div>
      ))}

      <div className="flex flex-col gap-2">
        <span className="text-xs font-semibold text-gray-600">Connecter une boîte — choisissez le fournisseur</span>
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-1.5">
          {fournisseurs.map(f => (
            <button key={f.cle} type="button" onClick={() => setForm(depuis(f))}
              className={clsx('text-xs px-2 py-1.5 rounded-md border text-center',
                form?.fournisseur === f.cle ? 'border-teal-500 bg-teal-50 text-teal-800' : 'border-gray-200 hover:bg-gray-50 text-gray-700')}>
              {f.nom}
            </button>
          ))}
        </div>
      </div>

      {form && choisi && (
        choisi.oauth ? (
          <div className="border border-sky-200 bg-sky-50/40 rounded-lg p-3 flex flex-col gap-2">
            <p className="text-xs text-gray-600 leading-relaxed">
              <strong>{choisi.nom}</strong> se connecte par <strong>OAuth</strong> : vous vous identifiez chez
              Microsoft, vous autorisez Matothèque, vous revenez ici. Aucun mot de passe n'est stocké.
            </p>
            <button type="button" onClick={connecterMicrosoft}
              className="self-start flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md bg-sky-600 text-white hover:bg-sky-700">
              <Plug size={13} /> Connecter ma boîte Microsoft 365
            </button>
          </div>
        ) : (
          <div className="border border-teal-200 bg-teal-50/30 rounded-lg p-3 flex flex-col gap-3">
            {choisi.mot_de_passe_application && (
              <p className="text-xs text-sky-800 bg-sky-50 border border-sky-200 rounded-md p-2">
                {choisi.nom} demande un <strong>mot de passe d'application</strong> (et non votre mot de passe
                habituel).{choisi.aide && <> Le créer : <a href={choisi.aide} target="_blank" rel="noopener noreferrer" className="underline">{choisi.aide}</a></>}
              </p>
            )}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {champ('adresse', 'Adresse de la boîte', 'email', 'moi@exemple.fr')}
              {champ('libelle', 'Nom affiché', 'text', 'Perso, Travail…')}
            </div>
            <p className="text-xs font-semibold text-gray-600">Boîte IMAP</p>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {champ('imap_hote', 'Serveur IMAP', 'text', 'imap.exemple.fr')}
              {champ('imap_port', 'Port', 'number')}
              <label className="flex flex-col gap-0.5">
                <span className="text-xs font-medium text-gray-600">Chiffrement</span>
                <select value={form.imap_chiffrement} onChange={e => maj('imap_chiffrement', e.target.value)}
                  className="border border-gray-200 rounded-md px-2 py-1.5 bg-white text-sm">
                  {CHIFFREMENTS.map(c => <option key={c.v} value={c.v}>{c.l}</option>)}
                </select>
              </label>
              {champ('identifiant', "Identifiant (souvent l'adresse)", 'text')}
              {champ('secret', 'Mot de passe', 'password')}
              <label className="flex items-center gap-1.5 text-xs text-gray-600 self-end pb-2">
                <input type="checkbox" checked={form.imap_verifier_tls} onChange={e => maj('imap_verifier_tls', e.target.checked)} />
                vérifier le certificat
              </label>
            </div>
            <p className="text-xs font-semibold text-gray-600">Envoi (SMTP de la boîte — facultatif)</p>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {champ('smtp_hote', 'Serveur SMTP', 'text', 'smtp.exemple.fr')}
              {champ('smtp_port', 'Port', 'number')}
              <label className="flex flex-col gap-0.5">
                <span className="text-xs font-medium text-gray-600">Chiffrement</span>
                <select value={form.smtp_chiffrement} onChange={e => maj('smtp_chiffrement', e.target.value)}
                  className="border border-gray-200 rounded-md px-2 py-1.5 bg-white text-sm">
                  {CHIFFREMENTS.map(c => <option key={c.v} value={c.v}>{c.l}</option>)}
                </select>
              </label>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {champ('fenetre_jours', 'Relever les N derniers jours', 'number')}
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              <button type="button" onClick={connecter}
                disabled={enCours === 'nouveau' || !form.adresse.trim() || !form.imap_hote.trim() || !form.secret}
                className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md bg-teal-600 text-white hover:bg-teal-700 disabled:bg-gray-200 disabled:text-gray-400">
                {enCours === 'nouveau' ? <Loader2 size={13} className="animate-spin" /> : <Plug size={13} />} Tester et connecter
              </button>
              <button type="button" onClick={() => setForm(null)} className="text-xs px-3 py-1.5 rounded-md border border-gray-200">Annuler</button>
              <span className="text-[11px] text-gray-400">Les identifiants sont chiffrés sur le serveur et jamais renvoyés au navigateur.</span>
            </div>
          </div>
        )
      )}

      {admin && <ApplicationMicrosoft />}
    </div>
  )
}

/** Réglage ADMINISTRATEUR, une seule fois : l'application déclarée chez Microsoft (Entra). Les
 *  utilisateurs n'en ont pas besoin — ils cliquent « Connecter ma boîte Microsoft 365 ». */
function ApplicationMicrosoft() {
  const toast = useToast()
  const [v, setV] = useState({ ms_oauth_client_id: '', ms_oauth_tenant: '', ms_oauth_client_secret: '' })
  const [secretDefini, setSecretDefini] = useState(false)
  const charger = () => systemApi.getConfig().then(c => {
    const conf = c as unknown as Record<string, { valeur?: string; defini?: boolean } | undefined>
    setV({ ms_oauth_client_id: conf.ms_oauth_client_id?.valeur ?? '', ms_oauth_tenant: conf.ms_oauth_tenant?.valeur ?? '',
           ms_oauth_client_secret: '' })
    setSecretDefini(Boolean(conf.ms_oauth_client_secret?.defini))
  }).catch(() => {})
  return (
    <details className="text-xs border-t border-gray-100 pt-2" onToggle={e => { if ((e.target as HTMLDetailsElement).open) charger() }}>
      <summary className="cursor-pointer font-medium text-gray-600">Application Microsoft (administrateur, une seule fois)</summary>
      <div className="mt-2 grid grid-cols-1 sm:grid-cols-3 gap-2">
        {([
          ['ms_oauth_client_id', "ID d'application (client)", 'text'],
          ['ms_oauth_tenant', "ID de l'annuaire (ou organizations)", 'text'],
          ['ms_oauth_client_secret', secretDefini ? 'Secret client (enregistré)' : 'Secret client', 'password'],
        ] as const).map(([cle, label, type]) => (
          <label key={cle} className="flex flex-col gap-0.5">
            <span className="text-gray-500">{label}</span>
            <input type={type} value={v[cle]} autoComplete={type === 'password' ? 'new-password' : 'off'}
              placeholder={cle === 'ms_oauth_client_secret' && secretDefini ? 'laisser vide pour conserver' : ''}
              onChange={e => setV(x => ({ ...x, [cle]: e.target.value }))}
              className="border border-gray-200 rounded-md px-2 py-1.5 text-sm" />
          </label>
        ))}
      </div>
      <p className="mt-1 text-gray-400">Adresse de redirection à déclarer chez Microsoft : https://&lt;votre domaine&gt;/api/mail/oauth/microsoft/callback (déduite de la connexion SSO).</p>
      <button type="button"
        onClick={async () => {
          try {
            await systemApi.updateConfig({ ms_oauth_client_id: v.ms_oauth_client_id.trim(),
              ms_oauth_tenant: v.ms_oauth_tenant.trim() || 'organizations',
              ms_oauth_client_secret: v.ms_oauth_client_secret } as never)
            toast.success('Application Microsoft enregistrée')
            charger()
          } catch (e) { toast.error(extractApiError(e)) }
        }}
        className="mt-2 text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700">Enregistrer</button>
    </details>
  )
}

/** Signature ajoutée sous les réponses envoyées (ou mises en brouillon) depuis cette boîte (décision R-1).
 *  Vide = le nom de la personne connectée. */
function SignatureBoite({ compte, onEnregistre }: { compte: MailCompte; onEnregistre: () => void }) {
  const toast = useToast()
  const [valeur, setValeur] = useState(compte.signature ?? '')
  const [enCours, setEnCours] = useState(false)
  const modifiee = valeur !== (compte.signature ?? '')
  return (
    <details className="text-xs">
      <summary className="cursor-pointer text-gray-600">
        Signature des réponses{compte.signature ? '' : ' — non réglée (votre nom sera utilisé)'}
      </summary>
      <div className="mt-1.5 flex flex-col gap-1.5">
        <textarea value={valeur} onChange={e => setValeur(e.target.value)} rows={3} maxLength={2000}
          aria-label={`Signature de la boîte ${compte.libelle}`} placeholder={'Prénom NOM\nSociété — téléphone'}
          className="border border-gray-200 rounded-md px-2 py-1.5 text-sm" />
        <button type="button" disabled={!modifiee || enCours}
          onClick={async () => {
            setEnCours(true)
            try {
              await mailApi.modifierCompte(compte.id, { signature: valeur })
              toast.success('Signature enregistrée')
              onEnregistre()
            } catch (e) { toast.error(extractApiError(e)) } finally { setEnCours(false) }
          }}
          className="self-start text-xs px-3 py-1.5 rounded-md bg-teal-600 text-white hover:bg-teal-700 disabled:opacity-50">
          Enregistrer la signature
        </button>
      </div>
    </details>
  )
}

/** Traitement automatique des mails (plan mails-traitement-automatique, A4) : la personne ouvre SA boîte.
 *  Tant que c'est fermé, les suites prévues de cette boîte restent « à blanc » (montrées, jamais faites),
 *  quel que soit le mode réglé par l'administrateur dans Paramètres › Communication. */
function TraitementAutoBoite({ compte, onEnregistre }: { compte: MailCompte; onEnregistre: () => void }) {
  const toast = useToast()
  const [enCours, setEnCours] = useState(false)
  return (
    <label className="flex items-center gap-1.5 text-xs text-gray-600">
      <input type="checkbox" checked={Boolean(compte.traitement_auto)} disabled={enCours}
        aria-label={`Traitement automatique de la boîte ${compte.libelle}`}
        onChange={async e => {
          setEnCours(true)
          try {
            await mailApi.modifierCompte(compte.id, { traitement_auto: e.target.checked })
            toast.success(e.target.checked ? 'Boîte ouverte au traitement automatique' : 'Boîte fermée : les suites restent à blanc')
            onEnregistre()
          } catch (err) { toast.error(extractApiError(err)) } finally { setEnCours(false) }
        }} />
      Traitement automatique de cette boîte
      <span className="text-gray-400">— fermé : Matothèque montre les suites prévues sans rien faire</span>
    </label>
  )
}
