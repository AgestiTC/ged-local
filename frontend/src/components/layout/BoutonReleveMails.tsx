/**
 * BoutonReleveMails — 🔄 dans l'en-tête : « faire arriver mes mails maintenant » (25/11/2026).
 *
 * Relève TOUTES les boîtes de l'utilisateur d'un clic (le worker le fait d'habitude toutes les
 * 5 minutes). Invisible tant que l'utilisateur n'a aucune boîte connectée, ou sans session.
 */
import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { clsx } from 'clsx'
import { extractApiError, mailApi } from '../../api'
import { useToast } from '../common/Toast'

export default function BoutonReleveMails() {
  const toast = useToast()
  const [visible, setVisible] = useState(false)
  const [tourne, setTourne] = useState(false)

  useEffect(() => {
    mailApi.comptes().then(c => setVisible(c.length > 0)).catch(() => setVisible(false))
  }, [])

  if (!visible) return null

  const relever = async () => {
    setTourne(true)
    try {
      const r = await mailApi.releverTout()
      toast.success(r.lancees > 0
        ? `Relève lancée (${r.lancees} boîte${r.lancees > 1 ? 's' : ''}) — les mails arrivent dans quelques instants`
        : 'Une relève est déjà en cours')
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      // L'icône tourne encore un instant : la relève elle-même se fait en arrière-plan.
      setTimeout(() => setTourne(false), 2500)
    }
  }

  return (
    <button type="button" onClick={relever} disabled={tourne}
      title="Relever mes mails maintenant" aria-label="Relever mes mails maintenant"
      className="p-1.5 rounded-md text-gray-500 hover:text-teal-600 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-60">
      <RefreshCw size={16} className={clsx(tourne && 'animate-spin')} />
    </button>
  )
}
