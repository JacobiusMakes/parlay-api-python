# Cuotas de fútbol en Python • El error de borrar el empate

Con las mismas cuotas puedes darle al Everton un 23,95 % o un 18,65 % de probabilidad de ganar. La diferencia está en una sola fila del JSON.

El 28 de diciembre de 2026 a las 03:13 UTC, la muestra de la Premier League incluía estas cuotas de FanDuel para el Everton contra el Manchester City. En formato decimal eran 5,10 para el Everton, 4,30 para el empate y 1,606 aproximadamente para el City.

Si divides el inverso de cada cuota por la suma de los tres inversos, obtienes **18,65 % para el Everton, 22,12 % para el empate y 59,23 % para el City**. Si borras el empate antes de hacer el cálculo, ese 23,95 % responde a otra pregunta. ¿Qué probabilidad tendría el Everton de ganar si el partido no terminara en empate?

## Prueba el mercado 1X2 sin clave

Pega el bloque en Python 3.9 o superior. Una consulta pública devuelve hasta cinco partidos. Verás el identificador del partido, la fuente y la hora de actualización del mercado (? si falta). Debajo aparecen el resultado, la cuota americana, la decimal y la probabilidad ajustada por el margen proporcional.

```python
import json
from urllib.request import urlopen

sport = "soccer_epl"
with urlopen(f"https://parlay-api.com/v1/try/{sport}/odds", timeout=10) as r:
    board = json.load(r)
if board.get("sport_key") != sport or not isinstance(board.get("events"), list):
    raise ValueError("sport / events")

rows = 0
for game in board["events"]:
    if not isinstance(game, dict) or not game.get("id"):
        continue
    home, away = game.get("home_team"), game.get("away_team")
    names = [home, "Draw", away]
    if any(not isinstance(n, str) or not n.strip() for n in names):
        continue
    if len({n.strip().casefold() for n in names}) != len(names):
        continue
    if not isinstance(game.get("bookmakers"), list):
        continue
    for book in game["bookmakers"]:
        if not isinstance(book, dict) or not book.get("key"):
            continue
        if not isinstance(book.get("markets"), list):
            continue
        for m in book["markets"]:
            if not isinstance(m, dict) or m.get("key") != "h2h":
                continue
            prices = m.get("outcomes")
            if not isinstance(prices, list) or len(prices) != len(names):
                continue
            if any(not isinstance(o, dict) or o.get("name") not in names for o in prices):
                continue
            odds = {o["name"]: o.get("price") for o in prices}
            if len(odds) != len(names):
                continue
            if any(type(x) != int or abs(x) < 100 for x in odds.values()):
                continue
            dec = {k: 1 + (x / 100 if x > 0 else 100 / -x) for k, x in odds.items()}
            total = sum(1 / d for d in dec.values())
            print(game["id"], book["key"], m.get("last_update") or "?")
            for k in names:
                print(f"  {k}  {odds[k]:+d}  {dec[k]:.3f}  {1 / dec[k] / total:.2%}")
            rows += 1
print("Mercados completos", rows)
```

El código busca el empate por nombre aunque venga al final. Si falta un resultado, descarta ese mercado. Un contador a cero puede indicar datos incompletos. Comprueba que ambas casas liquiden la apuesta en el mismo periodo y que la cuota esté disponible en tu país.

## ¿Cuánto cuesta seguir la jornada?

Una consulta estándar de un mercado en una región consume un crédito. Cuatro horas al día durante 20 días suponen 960 créditos si consultas cada cinco minutos o 4.800 si lo haces cada minuto. Suma aparte los reintentos y las consultas adicionales.

[Crear cuenta gratis con 1.000 créditos al mes](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=example&utm_campaign=futbol_1x2_es&utm_content=free) · [Elegir Starter con 20.000 créditos al mes](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=futbol_1x2_es&utm_content=starter) · [Ver tarifas](https://parlay-api.com/pricing)
