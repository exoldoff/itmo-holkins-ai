import json
import re
import sqlite3
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest

from holkins_ai.app import API
from holkins_ai.providers import Completion, OpenRouter, validate_answer, render_answer
from holkins_ai.schemas import ClientTask, TaskUpdate
from holkins_ai.store import Store
from holkins_ai.task_memory import update_task
from test_assistant import client, settings, send, preview, submit


def update(field, text, mid=1, quote=None, operation='set'):
    return TaskUpdate(field=field, operation=operation, text=text,
                      evidence=[{'message_id': mid, 'quote': quote if quote is not None else text}])


def state(text='Пекарня', **extra):
    return {'messages': [{'id': 1, 'role': 'user', 'text': text}], 'client_task': {}, **extra}


def test_partial_updates_preserve_unknowns_and_prior_constraints():
    original = update_task(state('Пекарня, без CRM'), [update('business', 'Пекарня'), update('constraints', 'Без CRM', quote='без CRM', operation='add')])
    saved = state('Пекарня, без CRM', client_task=original.model_dump())
    saved['messages'].append({'id': 2, 'role': 'user', 'text': 'Пока не знаю, что нужно'})
    changed = update_task(saved, [update('uncertainty', 'Не выбрано направление', 2, 'Пока не знаю, что нужно')])
    assert changed.business == original.business
    assert changed.constraints == original.constraints
    assert changed.request is None and changed.outcome is None


@pytest.mark.parametrize('evidence_id,quote', [(99, 'Пекарня'), (2, 'Пекарня'), (1, 'CRM нужна')])
def test_evidence_rejects_foreign_assistant_and_invented_quote(evidence_id, quote):
    s = state(); s['messages'].append({'id': 2, 'role': 'assistant', 'text': 'Пекарня'})
    with pytest.raises(ValueError, match='task_invalid_evidence'):
        update_task(s, [update('business', 'Пекарня', evidence_id, quote)])


def test_correction_requires_latest_message_and_removes_exact_constraint():
    s = state('Доски без CRM')
    s['client_task'] = update_task(s, [update('request', 'Доски'), update('constraints', 'Без CRM', quote='без CRM', operation='add')]).model_dump()
    s['messages'].append({'id': 3, 'role': 'user', 'text': 'Теперь фанера. CRM всё-таки нужна'})
    with pytest.raises(ValueError, match='task_stale_correction'):
        update_task(s, [update('request', 'Другие доски', 1, 'Доски')])
    changed = update_task(s, [update('request', 'Фанера', 3, 'Теперь фанера'), update('constraints', 'Без CRM', 3, 'CRM всё-таки нужна', 'remove')])
    assert changed.request.text == 'Фанера' and changed.constraints == []


def test_explicit_clear_and_manual_draft_ownership():
    s = state('Нужен сайт')
    s['client_task'] = update_task(s, [update('request', 'Нужен сайт')]).model_dump()
    with pytest.raises(ValueError, match='task_clear_without_request'):
        update_task(s, [], clear=True)
    s['messages'].append({'id': 2, 'role': 'user', 'text': 'Отменяю задачу'})
    assert update_task(s, [], clear=True) == ClientTask()
    s['manual_draft'] = True
    assert update_task(s, [], clear=True).request.text == 'Нужен сайт'


def test_memory_is_encrypted_atomic_idempotent_and_resets_for_new_request(client):
    provider = client.app.state.provider
    async def complete(payload):
        provider.calls.append(payload)
        mid = int(re.search(r'message_id=(\d+)', payload['messages'][-1]['content'])[1])
        answer = {**provider.answer, 'description': 'Добрый день! У нас пекарня. Хотим разобраться.',
                  'task_updates': [update('business', 'Пекарня', mid, 'пекарня').model_dump()]}
        return Completion(json.dumps(answer), cost=10)
    provider.complete = complete
    before = client.get(API+'/session').json()['state']
    body = {'request_id':str(uuid4()), 'expected_revision':before['revision'], 'text':'У нас пекарня, хотим разобраться'}
    result = client.post(API+'/messages',json=body).json()
    assert result['state']['client_task']['business']['text'] == 'Пекарня'
    assert client.post(API+'/messages',json=body).json() == result
    assert len(provider.calls) == 1
    store = client.app.state.store
    with store.connect() as db:
        raw = db.execute('SELECT client_task_enc FROM sessions WHERE id=?',(before['session_id'],)).fetchone()[0]
    assert 'Пекарня' not in raw and store.unpack(raw) == result['state']['client_task']
    assert Store(store.settings).state(before['session_id'])['client_task'] == result['state']['client_task']
    submit(client, preview(client))
    successor = client.post(API+'/session/new').json()['state']
    assert successor['client_task'] == ClientTask().model_dump()


