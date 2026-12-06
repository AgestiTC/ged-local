/**
 * TotalDocuments — la ligne « N documents » de la GED.
 * Sans filtre sur un gros index, le serveur ESTIME le total (un COUNT complet est trop long) et le dit
 * par `total_approx` : on préfixe alors « ≈ » et le `title` explique pourquoi.
 */
export const TITRE_TOTAL_ESTIME = 'total estimé (comptage exact trop long)'

/** Le nombre affiché : « ≈ 12 345 » si estimé, « 12 345 » sinon. */
export function formaterTotal(total: number, approx: boolean): string {
  const n = String(total)
  return approx ? `≈ ${n}` : n
}

export default function TotalDocuments({ total, approx = false, filtre = false }: {
  total: number
  approx?: boolean
  /** Une catégorie / un tag filtre la liste : on n'écrit pas « indexé(s) ». */
  filtre?: boolean
}) {
  return (
    <p className="text-xs text-gray-500 mb-3">
      <span title={approx ? TITRE_TOTAL_ESTIME : undefined}>{formaterTotal(total, approx)}</span>
      {' '}document{total > 1 ? 's' : ''}{filtre ? '' : ' indexé' + (total > 1 ? 's' : '')}
    </p>
  )
}
