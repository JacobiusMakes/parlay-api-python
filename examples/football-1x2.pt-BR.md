# Odds de futebol em Python • Onde foi parar o empate?

Um modelo dá 23,95% de chance de vitória ao Everton. Outro usa exatamente as mesmas odds e chega a 18,65%. Antes de mexer no modelo, vale abrir o JSON.

Na amostra de 28 de dezembro de 2026 às 03h13 UTC, a FanDuel trazia Everton a 5,10, Manchester City a cerca de 1,606 e empate a 4,30 em odds decimais. O empate era o último item. Se você pegar só os dois primeiros, vai calcular a chance de vitória do Everton **caso o jogo tenha um vencedor**.

Para distribuir a margem proporcionalmente, divida o inverso de cada odd pela soma dos três inversos. O resultado fica em **18,65% para o Everton, 22,12% para o empate e 59,23% para o City**.

## Consulte as odds 1X2 da Premier League sem chave

Cole o código no Python 3.9 ou superior. Uma consulta pública traz até cinco jogos. A primeira linha mostra o ID da partida, a fonte e o horário de atualização do mercado (? se estiver ausente). A seguir vêm o resultado, a odd americana, a decimal e a probabilidade ajustada.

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

O código procura o empate pelo nome e ignora mercados incompletos. Por isso, o contador pode ficar em zero mesmo quando há partidas. Confira as regras de liquidação e a disponibilidade local de cada cotação antes de comparar as casas.

## Quanto custa atualizar um painel?

Uma consulta padrão de um mercado em uma região usa um crédito. Em quatro horas por dia durante 20 dias, são 960 créditos com atualizações a cada cinco minutos ou 4.800 a cada minuto. Reserve créditos extras para novas tentativas e consultas adicionais.

[Criar conta grátis com 1.000 créditos por mês](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=example&utm_campaign=futebol_1x2_br&utm_content=free) · [Escolher Starter com 20.000 créditos por mês](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=futebol_1x2_br&utm_content=starter) · [Ver planos](https://parlay-api.com/pricing)
