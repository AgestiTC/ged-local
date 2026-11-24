/**
 * « Un secret est enregistré » — sous un champ mot de passe de Paramètres. Le backend ne renvoie jamais
 * un secret : sans cette ligne, le champ vide se lit « rien n'est enregistré » (backlog, leçon v1.84.3).
 */
import { ShieldCheck } from 'lucide-react'

export default function SecretEnregistre({ defini, className = '' }: { defini: boolean | undefined; className?: string }) {
  if (!defini) return null
  return (
    <span className={`flex items-center gap-1.5 text-xs text-emerald-700 ${className}`}>
      <ShieldCheck size={12} className="shrink-0" />
      Enregistré (chiffré en base), jamais réaffiché — remplis ce champ uniquement pour le remplacer.
    </span>
  )
}
