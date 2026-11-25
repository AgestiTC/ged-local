// Grille d'horaires d'une intervenante — calcul côté écran (le serveur reste juge).
import { describe, expect, it } from 'vitest'
import { erreurPlage, formatHeures, heuresSemaine, plageSuivante } from '../../utils/horaires'

describe('heuresSemaine', () => {
  it('additionne plusieurs plages par jour', () => {
    expect(heuresSemaine({
      lundi: [{ debut: '08:30', fin: '12:00' }, { debut: '14:00', fin: '18:00' }],
      mardi: [{ debut: '08:30', fin: '18:00' }],
    })).toBe(17)
  })
  it('ignore une plage impossible ou incomplète', () => {
    expect(heuresSemaine({ lundi: [{ debut: '12:00', fin: '09:00' }, { debut: '', fin: '10:00' }] })).toBe(0)
  })
  it('sans grille : 0', () => { expect(heuresSemaine(null)).toBe(0) })
})

describe('erreurPlage', () => {
  it('fin avant le début', () => { expect(erreurPlage({ debut: '12:00', fin: '09:00' })).toBe('finit avant de commencer') })
  it('plage valide', () => { expect(erreurPlage({ debut: '09:00', fin: '12:00' })).toBeNull() })
})

describe('plageSuivante', () => {
  it('après la dernière plage, une heure de pause', () => {
    expect(plageSuivante([{ debut: '09:00', fin: '12:00' }])).toEqual({ debut: '13:00', fin: '16:00' })
  })
  it('jour vide : 09:00–12:00', () => { expect(plageSuivante([])).toEqual({ debut: '09:00', fin: '12:00' }) })
})

describe('formatHeures', () => {
  it('format français', () => { expect(formatHeures(37.5)).toBe('37,5 h') })
})
