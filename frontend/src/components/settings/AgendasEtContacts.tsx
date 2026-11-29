/**
 * Paramètres › Agendas et contacts : les comptes DAV (avec un interrupteur « affiché dans Agenda » par
 * agenda) et la liste des agendas affichés. Un changement d'un côté fait relire l'autre.
 */
import { useState } from 'react'
import AgendasContactsDav from './AgendasContactsDav'
import AgendasSources from './AgendasSources'

export default function AgendasEtContacts() {
  const [version, setVersion] = useState(0)
  const changer = () => setVersion(v => v + 1)
  return (
    <>
      <AgendasContactsDav version={version} apresChangement={changer} />
      <AgendasSources version={version} apresChangement={changer} />
    </>
  )
}
