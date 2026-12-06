import { describe, expect, it } from 'vitest'
import {
  changerJour, cleJour, debutSemaine, decaler, duJour, envoiRdv, grilleMois, instantLocal, joursSemaine, periode, plage,
  touche, valeursRdv, etatParticipant, jourDepuisUrl, lienParticipant, nomParticipant, trierParticipants,
} from './agenda'

describe("calculs de l'agenda", () => {
  it('commence la semaine le lundi', () => {
    expect(cleJour(debutSemaine(new Date(2026, 10, 26)))).toBe('2026-11-23')   // jeudi 26 → lundi 23
    expect(cleJour(debutSemaine(new Date(2026, 10, 29)))).toBe('2026-11-23')   // dimanche 29
    expect(joursSemaine(new Date(2026, 10, 26)).map(cleJour)).toEqual(
      ['2026-11-23', '2026-11-24', '2026-11-25', '2026-11-26', '2026-11-27', '2026-11-28', '2026-11-29'])
  })

  it('construit la grille du mois sur 6 semaines', () => {
    const g = grilleMois(new Date(2026, 10, 15))
    expect(g).toHaveLength(42)
    expect(cleJour(g[0])).toBe('2026-10-26')        // le lundi avant le 1er novembre (dimanche)
    expect(cleJour(g[41])).toBe('2026-12-06')
    const p = periode('mois', new Date(2026, 10, 15))
    expect(cleJour(p.debut)).toBe('2026-10-26')
    expect(cleJour(p.fin)).toBe('2026-12-07')
  })

  it('avance et recule', () => {
    expect(cleJour(decaler('semaine', new Date(2026, 10, 26), 1))).toBe('2026-12-03')
    expect(cleJour(decaler('jour', new Date(2026, 10, 30), 1))).toBe('2026-12-01')
    expect(cleJour(decaler('jour', new Date(2026, 11, 1), -1))).toBe('2026-11-30')
    expect(cleJour(decaler('mois', new Date(2026, 11, 26), 1))).toBe('2027-01-01')
  })

  it('place une journée entière sur ses dates, sans glisser', () => {
    const noel = { debut: '2026-12-24T00:00:00+00:00', fin: '2026-12-26T00:00:00+00:00', journee: true }
    expect(touche(noel, new Date(2026, 11, 23))).toBe(false)
    expect(touche(noel, new Date(2026, 11, 24))).toBe(true)
    expect(touche(noel, new Date(2026, 11, 25))).toBe(true)
    expect(touche(noel, new Date(2026, 11, 26))).toBe(false)
    expect(plage(noel)).toMatch(/24 déc.*25 déc/)
    expect(plage({ ...noel, fin: '2026-12-25T00:00:00+00:00' })).toBe('Journée')
  })

  it('range les RDV du jour : journées entières puis par heure', () => {
    const j = new Date(2026, 10, 26)
    const a = (h: number) => new Date(2026, 10, 26, h).toISOString()
    const evs = [
      { id: 'b', debut: a(14), fin: a(15), journee: false },
      { id: 'a', debut: a(9), fin: a(10), journee: false },
      { id: 'j', debut: '2026-11-26T00:00:00+00:00', fin: '2026-11-27T00:00:00+00:00', journee: true },
      { id: 'hier', debut: new Date(2026, 10, 25, 9).toISOString(), fin: new Date(2026, 10, 25, 10).toISOString(), journee: false },
    ]
    expect(duJour(evs, j).map(e => e.id)).toEqual(['j', 'a', 'b'])
  })

  it('compose un instant depuis le formulaire', () => {
    expect(new Date(instantLocal('2026-12-03', '14:30')).getHours()).toBe(14)
    expect(new Date(instantLocal('2026-12-03', '14:30')).getMinutes()).toBe(30)
  })
})

