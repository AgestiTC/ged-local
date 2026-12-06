import { describe, expect, it } from 'vitest'
import { libellePeriode, periode, cleJour, valeursRdv } from './agenda'
import { minuteDeDepart, placerJour } from './agendaJour'

const J = new Date(2026, 11, 7, 15, 30)
const a = (jour: number, h: number, m = 0) => new Date(2026, 11, jour, h, m).toISOString()
const rdv = (id: string, debut: string, fin: string) => ({ id, debut, fin, journee: false })
const vue = (evs: ReturnType<typeof rdv>[]) =>
  placerJour(evs, J).places.map(p => [p.ev.id, p.haut, p.bas, p.colonne, p.colonnes])

describe('vue Jour', () => {
  it('place un RDV sur ses heures', () => {
    expect(vue([rdv('a', a(7, 9), a(7, 10, 30)), rdv('demain', a(8, 9), a(8, 10))])).toEqual([['a', 540, 630, 0, 1]])
  })
  it('partage la largeur entre RDV simultanés, pas avec ceux qui se suivent', () => {
    expect(vue([rdv('a', a(7, 9), a(7, 11)), rdv('b', a(7, 10), a(7, 12)), rdv('c', a(7, 11), a(7, 12)), rdv('d', a(7, 12), a(7, 13))]))
      .toEqual([['a', 540, 660, 0, 2], ['b', 600, 720, 1, 2], ['c', 660, 720, 0, 2], ['d', 720, 780, 0, 1]])
  })
  it('garde un RDV très court lisible, même à 23 h 50', () => {
    expect(vue([rdv('a', a(7, 9), a(7, 9)), rdv('b', a(7, 23, 50), a(7, 23, 55))]))
      .toEqual([['a', 540, 570, 0, 1], ['b', 1410, 1440, 0, 1]])
  })
  it('coupe à minuit un RDV qui déborde ; le bandeau reçoit les journées entières', () => {
    expect(vue([rdv('veille', a(6, 22), a(7, 1)), rdv('soir', a(7, 22), a(8, 1))]))
      .toEqual([['veille', 0, 60, 0, 1], ['soir', 1320, 1440, 0, 1]])
    const entier = { id: 'j', debut: '2026-12-07T00:00:00+00:00', fin: '2026-12-08T00:00:00+00:00', journee: true }
    const r = placerJour([rdv('trois jours', a(6, 9), a(8, 9)), entier, rdv('minuit', a(7, 23), a(8, 0))], J)
    expect(r.bandeau.map(e => e.id)).toEqual(['j', 'trois jours'])
    expect(r.places.map(p => [p.ev.id, p.haut, p.bas])).toEqual([['minuit', 1380, 1440]])
  })
  it('ouvre au bon endroit', () => {
    expect(minuteDeDepart(null, null)).toBe(420)
    expect(minuteDeDepart(360, null)).toBe(330)
    expect(minuteDeDepart(540, 1200)).toBe(1080)
    expect(minuteDeDepart(null, 30)).toBe(0)
  })
  it('libellé, période et formulaire', () => {
    expect(libellePeriode('jour', J)).toBe('lundi 7 décembre 2026')
    expect(cleJour(periode('jour', J).debut)).toBe('2026-12-07')
    expect(cleJour(periode('jour', J).fin)).toBe('2026-12-14')
    expect(valeursRdv('2026-12-07', null, '14:00')).toMatchObject({ heure: '14:00', heureFin: '15:00', jourFin: '2026-12-07' })
    expect(valeursRdv('2026-12-07', null, '23:00').heureFin).toBe('23:59')
    expect(valeursRdv('2026-12-07').heureFin).toBe('10:00')
  })
})
