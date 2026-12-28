# Cotes de la LNH en Python • Que vaut une cote de −250 ?

À −250, la probabilité implicite de gagner est de 71,43 %. Mais si l’autre équipe est à +190, sa cote donne 34,48 %. On arrive à **105,91 %**. Comment comparer deux sites qui ne prennent pas la même marge ?

Dans l’aperçu du 28 décembre 2026 à 03 h 13 UTC, FanDuel affichait −250 pour Anaheim et +190 pour le Colorado. En divisant chaque probabilité par leur somme, on obtient **67,44 % pour les Ducks et 32,56 % pour l’Avalanche**. Cette méthode répartit la marge proportionnellement. Elle ne prédit pas le résultat.

## Essayez avec les matchs du moment

Copiez ce bloc dans Python 3.9 ou plus récent. Une requête publique, sans clé, donne jusqu’à cinq matchs. Vous verrez l’identifiant, la source et l’heure de mise à jour du marché, puis l’équipe, la cote américaine, la cote décimale et la probabilité ajustée. Le symbole ? indique une heure manquante.

```python
import json
from urllib.request import urlopen

sport = "icehockey_nhl"
with urlopen(f"https://parlay-api.com/v1/try/{sport}/odds", timeout=10) as r:
    board = json.load(r)
if board.get("sport_key") != sport or not isinstance(board.get("events"), list):
    raise ValueError("sport / events")

rows = 0
for game in board["events"]:
    home, away = game["home_team"], game["away_team"]
    names = [home, away]
    for book in game["bookmakers"]:
        for m in book["markets"]:
            if m.get("key") != "h2h":
                continue
            prices = m["outcomes"]
            odds = {o["name"]: o["price"] for o in prices}
            if len(prices) != len(names) or set(odds) != set(names):
                continue
            if any(type(x) != int or abs(x) < 100 for x in odds.values()):
                continue
            dec = {k: 1 + (x / 100 if x > 0 else 100 / -x) for k, x in odds.items()}
            total = sum(1 / d for d in dec.values())
            print(game["id"], book["key"], m.get("last_update") or "?")
            for k in names:
                print(f"  {k}  {odds[k]:+d}  {dec[k]:.3f}  {1 / dec[k] / total:.2%}")
            rows += 1
print("Marchés complets", rows)
```

Le script garde les marchés à deux équipes. Un total de zéro peut aussi signaler des données incomplètes. Vérifiez les règles de prolongation et de tirs de barrage avant de comparer des sources. L’aperçu ne garantit pas la disponibilité des cotes dans votre province.

## Quel forfait pour un tableau de bord ?

Pour un marché et une région à un crédit par appel standard, quatre heures par soir pendant 20 soirs donnent 960 appels aux cinq minutes ou 4 800 à la minute. Prévoyez les reprises et les requêtes supplémentaires.

[Créer un compte gratuit, 1 000 crédits par mois](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=example&utm_campaign=lnh_ca_fr&utm_content=free) · [Choisir Starter, 20 000 crédits par mois](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=lnh_ca_fr&utm_content=starter) · [Tarifs](https://parlay-api.com/pricing)
