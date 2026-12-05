#!/usr/bin/env python3
"""Détecte le code mort du frontend : exports jamais importés et modules importés seulement par des tests.

Périmètre : frontend/src/components/**, frontend/src/hooks/** et frontend/src/api/index.ts.
Lecture seule : ce script ne modifie aucun fichier. Il sort en erreur (code 1) dès qu'il trouve
  - un export (valeur : fonction, const, classe, enum, défaut) qu'aucun fichier de src/ n'importe
    et que son propre fichier n'utilise pas non plus ;
  - un module dont les seuls importeurs sont des tests (src/__tests__/**).

Options (informatives : elles listent, elles ne changent pas le code de sortie) :
  --types     liste aussi les exports de types/interfaces jamais importés et les exports
              superflus (valeurs exportées mais utilisées seulement dans leur propre fichier) ;
  --methodes  liste les méthodes de api/index.ts (`export const xApi = { m: … }`) jamais appelées
              sous la forme `xApi.m` (ni `xApi.m(` ni passée en référence) dans src/ hors tests.

LIMITES (heuristique par expressions régulières, pas un analyseur TypeScript) :
  - seuls les imports RELATIFS sont résolus (pas d'alias de chemin) ;
  - `export * from` et `import * as ns` comptent comme « tout est utilisé » (prudence) ;
  - `import('./x')` dynamique ou `lazy(() => import(...))` compte comme utilisation du module entier ;
  - un nom exporté puis importé seulement par un test compte comme utilisé (seul le module entier
    est signalé s'il n'a AUCUN importeur de production) ;
  - les méthodes d'API appelées via une destructuration ou un nom construit dynamiquement
    échappent à --methodes : vérifier à la main avant de retirer ;
  - un export jamais importé mais encore utilisé DANS son propre fichier n'est qu'une information
    (« export superflu » : il suffit de retirer le mot `export`) ; sans aucune autre occurrence du nom
    dans le fichier, c'est du code mort et le script sort en erreur.

Usage : python scripts/exports_inutilises.py [--types] [--methodes]
"""
import os
import re
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RACINE, 'frontend', 'src')
EXTS = ('.ts', '.tsx')

RE_IMPORT = re.compile(r"""\b(?:import|export)\s+(type\s+)?([^;'"]*?)\s*from\s*['"]([^'"]+)['"]""", re.S)
RE_IMPORT_NU = re.compile(r"""\bimport\s*['"]([^'"]+)['"]""")
RE_DYN = re.compile(r"""\bimport\(\s*['"]([^'"]+)['"]\s*\)""")
RE_EXPORT_DECL = re.compile(
    r'^export\s+(default\s+)?(?:declare\s+)?(async\s+)?(function\*?|const|let|var|class|abstract\s+class|enum|type|interface)\s+([A-Za-z_$][\w$]*)',
    re.M)
RE_EXPORT_DEFAUT_ANON = re.compile(r'^export\s+default\s+(?!(?:async\s+)?(?:function|class)\s+\w)', re.M)
RE_EXPORT_LISTE = re.compile(r'^export\s+(type\s+)?\{([^}]*)\}(?!\s*from)', re.M)


def lire(chemin):
    with open(chemin, encoding='utf-8') as f:
        return f.read()


def fichiers(base):
    for dossier, _, noms in os.walk(base):
        for n in noms:
            if n.endswith(EXTS):
                yield os.path.join(dossier, n)


def est_test(chemin):
    rel = os.path.relpath(chemin, SRC).replace('\\', '/')
    return rel.startswith('__tests__/') or '.test.' in rel


def resoudre(depuis, spec):
    """Chemin réel du module importé, ou None (import non relatif / introuvable)."""
    if not spec.startswith('.'):
        return None
    base = os.path.normpath(os.path.join(os.path.dirname(depuis), spec))
    for cand in [base] + [base + e for e in EXTS] + [os.path.join(base, 'index' + e) for e in EXTS]:
        if os.path.isfile(cand) and cand.endswith(EXTS):
            return cand
    return None


def noms_importes(liste):
    """Noms (importés) d'une clause `A, { b as c, type d }` ; '*' pour un namespace, 'default' pour A."""
    noms = set()
    liste = liste.strip()
    if not liste:
        return noms
    if liste.startswith('*'):
        return {'*'}
    m = re.match(r'([A-Za-z_$][\w$]*)\s*(?:,|$)', liste)
    if m and not liste.startswith('{'):
        noms.add('default')
    acc = re.search(r'\{(.*)\}', liste, re.S)
    if acc:
        for part in acc.group(1).split(','):
            part = re.sub(r'^\s*type\s+', '', part.strip())
            if part:
                noms.add(part.split(' as ')[0].strip())
    if liste.startswith('{') is False and '*' in liste:
        noms.add('*')
    return noms


