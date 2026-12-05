/**
 * Paramètres › Administration — liens
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { Landmark } from 'lucide-react'
import AdminLinksEditor from './AdminLinksEditor'
import CollapsibleSection from '../common/CollapsibleSection'
import type { ParametresCtx, ParametresNav } from './useParametres'

export default function AdministrationLiens({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { config, setConfig, setNetConfirm } = ctx
  const { secProps } = nav
  return (
    <CollapsibleSection {...secProps('set-admin')} id="set-admin" icon={<Landmark size={16} className="text-blue-600" />} title="Administration — liens">
     <div className="pt-1">
    <section>
      <p className="text-xs text-gray-400 mb-3">
        Liens affichés dans la page <strong>Administration</strong> (regroupés par section, pliable).
        Modifie une ligne avec le <strong>crayon</strong>, ajoute/retire des liens —
        <strong> enregistrement automatique</strong> (brouillon conservé en cas d'oubli).
      </p>
      <AdminLinksEditor value={config.admin_links || '[]'} onChange={v => setConfig(c => ({ ...c, admin_links: v }))}
        onConfirmReseau={setNetConfirm} />
    </section>
     </div>
    </CollapsibleSection>
  )
}
