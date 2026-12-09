"""Reviewed public offers, shared by the context builder and price renderer."""
import json
from pathlib import Path

CATALOG = json.loads((Path(__file__).parent / 'knowledge/offers.json').read_text())
OFFERS = {offer['id']: offer for offer in CATALOG['offers']}


def price_text(identifiers):
    lines = []
    for identifier in dict.fromkeys(identifiers):
        if identifier not in OFFERS:
            raise ValueError('unknown_offer')
        offer = OFFERS[identifier]
        amount = f"от {offer['price_from']:,} ₽ за разработку".replace(',', ' ') if offer['price_from'] else 'стоимость определяется индивидуально по задаче'
        lines.append(f"{offer['title']} — {amount}.")
    if lines:
        lines.append(CATALOG['caveat'] if any(OFFERS[i]['price_from'] for i in identifiers) else 'Итоговую смету согласуем до разработки. Модели, серверы, лицензии, платные сервисы, сопровождение и доработки оплачиваются отдельно.')
    return '\n'.join(lines)