def test_v4_migration_preserves_drafts_and_is_repeatable(settings):
    root = Path(__file__).parents[1]/'holkins_ai/migrations'
    with sqlite3.connect(settings.database) as db:
        db.execute('CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY)')
        for version in range(1,5):
            db.executescript(next(root.glob(f'{version:03}_*.sql')).read_text())
            db.execute('INSERT INTO schema_migrations VALUES (?)',(version,))
        db.execute("INSERT INTO sessions(id,token_hash,created_at,active_at,draft_enc,manual_draft) VALUES ('old','hash',0,0,'unchanged',1)")
    Store(settings).migrate()
    with sqlite3.connect(settings.database) as db:
        assert db.execute('SELECT draft_enc,manual_draft,client_task_enc FROM sessions').fetchone() == ('unchanged',1,None)
        assert db.execute('SELECT count(*) FROM schema_migrations').fetchone()[0] == 6


def test_normal_message_continues_without_forcing_form_and_cooldown_is_durable(client):
    client.app.state.provider.answer.update(action='review', description='Добрый день! Нужен сайт.')
    first=send(client,'Нужен сайт').json()['state']; assert first['offer_available']
    for text, remaining in [('Как работает?',1),('А если сбой?',0)]:
        result=send(client,text).json()['state']
        assert not result['offer_available'] and result['offer_cooldown']==remaining
        assert client.get(API+'/session').json()['state']==result
    assert send(client,'Хорошо').json()['state']['offer_available']


def test_repair_contains_specific_error_and_is_bounded(client):
    provider=client.app.state.provider
    async def complete(payload):
        provider.calls.append(payload)
        answer={**provider.answer,'source_ids':['invented']} if len(provider.calls)==1 else provider.answer
        return Completion(json.dumps(answer),cost=10)
    provider.complete=complete
    result=send(client,'Что предлагаете?').json()
    assert result['code'] is None and len(provider.calls)==2
    assert 'unknown_source' in provider.calls[1]['messages'][-1]['content']
    assert 'недоверенные данные' in provider.calls[1]['messages'][-2]['content']
    with client.app.state.store.connect() as db:
        assert db.execute('SELECT count(*),sum(billed_micros) FROM llm_calls').fetchone()[:] == (2,20)


def test_invalid_updates_do_not_partially_commit(client):
    client.app.state.provider.answer.update(description='Чужой черновик',task_updates=[update('request','Чужая задача',999,'не существует').model_dump()])
    result=send(client,'Нужен сайт').json()
    assert result['code']=='invalid_answer' and result['state']['description']==''
    assert result['state']['client_task']==ClientTask().model_dump()
    assert len(client.app.state.provider.calls)==2


def test_compaction_keeps_memory_and_schema_is_strict(settings):
    task=update_task(state(),[update('business','Пекарня')]).model_dump()
    s={'mode':'consult','description':'', 'client_task':task,'messages':[{'id':i,'role':'user' if i%2 else 'assistant','text':'Длинный текст '*100} for i in range(1,50)]}
    payload,_=OpenRouter(settings,None).build(s)
    assert json.loads(payload['messages'][1]['content'])['client_task']==task
    assert len(payload['messages']) < 52
    assert '[message_id=49]' in payload['messages'][-1]['content']
    schema=payload['response_format']['json_schema']['schema']
    assert set(schema['required'])==set(schema['properties'])
    for item in schema['$defs'].values():
        assert item['additionalProperties'] is False and set(item['required'])==set(item['properties'])


def test_catalog_renders_prices_and_customer_prices_do_not_trigger_sales():
    answer={'reply':'Для вашего каталога можно учитывать стулья по 9500 рублей.', 'description':'','action':'answer','source_ids':['agents']}
    assert validate_answer(json.dumps(answer),state('Стулья по 9500 рублей')).pricing_offer_ids==[]
    with pytest.raises(ValueError,match='unsupported_price'):
        validate_answer(json.dumps({**answer,'reply':'Разработка будет стоить 9500 рублей.'}),state('Бюджет 9500 рублей'))
    selected=validate_answer(json.dumps({**answer,'reply':'Вот опубликованные условия.', 'pricing_offer_ids':['consultant']}))
    assert '50 000 ₽' in render_answer(selected) and 'оплачиваются отдельно' in render_answer(selected)
    custom=validate_answer(json.dumps({**answer,'reply':'Оценим по задаче.', 'pricing_offer_ids':['custom']}))
    assert 'индивидуально' in render_answer(custom) and '100 000' not in render_answer(custom)


def test_repeated_fact_preserves_original_provenance():
    s = state('Без CRM')
    s['client_task'] = update_task(s, [update('constraints', 'Без CRM', operation='add')]).model_dump()
    s['messages'].append({'id': 2, 'role': 'user', 'text': 'Остальное без изменений'})
    result = update_task(s, [update('constraints', 'Без CRM', 2, 'Остальное без изменений', 'add')])
    assert result.constraints[0].source_message_ids == [1]


def test_missing_details_are_not_explicit_uncertainty():
    with pytest.raises(ValueError, match='task_unstated_uncertainty'):
        update_task(state('Хотим подбор по каталогу'), [update('uncertainty', 'Канал не выбран', quote='Хотим подбор по каталогу')])


