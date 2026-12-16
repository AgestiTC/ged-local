/**
 * NotificationsBell — la cloche de l'en-tête, entre « Tâches » et « Tika » (11/10/2026).
 * ======================================================================================
 * Pastille = notifications non lues. Un clic ouvre la liste ; une notification s'ouvre en grand
 * (Markdown rendu) et passe en « lue ». Premier usage : le bilan périodique « idées d'évolution »
 * tiré des instructions complémentaires (Paramètres › Notifications). Depuis l'étape 11 du rangement :
 * chacun ne reçoit que les siennes (le serveur filtre), et une notification peut porter un lien vers
 * la page où agir (« Ouvrir »). Seuls les chemins internes (« /… ») sont suivis.
 * Depuis le 24/11/2026 : une nouvelle notification peut s'afficher AUSSI dans Windows (centre de
 * notifications), si on l'active en bas de la liste — par la route HTTPS seulement.
 * « Régler mes alertes » (⚙ et lien en bas de la liste) ouvre ses préférences DANS la cloche : un
 * utilisateur non administrateur n'a pas la page Paramètres, et reçoit pourtant les alertes du planning.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { usePolling } from '../../hooks/usePolling'
import { Link, useNavigate } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import { ArrowRight, Bell, CheckCheck, Settings } from 'lucide-react'
import { clsx } from 'clsx'
import { boutonIntegre, useEntete } from './enteteIntegre'
import { notificationsApi, type NotificationItem } from '../../api'
import { lienInterne } from '../../utils/lienInterne'
import { useAuthStore } from '../../stores/authStore'
import { useMailsEnteteStore } from '../../stores/mailsEnteteStore'
import { lettresMasquees } from '../../utils/mails'
import { estAdmin } from '../../utils/acces'
import PreferencesNotificationsSection from '../settings/PreferencesNotificationsSection'
import { aAnnoncer, envActuel, etatSysteme, memoriser, texteBrut, titreBrut, type EtatSysteme } from '../../utils/notificationsSysteme'
import Modale from '../common/Modale'

const RAFRAICHIR_MS = 60_000

export default function NotificationsBell() {
  const { integre } = useEntete()
  const [items, setItems] = useState<NotificationItem[]>([])
  const [nonLues, setNonLues] = useState(0)
  const [ouvert, setOuvert] = useState(false)
  const [detail, setDetail] = useState<NotificationItem | null>(null)
  const [reglages, setReglages] = useState(false)
  const admin = useAuthStore(s => estAdmin(s))
  const poserMails = useMailsEnteteStore(s => s.poser)
  const brancherMails = useMailsEnteteStore(s => s.brancher)
  const zone = useRef<HTMLDivElement>(null)
  const naviguer = useNavigate()
  const [systeme, setSysteme] = useState<EtatSysteme>(() => etatSysteme(envActuel()))
  // Notifications déjà connues de cet onglet : null avant le 1er chargement (rien d'ancien n'est annoncé).
  const vues = useRef<Set<string> | null>(null)
  const ouvrirRef = useRef<(n: NotificationItem) => void>(() => {})

  // Une nouvelle notification s'affiche aussi dans Windows — seulement si Matothèque n'est pas au premier
  // plan (sinon la cloche suffit). Trois au plus d'un coup ; un clic ramène sur la notification.
  const annoncer = useCallback((liste: NotificationItem[]) => {
    if (vues.current === null) { vues.current = new Set(liste.map(n => n.id)); return }
    const connues = vues.current
    const nouvelles = aAnnoncer(liste, connues)
    nouvelles.forEach(n => connues.add(n.id))
    if (etatSysteme(envActuel()) !== 'actif' || (document.visibilityState === 'visible' && document.hasFocus())) return
    nouvelles.slice(0, 3).forEach(n => {
      try {
        const sys = new Notification(titreBrut(n.titre), { body: texteBrut(n.contenu), tag: n.id })
        sys.onclick = () => { window.focus(); ouvrirRef.current(n); sys.close() }
      } catch { /* le navigateur refuse : la cloche reste le canal */ }
    })
  }, [])

  const charger = useCallback(() => {
    return notificationsApi.list(lettresMasquees())
      .then(r => {
        setItems(r.notifications); setNonLues(r.non_lues); annoncer(r.notifications)
        // D9 : le ✉ de l'en-tête suit la cloche (mêmes relectures, pas d'interrogation de plus).
        poserMails(r.mails ?? null)
      })
      .catch(() => { /* API injoignable : la cloche reste muette, sans erreur */ })
  }, [annoncer, poserMails])

  // « Mes mails » et le ✉ demandent une relecture après un changement : c'est celle-ci.
  useEffect(() => { brancherMails(charger) }, [brancherMails, charger])

  // Se tait onglet caché ; relit tout de suite au retour.
  usePolling(charger, { intervalle: RAFRAICHIR_MS })

  // Fermer la liste au clic en dehors.
  useEffect(() => {
    if (!ouvert) return
    const fermer = (e: MouseEvent) => { if (!zone.current?.contains(e.target as Node)) setOuvert(false) }
    document.addEventListener('mousedown', fermer)
    return () => document.removeEventListener('mousedown', fermer)
  }, [ouvert])

  const ouvrir = (n: NotificationItem) => {
    setDetail(n)
    setOuvert(false)
    if (!n.lu) notificationsApi.lire(n.id).then(charger).catch(() => {})
  }
  ouvrirRef.current = ouvrir

  // L'autorisation se demande sur un clic (le navigateur l'exige) ; un essai confirme que ça marche.
  const basculerSysteme = async () => {
    if (systeme === 'actif') { memoriser(false); setSysteme(etatSysteme(envActuel())); return }
    const permission = await Notification.requestPermission()
    memoriser(permission === 'granted')
    setSysteme(etatSysteme(envActuel()))
    if (permission === 'granted') {
      try {
        new Notification('Matothèque', { body: "Les notifications s'afficheront aussi ici quand Matothèque n'est pas au premier plan." })
      } catch { /* sans essai : la préférence reste enregistrée */ }
    }
  }

  return (
    <div ref={zone} className="relative">
      <button
        type="button"
        onClick={() => setOuvert(o => !o)}
        title={nonLues ? `${nonLues} notification(s) non lue(s)` : 'Notifications'}
        aria-label="Notifications"
        className={clsx('relative p-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-md', boutonIntegre(integre))}
      >
        <Bell size={15} />
        {nonLues > 0 && (
          <span className="absolute -top-0.5 -right-0.5 min-w-[15px] h-[15px] px-0.5 rounded-full bg-red-600 text-white text-[10px] leading-[15px] text-center font-semibold">
            {nonLues > 9 ? '9+' : nonLues}
          </span>
        )}
      </button>

      {ouvert && (
        <div className="absolute right-0 top-full mt-1 w-80 max-w-[calc(100vw-2rem)] bg-white border border-gray-200 rounded-lg shadow-lg z-50 text-xs">
          <div className="flex items-center justify-between px-3 py-2 border-b border-gray-100">
            <span className="font-semibold text-gray-700">Notifications</span>
            <div className="flex items-center gap-2">
              {nonLues > 0 && (
                <button type="button" onClick={() => notificationsApi.toutLire().then(charger).catch(() => {})}
                  title="Tout marquer comme lu" className="text-gray-400 hover:text-blue-600">
                  <CheckCheck size={14} />
                </button>
              )}
              <button type="button" onClick={() => { setOuvert(false); setReglages(true) }}
                title="Régler mes alertes" aria-label="Régler mes alertes" className="text-gray-400 hover:text-blue-600">
                <Settings size={14} />
              </button>
            </div>
          </div>
          {items.length === 0 ? (
            <p className="px-3 py-4 text-gray-400 text-center">Aucune notification pour l'instant.</p>
          ) : (
            <ul className="max-h-80 overflow-y-auto divide-y divide-gray-100">
              {items.slice(0, 10).map(n => (
                <li key={n.id}>
                  <button type="button" onClick={() => ouvrir(n)}
                    className={clsx('w-full text-left px-3 py-2 hover:bg-gray-50', !n.lu && 'bg-blue-50/50')}>
                    <span className={clsx('block truncate', n.lu ? 'text-gray-600' : 'text-gray-900 font-medium')}>
                      {!n.lu && <span className="inline-block w-1.5 h-1.5 rounded-full bg-blue-500 mr-1.5 align-middle" />}
                      {n.titre}
                    </span>
                    {n.created_at && (
                      <span className="text-gray-400">{new Date(n.created_at).toLocaleDateString('fr-FR')}</span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="px-3 py-2 border-t border-gray-100">
            <button type="button" onClick={() => { setOuvert(false); setReglages(true) }}
              className="inline-flex items-center gap-1.5 text-blue-600 hover:underline">
              <Settings size={12} /> Régler mes alertes
            </button>
          </div>
          {systeme !== 'absent' && (
            <div className="px-3 py-2 border-t border-gray-100 text-gray-500">
              {systeme === 'http'
                ? <span>Notifications Windows : seulement par l'adresse https://ged.tclement.fr (le navigateur les refuse en http).</span>
                : systeme === 'refuse'
                  ? <span>Notifications Windows bloquées par le navigateur : à autoriser dans les réglages du site.</span>
                  : (
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input type="checkbox" checked={systeme === 'actif'} onChange={() => void basculerSysteme()} />
                      Afficher aussi dans Windows
                    </label>
                  )}
            </div>
          )}
        </div>
      )}

      {reglages && (
        <Modale titre="Régler mes alertes" etiquette="Mes alertes" onFermer={() => setReglages(false)} largeur="lg"
          actions={admin ? (
            <Link to="/settings?section=set-notifications" onClick={() => setReglages(false)}
              className="inline-flex items-center gap-1 text-xs text-blue-600 hover:underline">
              Tous les réglages de notification <ArrowRight size={12} />
            </Link>
          ) : undefined}>
          <div className="text-sm"><PreferencesNotificationsSection /></div>
        </Modale>
      )}

      {detail && (
        <Modale titre={detail.titre} onFermer={() => setDetail(null)} largeur="2xl"
          actions={lienInterne(detail.lien) ? (
            <button type="button"
              onClick={() => { const l = lienInterne(detail.lien); setDetail(null); if (l) naviguer(l) }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md bg-blue-600 text-white hover:bg-blue-700">
              Ouvrir <ArrowRight size={13} />
            </button>
          ) : undefined}>
          <div className="prose prose-sm max-w-none"><ReactMarkdown>{detail.contenu}</ReactMarkdown></div>
        </Modale>
      )}
    </div>
  )
}