def exports_du_fichier(chemin):
    """Renvoie {nom: genre} où genre vaut 'valeur' ou 'type'."""
    t = lire(chemin)
    res = {}
    for m in RE_EXPORT_DECL.finditer(t):
        defaut, _, mot, nom = m.groups()
        res['default' if defaut else nom] = 'type' if mot in ('type', 'interface') else 'valeur'
        if defaut:
            res.pop(nom, None)
    if RE_EXPORT_DEFAUT_ANON.search(t):
        res['default'] = 'valeur'
    for m in RE_EXPORT_LISTE.finditer(t):
        genre = 'type' if m.group(1) else 'valeur'
        for part in m.group(2).split(','):
            part = re.sub(r'^\s*type\s+', '', part.strip())
            if part:
                res[part.split(' as ')[-1].strip()] = genre
    return res


def scanner_usages():
    """Renvoie (prod, tests) : {module: set(noms)} importés depuis les fichiers de prod / de test."""
    prod, tests = {}, {}
    for f in fichiers(SRC):
        cible = tests if est_test(f) else prod
        t = lire(f)
        for m in RE_IMPORT.finditer(t):
            mod = resoudre(f, m.group(3))
            if mod and mod != f:
                noms = noms_importes(m.group(2))
                if 'export' in t[max(0, m.start()):m.start() + 6] and m.group(2).strip().startswith('*'):
                    noms = {'*'}
                cible.setdefault(mod, set()).update(noms or {'*'})
        for m in RE_IMPORT_NU.finditer(t):
            mod = resoudre(f, m.group(1))
            if mod:
                cible.setdefault(mod, set()).add('*')
        for m in RE_DYN.finditer(t):
            mod = resoudre(f, m.group(1))
            if mod:
                cible.setdefault(mod, set()).add('*')
    return prod, tests


def perimetre():
    res = []
    for sous in ('components', 'hooks'):
        res += [f for f in fichiers(os.path.join(SRC, sous)) if not est_test(f)]
    res.append(os.path.join(SRC, 'api', 'index.ts'))
    return sorted(res)


def methodes_api():
    """{ 'xApi': [méthodes] } pour chaque `export const xApi = { … }` de api/index.ts (niveau 2 espaces)."""
    chemin = os.path.join(SRC, 'api', 'index.ts')
    lignes = lire(chemin).split('\n')
    res, courant = {}, None
    for l in lignes:
        m = re.match(r'export const (\w+Api) = \{', l)
        if m:
            courant = m.group(1)
            res[courant] = []
            continue
        if courant and l.startswith('}'):
            courant = None
        elif courant:
            m = re.match(r'  ([A-Za-z_$][\w$]*)\s*[:(]', l)
            if m:
                res[courant].append(m.group(1))
    return res


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    avec_types = '--types' in sys.argv
    avec_methodes = '--methodes' in sys.argv
    prod, tests = scanner_usages()
    erreurs = 0
    infos = 0
    for f in perimetre():
        rel = os.path.relpath(f, RACINE).replace('\\', '/')
        exp = exports_du_fichier(f)
        usages_p = prod.get(f, set())
        usages_t = tests.get(f, set())
        if not exp:
            continue
        if f not in prod and not f.endswith(os.path.join('api', 'index.ts')):
            if f in tests:
                print('MODULE importé seulement par des tests : ' + rel)
            else:
                print('MODULE jamais importé : ' + rel)
            erreurs += 1
            continue
        tout = '*' in usages_p or '*' in usages_t
        for nom, genre in sorted(exp.items()):
            if tout or nom in usages_p or nom in usages_t:
                continue
            if genre == 'type':
                if avec_types:
                    print('TYPE jamais importé : %s :: %s' % (rel, nom))
                    infos += 1
                continue
            if nom != 'default' and len(re.findall(r'(?<![\w$])%s(?![\w$])' % re.escape(nom), lire(f))) > 1:
                if avec_types:
                    print('EXPORT superflu (usage interne seulement) : %s :: %s' % (rel, nom))
                    infos += 1
                continue
            print('EXPORT jamais importé : %s :: %s' % (rel, nom))
            erreurs += 1
    if avec_methodes:
        corpus = ''.join(lire(f) for f in fichiers(SRC) if not est_test(f))
        for obj, mems in methodes_api().items():
            for mem in mems:
                if not re.search(r'\b%s\s*\.\s*%s\b' % (obj, re.escape(mem)), corpus):
                    print('MÉTHODE jamais appelée : api/index.ts :: %s.%s' % (obj, mem))
                    infos += 1
    print('%d erreur(s), %d information(s)' % (erreurs, infos))
    return 1 if erreurs else 0


if __name__ == '__main__':
    sys.exit(main())