def test_unsolicited_prices_are_not_rendered():
    answer = {'reply':'Подойдёт консультант.', 'description':'','action':'answer', 'source_ids':['agents'], 'pricing_offer_ids':['consultant']}
    assert '50 000' not in render_answer(validate_answer(json.dumps(answer), state('Нужен консультант по нашему прайсу')))
    assert '50 000' in render_answer(validate_answer(json.dumps(answer), state('Сколько стоит консультант?')))


@pytest.mark.parametrize("model_description", ["Другой текст", "Мой ручной текст", ""])
def test_manual_draft_does_not_allow_promise_to_add(client, model_description):
    send(client, "Хочу подготовить заявку", "start_ready")
    before=client.get(API+'/session').json()['state']
    assert client.patch(API+'/draft',json={'expected_revision':before['revision'],'description':'Мой ручной текст'}).status_code == 200
    client.app.state.provider.answer.update(reply='Понял, добавим уведомления.',description=model_description)
    result=send(client,'Добавь уведомления в заявку').json()['state']
    assert result['description']=='Мой ручной текст'
    assert 'Ручной черновик оставлен без изменений' in result['messages'][-1]['text']


def test_uncertain_provider_failure_never_retries(client):
    from holkins_ai.providers import ProviderFailure
    client.app.state.provider.failure=ProviderFailure('http_502',retryable=True,known_zero=False)
    assert send(client,'Нужен консультант').json()['code']=='http_502'
    assert len(client.app.state.provider.calls)==1


def test_client_product_price_with_agent_mention():
    answer={'reply':'Консультант сможет показывать стулья по 9500 рублей из вашего каталога.', 'description':'','action':'answer','source_ids':['agents']}
    assert validate_answer(json.dumps(answer),state('Стулья по 9500 рублей')).reply==answer['reply']


def test_technical_retry_and_validation_share_two_attempts(client):
    from holkins_ai.providers import ProviderFailure
    provider = client.app.state.provider
    async def complete(payload):
        provider.calls.append(payload)
        if len(provider.calls)==1:
            raise ProviderFailure('connection',retryable=True,known_zero=True)
        return Completion('not valid JSON',cost=10)
    provider.complete=complete
    assert send(client,'Нужен консультант').json()['code']=='invalid_answer'
    assert len(provider.calls)==2


def test_final_invalid_answer_preserves_prior_task_and_draft(client):
    provider=client.app.state.provider
    async def complete(payload):
        provider.calls.append(payload)
        if len(provider.calls)>1:
            return Completion('not valid JSON',cost=10)
        mid=int(re.search(r'message_id=(\d+)',payload['messages'][-1]['content'])[1])
        return Completion(json.dumps({**provider.answer,'description':'Добрый день! Нужен сайт.',
            'task_updates':[update('request','Нужен сайт',mid).model_dump()]}),cost=10)
    provider.complete=complete
    original=send(client,'Нужен сайт').json()['state']
    failed=send(client,'Давай уточним').json()
    assert failed['code']=='invalid_answer'
    assert failed['state']['client_task']==original['client_task']
    assert failed['state']['description']==original['description']


def test_schema_repair_reports_field_without_echoing_sensitive_input(client):
    provider=client.app.state.provider
    async def complete(payload):
        provider.calls.append(payload)
        return Completion(json.dumps({**provider.answer,'action':'invalid'}) if len(provider.calls)==1 else json.dumps(provider.answer),cost=10)
    provider.complete=complete
    assert send(client,'Что предлагаете?').json()['code'] is None
    assert 'action:literal_error' in provider.calls[1]['messages'][-1]['content']


def test_repeating_client_budget_is_not_a_holkins_quote():
    answer={'reply':'Вы назвали бюджет 9500 рублей на разработку.', 'description':'','action':'answer','source_ids':[]}
    assert validate_answer(json.dumps(answer),state('Бюджет 9500 рублей')).reply==answer['reply']


def test_client_budget_does_not_authorize_model_price_prose():
    answer={'reply':'Цена консультанта 9500 рублей.', 'description':'','action':'answer','source_ids':['pricing']}
    with pytest.raises(ValueError,match='unsupported_price'):
        validate_answer(json.dumps(answer),state('Бюджет 9500 рублей'))


def test_unchanged_remainder_cannot_remove_constraints():
    s=state('Нужны доски без CRM')
    s['client_task']=update_task(s,[update('constraints','Без CRM',quote='без CRM',operation='add')]).model_dump()
    s['messages'].append({'id':2,'role':'user','text':'Ищем фанеру. Остальное без изменений.'})
    with pytest.raises(ValueError,match='task_unconfirmed_removal'):
        update_task(s,[update('constraints','Без CRM',2,'Остальное без изменений.','remove')])
    with pytest.raises(ValueError,match='task_unconfirmed_removal'):
        update_task(s,[update('constraints','',2,'Остальное без изменений.','clear')])


def test_cancelling_a_requirement_does_not_clear_entire_task():
    with pytest.raises(ValueError,match='task_clear_without_request'):
        update_task(state('CRM отменяем, задачу оставь'),[],clear=True)
