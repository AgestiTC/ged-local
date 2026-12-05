#!/usr/bin/env python3
"""Contrôle des plans de docs/ : chaque docs/plan-*.md doit commencer par son titre H1,
puis, juste dessous, une ligne « > **État :** … » (terminé, en cours, dormant, abandonné, suspendu…).

Lecture seule : ce script ne modifie aucun fichier. Il sort en erreur (code 1) dès qu'un plan
n'a pas cette structure, et affiche le détail de chaque anomalie.

Usage : python scripts/verifier-plans.py
"""
import glob
import os
import re
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(RACINE, 'docs')
LIGNE_ETAT = re.compile(r'^> \*\*État :\*\* \S')


def verifier(chemin):
    """Renvoie la liste des anomalies du fichier (vide si conforme)."""
    with open(chemin, encoding='utf-8') as f:
        lignes = f.read().split('\n')
    anomalies = []
    if not lignes or not lignes[0].startswith('# '):
        anomalies.append('la ligne 1 doit être le titre « # … »')
    if len(lignes) < 2 or not LIGNE_ETAT.match(lignes[1]):
        anomalies.append('la ligne 2 doit être « > **État :** … » (trouvé : %r)'
                         % (lignes[1][:60] if len(lignes) > 1 else ''))
    return anomalies


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    plans = sorted(glob.glob(os.path.join(DOCS, 'plan-*.md')))
    if not plans:
        print('Aucun docs/plan-*.md trouvé sous', DOCS)
        return 1
    echecs = 0
    for chemin in plans:
        anomalies = verifier(chemin)
        if anomalies:
            echecs += 1
            print('KO  %s : %s' % (os.path.relpath(chemin, RACINE), ' ; '.join(anomalies)))
    print('%d plan(s) contrôlé(s), %d en anomalie.' % (len(plans), echecs))
    return 1 if echecs else 0


if __name__ == '__main__':
    sys.exit(main())
