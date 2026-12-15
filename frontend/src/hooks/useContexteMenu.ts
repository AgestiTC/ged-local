/**
 * useContexteMenu — ce qui décide de l'affichage du menu (rôle, services configurés), pour le menu
 * latéral ET la barre du haut (plan thèmes des saisons, étape 3). Sorti de Sidebar.tsx tel quel :
 * mêmes appels, mêmes règles (cf. l'en-tête de Sidebar.tsx sur les menus dynamiques).
 */
import { useEffect, useState } from 'react'
import { fiscaliteApi, systemApi } from '../api'
import { useAuthStore } from '../stores/authStore'
import { useIaDestinationStore } from '../stores/iaDestinationStore'
import { estAdmin, estEnfant } from '../utils/acces'
import type { ContexteMenu } from '../components/layout/menuDefinition'

export function useContexteMenu() {
  // Confort seulement : le serveur refuse de toute façon (403) ce que le rôle utilisateur n'a pas.
  const admin = useAuthStore(s => estAdmin(s))
  const enfant = useAuthStore(s => estEnfant(s))
  const destination = useIaDestinationStore(s => s.destination)
  const [version, setVersion] = useState<string | null>(null)
  // Lien du wiki : donné par /api/auth/me à tous les rôles ; la config (admin) le précise si elle est lue.
  const wikiUrl = useAuthStore(s => s.wikiUrl)
  const [bookstackCfg, setBookstackCfg] = useState<string | null>(null)
  const bookstackUrl = bookstackCfg ?? wikiUrl ?? ''
  const [hfConfig, setHfConfig] = useState(false)
  const [adminCount, setAdminCount] = useState(0)
  // Administration porte aussi l'aide à la déclaration : elle suffit à justifier le menu.
  const [fiscaliteDispo, setFiscaliteDispo] = useState(false)

  useEffect(() => { systemApi.version().then(v => setVersion(v.version)).catch(() => {}) }, [])
  useEffect(() => {
    fiscaliteApi.disponible().then(d => setFiscaliteDispo(d.disponible)).catch(() => {})
  }, [])
  useEffect(() => {
    if (!admin) return   // /api/system/config est réservé aux admins : pas d'appel voué au 403
    systemApi.getConfig().then(c => {
      setBookstackCfg(c.bookstack_url?.valeur ?? '')
      setHfConfig(!!(c.huggingface_token?.defini || c.huggingface_token?.valeur))
      try { setAdminCount((JSON.parse(c.admin_links?.valeur || '[]') as unknown[]).length) } catch { setAdminCount(0) }
    }).catch(() => {})
  }, [admin])

  const ctx: ContexteMenu = {
    admin, enfant, bookstack: !!bookstackUrl, huggingface: hfConfig, pageAdmin: adminCount > 0 || fiscaliteDispo,
  }
  return { ctx, bookstackUrl, version, destination }
}
