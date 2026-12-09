"""Bounded task memory. Evidence proves provenance, not semantic entailment."""
import re

from .schemas import ClientTask, TaskFact
from .security import redact


def normalized(text):
    return ' '.join(text.split())


def update_task(state, updates, clear=False):
    task = ClientTask.model_validate(state.get('client_task') or {})
    messages = {m['id']: m for m in state['messages'] if m['role'] == 'user'}
    latest = max(messages, default=0)
    if clear and not state.get('manual_draft'):
        # Existing explicit-clear contract also clears machine-owned memory.
        if not re.search(r'(?i)(?<!не )\b(?:отмен\w*|очист\w*|удал\w*|забуд\w*|убер\w*)\s+(?:(?:всю|мою|мой|эту|этот|текущую|старую)\s+)?(?:задач|заяв|опис|черновик|всё|все)', messages.get(latest, {}).get('text', '')):
            raise ValueError('task_clear_without_request')
        return ClientTask()
    for change in updates:
        ids = list(dict.fromkeys(e.message_id for e in change.evidence))
        for evidence in change.evidence:
            message = messages.get(evidence.message_id)
            if not message or normalized(evidence.quote) not in normalized(redact(message['text'])):
                raise ValueError('task_invalid_evidence')
        if change.field == 'uncertainty' and change.operation == 'set' and not any(
            re.search(r'(?i)не знаю|не знаем|не уверен|не определ|не решил|не выбрал|не понима|не представля|неясно|непонятно|затрудня|пока.*дума', e.quote)
            for e in change.evidence
        ):
            raise ValueError('task_unstated_uncertainty')
        old = getattr(task, change.field)
        is_list = change.field == 'constraints'
        allowed = ('add', 'remove', 'clear') if is_list else ('set', 'clear')
        if change.operation not in allowed:
            raise ValueError('task_invalid_operation')
        # Corrections/removals need current input, not an old remark replayed by the model.
        destructive = change.operation in ('clear', 'remove') or (not is_list and old and old.text != change.text)
        if destructive and latest not in ids:
            raise ValueError('task_stale_correction')
        if is_list and change.operation in ('remove', 'clear'):
            current_quotes = ' '.join(e.quote for e in change.evidence if e.message_id == latest).lower()
            explicit_all = re.search(r'(?:отмен\w*|убер\w*|удал\w*|сним\w*|очист\w*)\s+все\s+ограничен', current_quotes)
            keywords = [word[:5] for word in re.findall(r'[a-zа-яё0-9]+', change.text.lower())
                        if len(word) >= 3 and not word.startswith(('нуж','нельз','мож','тольк')) and word != 'без']
            named_constraint = any(word in current_quotes for word in keywords)
            correction = re.search(r'отмен|убер|удал|сним|разреш|можно|нужн|подключ|добав|всё-таки|все-таки|отказ', current_quotes)
            if not explicit_all and (change.operation == 'clear' or not named_constraint or not correction):
                raise ValueError('task_unconfirmed_removal')
        if change.operation == 'clear':
            setattr(task, change.field, [] if is_list else None)
        elif change.operation == 'remove':
            if not any(f.text == change.text for f in old):
                raise ValueError('task_unknown_constraint')
            task.constraints = [f for f in old if f.text != change.text]
        else:
            fact = TaskFact(text=change.text, source_message_ids=ids)
            if is_list:
                if not any(f.text == fact.text for f in old):
                    task.constraints = old + [fact]
            else:
                if not old or old.text != fact.text:
                    setattr(task, change.field, fact)
    return ClientTask.model_validate(task.model_dump())