describe('formulaire de rendez-vous (création et modification)', () => {
  it('pré-remplit un RDV à l’heure en heures locales', () => {
    const debut = instantLocal('2026-12-03', '14:00')
    const fin = instantLocal('2026-12-03', '15:30')
    const v = valeursRdv('2026-12-01', { titre: 'Notaire', debut, fin, journee: false, lieu: 'Étude', description: null })
    expect(v).toMatchObject({ titre: 'Notaire', journee: false, jour: '2026-12-03', jourFin: '2026-12-03',
      heure: '14:00', heureFin: '15:30', lieu: 'Étude', description: '' })
    expect(envoiRdv(v)).toEqual({ titre: 'Notaire', journee: false, debut, fin, lieu: 'Étude', description: null })
  })

  it('journée entière : la fin exclusive du serveur redevient le dernier jour inclus', () => {
    const v = valeursRdv('2026-12-01', { titre: 'Congés', debut: '2026-12-21T00:00:00+00:00',
      fin: '2026-12-24T00:00:00+00:00', journee: true, lieu: null, description: null })
    expect([v.jour, v.jourFin]).toEqual(['2026-12-21', '2026-12-23'])
    expect(envoiRdv(v)).toMatchObject({ journee: true, debut: '2026-12-21', fin: '2026-12-23' })
  })

  it('garde un RDV qui passe minuit, et déplace la fin avec le début', () => {
    const v = valeursRdv('2026-12-01', { titre: 'Garde', debut: instantLocal('2026-12-03', '22:00'),
      fin: instantLocal('2026-12-04', '01:00'), journee: false, lieu: null, description: null })
    expect(v.jourFin).toBe('2026-12-04')
    expect(new Date(envoiRdv(v).fin).getDate()).toBe(4)
    const court = changerJour(valeursRdv('2026-12-01'), '2026-12-05')
    expect([court.jour, court.jourFin]).toEqual(['2026-12-05', '2026-12-05'])
  })

  it('une heure de fin avant le début (même jour) est ramenée au début', () => {
    const v = { ...valeursRdv('2026-12-03'), titre: ' RDV ', heure: '10:00', heureFin: '09:00' }
    const e = envoiRdv(v)
    expect(e.titre).toBe('RDV')
    expect(e.fin).toBe(e.debut)
  })
})

describe('participants ↔ contacts', () => {
  const base = { nom: 'Alix Martin', email: 'alix@exemple.test', organisateur: false, reponse: 'peut-etre' }
  it('mène à la fiche connue, en gardant la recherche par e-mail', () => {
    const l = lienParticipant({ ...base, contact_id: 'c1', contact_nom: 'Alix M.' })
    expect(l).toBe('/contacts?id=c1&q=alix%40exemple.test')
    expect(nomParticipant({ ...base, contact_id: 'c1', contact_nom: 'Alix M.' })).toBe('Alix M.')
  })
  it('propose une fiche pré-remplie pour un inconnu, rien pour moi ni sans e-mail', () => {
    expect(lienParticipant(base)).toBe('/contacts?nouveau=1&email=alix%40exemple.test&nom=Alix+Martin')
    expect(lienParticipant({ ...base, moi: true })).toBeNull()
    expect(lienParticipant({ ...base, email: null })).toBeNull()
    expect(nomParticipant({ ...base, nom: null })).toBe('alix@exemple.test')
  })
  it("dit l'état et met l'organisateur en tête", () => {
    expect(etatParticipant(base)).toBe('peut-être')
    expect(etatParticipant({ ...base, reponse: null })).toBe('')
    const org = { ...base, nom: 'Org', organisateur: true, reponse: null }
    expect(etatParticipant(org)).toBe('organise')
    expect(trierParticipants([base, org]).map(p => p.nom)).toEqual(['Org', 'Alix Martin'])
  })
  it("lit le jour de l'adresse", () => {
    expect(cleJour(jourDepuisUrl('2026-12-03')!)).toBe('2026-12-03')
    expect(jourDepuisUrl('2026-02-30')).toBeNull()
    expect(jourDepuisUrl('demain')).toBeNull()
    expect(jourDepuisUrl(null)).toBeNull()
  })
})
