import { leadClient, configureContact, deliveryMessage } from './lead-client.js?v=20261011-privacy';
const standalone = document.body.classList.contains('assistant-page');
const mobileScreen = matchMedia('(max-width: 760px), (max-width: 1050px) and (pointer: coarse)');
const isOpen = () => standalone || dialog.open;
const launcher = document.createElement('button');
launcher.type = 'button';
launcher.className = 'assistant-launcher';
launcher.setAttribute('aria-controls', 'holkins-assistant');
launcher.setAttribute('aria-haspopup', 'dialog');
launcher.setAttribute('aria-label', 'Holkins AI');
launcher.title = 'Holkins AI';
launcher.innerHTML = '<img class="assistant-brand-icon" src="/favicon.svg?v=20261001-brand" width="24" height="24" alt=""><span class="assistant-launcher-label">Holkins AI</span>';

const dialog = document.createElement(standalone ? 'section' : 'dialog');
dialog.id = 'holkins-assistant';
dialog.className = standalone ? 'assistant-dialog assistant-screen' : 'assistant-dialog';
dialog.setAttribute('aria-labelledby', 'assistant-title');
dialog.innerHTML = `
  <header class="assistant-header">
    <div><p class="assistant-eyebrow">Консультант Holkins</p><h2 id="assistant-title">Holkins AI <img class="assistant-brand-icon" src="/favicon.svg?v=20261001-brand" width="24" height="24" alt=""></h2></div>
    <button type="button" class="assistant-close" aria-label="Закрыть консультанта">×</button>
  </header>
  <div class="assistant-navigation">
    <div class="assistant-tabs" role="tablist" aria-label="Консультант и заявка">
      <button id="assistant-chat-tab" type="button" role="tab" aria-selected="true" aria-controls="assistant-chat">Беседа</button>
      <button id="assistant-lead-tab" type="button" role="tab" aria-selected="false" aria-controls="assistant-lead" tabindex="-1">Заявка</button>
    </div>
    <a class="assistant-contact" href="https://holkins.ru/kontakty/">Связаться <svg class="ui-arrow" viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" focusable="false"><path d="M5 19 19 5M5 5h14v14"/></svg></a>
  </div>
  <section id="assistant-chat" class="assistant-chat" role="tabpanel" aria-labelledby="assistant-chat-tab">
    <div class="assistant-messages" role="log" aria-label="Переписка" aria-live="polite" tabindex="0">
      <p class="assistant-capability">Такой агент может отвечать и вашим клиентам и принимать заявки по правилам вашего бизнеса.</p>
      <article class="assistant-message assistant-message-ai"><span>Holkins AI</span><p>Здравствуйте! Я консультант Holkins. Помогу разобраться в наших услугах и подобрать решение для вашей задачи. Что хотите улучшить в работе?</p></article>
      <div class="assistant-suggestions assistant-starters">
        <button type="button" data-start="message">Что вы предлагаете?</button>
        <button type="button" data-start="start_ready">Знаю, что мне нужно</button>
        <button type="button" data-start="start_help">Помогите разобраться</button>
        <button type="button" data-start="start_similar">Хочу такого агента</button>
      </div>
    </div>
    <form class="assistant-compose">
      <label class="assistant-input-label" for="assistant-input">Ваше сообщение</label>
      <div><textarea id="assistant-input" maxlength="2000" rows="1" placeholder="Ваш вопрос или задача" aria-describedby="assistant-chat-privacy assistant-chat-warning" required></textarea><button class="assistant-send" type="submit" aria-label="Отправить сообщение"><svg class="ui-arrow" viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" focusable="false"><path d="M12 21V3m-7 7 7-7 7 7"/></svg></button></div>
      <p class="assistant-chat-privacy" id="assistant-chat-privacy">Отправляя сообщение, вы даёте <a href="https://holkins.ru/consent/" target="_blank" rel="noopener">согласие на обработку данных</a> и принимаете <a href="https://holkins.ru/privacy/" target="_blank" rel="noopener">политику ПД</a>.</p>
      <p class="assistant-chat-warning" id="assistant-chat-warning">Не отправляйте в чат персональные данные, пароли и документы.</p>
    </form>
  </section>
  <section id="assistant-lead" class="assistant-lead" role="tabpanel" aria-labelledby="assistant-lead-tab" hidden>
    <form class="assistant-lead-form">
      <h3>Расскажите, что вам нужно</h3><p>Достаточно задачи и удобного контакта. Детали уточним лично.</p>
      <label for="assistant-description">Описание задачи</label><textarea id="assistant-description" rows="5" minlength="5" maxlength="2500" required placeholder="Что вы хотите сделать или улучшить?"></textarea>
      <label for="assistant-name">Как к вам обращаться <span>необязательно</span></label><input id="assistant-name" maxlength="100" autocomplete="name">
      <label for="assistant-contact-type">Как с вами связаться</label><select id="assistant-contact-type"><option value="telegram">Telegram</option><option value="email">Электронная почта</option><option value="max">MAX</option><option value="phone">Телефон</option></select>
      <label for="assistant-contact">Контакт</label><input id="assistant-contact" maxlength="254" required placeholder="@username" autocomplete="off">
      <label class="assistant-privacy-consent" for="assistant-form-privacy"><input id="assistant-form-privacy" type="checkbox" required><span>Даю <a href="https://holkins.ru/consent/" target="_blank" rel="noopener">согласие на обработку персональных данных</a>. Ознакомлен с <a href="https://holkins.ru/privacy/" target="_blank" rel="noopener">политикой обработки ПД</a>.</span></label>
      <button class="button primary" type="submit">Проверить перед отправкой</button>
    </form>
    <section class="assistant-preview" hidden>
      <h3 tabindex="-1">Проверьте заявку</h3><p class="assistant-recipient">Получатель: Holkins</p>
      <dl><dt>Задача</dt><dd class="assistant-preview-description"></dd><dt>Имя</dt><dd class="assistant-preview-name"></dd><dt>Контакт</dt><dd class="assistant-preview-contact"></dd></dl>
      <p>В Telegram уйдут только эти сведения. Переписка останется в закрытом журнале владельца.</p>
      <label class="assistant-consent"><input type="checkbox"> Передать эти сведения Holkins для связи по моей заявке.</label>
      <button type="button" class="button primary assistant-confirm" disabled>Отправить заявку</button>
      <button type="button" class="assistant-edit">Изменить заявку</button>
    </section>
    <section class="assistant-result" hidden><h3 tabindex="-1">Заявка принята</h3><p class="assistant-result-status" role="status"></p><p class="assistant-lead-number"></p><p>Для новой заявки начнётся отдельный диалог. Предыдущая заявка и переписка сохранятся в журнале Holkins.</p><button type="button" class="button primary assistant-new">Отправить ещё одну заявку</button><a class="text-link" href="https://holkins.ru/kontakty/">Связаться <svg class="ui-arrow" viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" focusable="false"><path d="M5 19 19 5M5 5h14v14"/></svg></a></section>
    <button type="button" class="assistant-copy">Скопировать описание</button>
  </section>
  <div class="assistant-feedback">
    <p class="assistant-notice" role="status" aria-live="polite"></p>
    <button type="button" class="assistant-retry" hidden>Повторить отправку сообщения</button>
  </div>
  <footer class="assistant-footer">
    <details><summary>Как обрабатываются сообщения</summary><p>Сообщения обрабатываются через OpenRouter и сохраняются в закрытом журнале Holkins на 180 дней после последней активности. Резервные копии хранятся до 7 дней. Для диагностики используется Langfuse: технические события без текстов сообщений и контактов из формы. Не отправляйте пароли, токены или клиентские документы. Контакт из формы не передаётся модели. По вопросам удаления данных — <a href="mailto:info@holkins.ru">info@holkins.ru</a>. <a href="https://holkins.ru/privacy/" target="_blank" rel="noopener">Политика обработки персональных данных</a>.</p></details>
  </footer>`;
if (standalone) document.querySelector('[data-assistant-root]').replaceChildren(dialog);
else document.body.append(launcher, dialog);

const $ = (selector) => dialog.querySelector(selector);
const chatTab = $('#assistant-chat-tab');
const leadTab = $('#assistant-lead-tab');
const composer = $('.assistant-compose');
const input = $('#assistant-input');
const description = $('#assistant-description');
const leadForm = $('.assistant-lead-form');
const previewPanel = $('.assistant-preview');
const notice = $('.assistant-notice');
const seen = new Set();
const retiredSessions = new Set();
let state = null;
let connecting = null;
let busy = false;
let draftDirty = false;
let preview = null;
let pendingMessage = null;
let messageInFlight = false;
let optimisticMessage = null;
let submitId = null;
let pollTimer = null;
let trigger = launcher;
let submitting = false;
let viewportFrame = null;
const viewport = window.visualViewport;
const draftKey = 'holkins-chat-draft';
let draftRestored = false;
let draftTouched = false;

function saveDraft() {
  if (!standalone || !state) return;
  try {
    if (state.lead) { sessionStorage.removeItem(draftKey); return; }
    sessionStorage.setItem(draftKey, JSON.stringify({
      session: state.session_id, message: input.value, pendingMessage, description: description.value,
      dirty: draftDirty, name: $('#assistant-name').value,
      contactType: $('#assistant-contact-type').value, contact: $('#assistant-contact').value,
    }));
  } catch { /* The chat also works with browser storage disabled. */ }
}
function restoreDraft() {
  if (!standalone || draftRestored || !state) return;
  draftRestored = true;
  if (draftTouched) { saveDraft(); return; }
  try {
    const draft = JSON.parse(sessionStorage.getItem(draftKey) || 'null');
    if (!draft || draft.session !== state.session_id || state.lead) {
      sessionStorage.removeItem(draftKey);
      return;
    }
    input.value = String(draft.message || '').slice(0, 2000);
    if (draft.dirty) {
      draftDirty = true;
      description.value = String(draft.description || '').slice(0, 2500);
    }
    $('#assistant-name').value = String(draft.name || '').slice(0, 100);
    if (['telegram', 'email', 'max', 'phone'].includes(draft.contactType)) {
      $('#assistant-contact-type').value = draft.contactType;
      configureContact($('#assistant-contact'), draft.contactType);
    }
    $('#assistant-contact').value = String(draft.contact || '').slice(0, 254);
    const pending = draft.pendingMessage;
    if (pending && /^[0-9a-f-]{36}$/i.test(pending.request_id) &&
        Number.isInteger(pending.expected_revision) && typeof pending.text === 'string' &&
        pending.text.trim() && pending.text.length <= 2000 &&
        ['message', 'start_ready', 'start_help', 'start_similar'].includes(pending.kind) &&
        !state.messages.some(message => message.request_id === pending.request_id)) {
      pendingMessage = pending;
      showOutgoing();
      $('.assistant-retry').hidden = false;
      status('Ответ не получен. Повторите отправку сообщения.');
    }
    resizeInput();
    syncTyping();
  } catch { /* Ignore an invalid or unavailable tab-local draft. */ }
}
function updateStarters() {
  const chatStarted = Boolean(pendingMessage || state?.messages.some(message => message.role === 'user'));
  $('#assistant-chat-privacy').hidden = chatStarted;
  input.setAttribute('aria-describedby', chatStarted ? 'assistant-chat-warning' : 'assistant-chat-privacy assistant-chat-warning');
  updateHint();
  $('.assistant-starters').hidden = Boolean(pendingMessage || state?.messages.length || standalone && (input.value || document.activeElement === input));
}

function updateHint() {
  const hint = $('.assistant-hint');
  if (hint) hint.hidden = !mobileScreen.matches || dialog.dataset.view !== 'chat' || dialog.dataset.keyboard === 'true' || document.activeElement === input;
}

function resizeInput() {
  updateStarters();
  const log = $('.assistant-messages');
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  input.style.height = 'auto';
  input.style.height = `${Math.min(96, input.scrollHeight + 2)}px`;
  if (atBottom) log.scrollTop = log.scrollHeight;
}
function syncViewport() {
  viewportFrame = null;
  if (!isOpen() || (viewport && viewport.scale > 1.01)) return;
  const log = $('.assistant-messages');
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  // iOS changes the visual viewport when the keyboard opens; 100dvh can stay full-height.
  dialog.style.setProperty('--assistant-viewport-height', `${viewport?.height ?? window.innerHeight}px`);
  dialog.style.setProperty('--assistant-viewport-top', `${viewport?.offsetTop ?? 0}px`);
  dialog.dataset.keyboard = String((viewport?.height ?? window.innerHeight) < window.innerHeight - 120);
  resizeInput();
  if (atBottom) log.scrollTop = log.scrollHeight;
  const field = document.activeElement;
  const lead = $('#assistant-lead');
  if (!lead.hidden && lead.contains(field) && field.matches('input, textarea, select')) {
    const area = lead.getBoundingClientRect();
    const box = field.getBoundingClientRect();
    if (box.bottom > area.bottom - 12) lead.scrollTop += box.bottom - area.bottom + 12;
    else if (box.top < area.top + 12) lead.scrollTop += box.top - area.top - 12;
  }
}
function queueViewportSync() {
  if (isOpen() && viewportFrame === null) viewportFrame = requestAnimationFrame(syncViewport);
}
function watchViewport() {
  viewport?.addEventListener('resize', queueViewportSync);
  viewport?.addEventListener('scroll', queueViewportSync);
  window.addEventListener('resize', queueViewportSync);
  dialog.addEventListener('focusin', queueViewportSync);
  syncViewport();
}
function unwatchViewport() {
  viewport?.removeEventListener('resize', queueViewportSync);
  viewport?.removeEventListener('scroll', queueViewportSync);
  window.removeEventListener('resize', queueViewportSync);
  dialog.removeEventListener('focusin', queueViewportSync);
  cancelAnimationFrame(viewportFrame);
  viewportFrame = null;
  dialog.style.removeProperty('--assistant-viewport-height');
  dialog.style.removeProperty('--assistant-viewport-top');
}

function status(text = '') { notice.textContent = text; }
function trackAssistant(goal, placement = 'assistant', afterSend) {
  if (standalone) return true;
  return document.dispatchEvent(new CustomEvent('holkins:analytics', {
    cancelable: Boolean(afterSend),
    detail: { goal, placement, afterSend }
  }));
}

function showTab(lead, focus = true) {
  if (standalone) { showScreen(lead ? 'lead' : 'chat', focus); return; }
  const openingLead = lead && dialog.open && dialog.dataset.view !== 'lead';
  closeMenu();
  $('#assistant-privacy').hidden = true;
  $('.assistant-navigation').hidden = false;
  $('.assistant-back').hidden = true;
  dialog.dataset.view = lead ? 'lead' : 'chat';
  chatTab.setAttribute('aria-selected', String(!lead));
  leadTab.setAttribute('aria-selected', String(lead));
  chatTab.tabIndex = lead ? -1 : 0;
  leadTab.tabIndex = lead ? 0 : -1;
  $('#assistant-chat').hidden = lead;
  $('#assistant-lead').hidden = !lead;
  if (openingLead) trackAssistant('assistant_lead_open');
  if (focus) (lead ? state?.lead ? $('.assistant-result h3') : preview ? $('.assistant-preview h3') : description : input).focus();
}
function setBusy(value) {
  value = value || submitting;
  busy = value;
  composer.querySelector('button').disabled = value || Boolean(pendingMessage);
  input.readOnly = value;
  composer.setAttribute('aria-busy', String(value));
  dialog.querySelectorAll('[data-start], .assistant-next-actions button').forEach(button => { button.disabled = value; });
}
function messageElement(text, role, animate = false) {
  const article = document.createElement('article');
  article.className = `assistant-message assistant-message-${role === 'user' ? 'user' : 'ai'}`;
  if (animate) article.classList.add('assistant-message-enter');
  const label = document.createElement('span');
  label.textContent = role === 'user' ? 'Вы' : 'Holkins AI';
  const body = document.createElement('p');
  body.textContent = text;
  article.append(label, body);
  return article;
}
function showOutgoing() {
  if (optimisticMessage || !pendingMessage) return;
  const log = $('.assistant-messages');
  optimisticMessage = messageElement(pendingMessage.text, 'user', true);
  log.querySelector('.assistant-next-actions')?.remove();
  log.append(optimisticMessage);
  updateStarters();
  log.scrollTop = log.scrollHeight;
}
function syncTyping() {
  const log = $('.assistant-messages');
  const existing = log.querySelector('.assistant-typing');
  if (!messageInFlight && !state?.pending) { existing?.remove(); return; }
  if (existing) return;
  const typing = document.createElement('div');
  typing.className = 'assistant-typing';
  typing.append(document.createTextNode('Holkins AI печатает'));
  const dots = document.createElement('span');
  dots.className = 'assistant-typing-dots';
  dots.setAttribute('aria-hidden', 'true');
  dots.append(...Array.from({length: 3}, () => document.createElement('i')));
  typing.append(dots);
  log.append(typing);
}
function delivery(lead) {
  if (!lead) return;
  leadForm.hidden = true;
  previewPanel.hidden = true;
  $('.assistant-result').hidden = false;
  $('.assistant-lead-number').textContent = `Номер заявки: ${lead.id}`;
  $('.assistant-result-status').textContent = deliveryMessage(lead.status);
}
function applyState(next, animate = false) {
  animate = animate || Boolean(state?.pending);
  if (retiredSessions.has(next.session_id)) return;
  if (state && next.session_id !== state.session_id) {
    retiredSessions.add(state.session_id);
    state = null;
    seen.clear();
    $('.assistant-messages').querySelectorAll('.assistant-message').forEach((message, index) => { if (index) message.remove(); });
    $('.assistant-result').hidden = true;
    previewPanel.hidden = true;
    leadForm.hidden = false;
    preview = null;
    submitId = null;
    pendingMessage = null;
    optimisticMessage = null;
    messageInFlight = false;
    clearTimeout(pollTimer);
    $('.assistant-retry').hidden = true;
  }
  if (state && next.revision < state.revision) return;
  state = next;
  const log = $('.assistant-messages');
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 100;
  const firstMessage = pendingMessage && state.messages.find(message => message.role === 'user');
  if (firstMessage && firstMessage.request_id === pendingMessage.request_id && !seen.has(firstMessage.id)) {
    trackAssistant('assistant_first_message');
  }
  for (const message of state.messages) {
    if (seen.has(message.id)) continue;
    seen.add(message.id);
    if (message.role === 'user' && pendingMessage?.request_id === message.request_id && optimisticMessage) {
      optimisticMessage.querySelector('p').textContent = message.text;
      optimisticMessage = null;
    } else {
      log.insertBefore(messageElement(message.text, message.role, animate), optimisticMessage || log.querySelector('.assistant-typing'));
    }
  }
  syncTyping();
  updateStarters();
  log.querySelector('.assistant-next-actions')?.remove();
  if (state.offer_available && !state.pending && !state.lead && !messageInFlight) {
    const actions = document.createElement('div');
    actions.className = 'assistant-suggestions assistant-next-actions';
    const discuss = document.createElement('button');
    discuss.type = 'button';
    discuss.textContent = 'Оставить заявку';
    discuss.addEventListener('click', () => showTab(true));
    actions.append(discuss);
    log.append(actions);
  }
  if (atBottom) log.scrollTop = log.scrollHeight;
  if (!draftDirty) description.value = state.description;
  if (state.lead) delivery(state.lead);
}
async function api(path, method = 'GET', data, consent = false) {
  return leadClient.request(path, method, data, consent);
}
async function connect() {
  if (leadClient.csrf && state) return;
  if (!connecting) connecting = leadClient.session().then(result => { applyState(result.state); }).finally(() => { connecting = null; });
  return connecting;
}
function showError(error) {
  status(error.message || 'Связь прервалась. Проверьте соединение или напишите в Holkins через MAX или email.');
  if (error.code === 'session_expired') {
    if (description.value.trim()) draftDirty = true;
    leadClient.csrf = '';
    pendingMessage = null;
    status('Сессия завершена. Описание в форме сохранено на этом экране. При следующем действии начнётся новый диалог.');
  }
}
function schedulePoll(deadline = Date.now() + 60000) {
  clearTimeout(pollTimer);
  if (!isOpen() || Date.now() > deadline) return;
  pollTimer = setTimeout(async () => {
    try {
      const result = await api('/session');
      const wasPending = state?.pending;
      applyState(result.state);
      if (!state.pending) {
        setBusy(false);
        if (wasPending) status();
        if (pendingMessage && state.messages.some(message => message.request_id === pendingMessage.request_id)) {
          pendingMessage = null;
          resizeInput();
          saveDraft();
          $('.assistant-retry').hidden = true;
          setBusy(false);
        }
      }
      if (state.pending || ['queued', 'sending', 'retry'].includes(state.lead?.status)) schedulePoll(deadline);
    } catch (error) { showError(error); }
  }, 2000);
}
let openingChat = false;
window.addEventListener('pageshow', () => { openingChat = false; });

async function open(event) {
  event?.preventDefault();
  trigger = event?.currentTarget || launcher;
  const placement = trigger === launcher ? 'launcher' : trigger.closest('#contact-form') ? 'contact-form' : 'service-page';
  if (!standalone && mobileScreen.matches) {
    if (openingChat) return;
    openingChat = true;
    const destination = '/chat/?from=' + encodeURIComponent(location.pathname + location.search + location.hash);
    const goToChat = () => location.assign(destination);
    if (trackAssistant('assistant_open', placement, goToChat)) goToChat();
    return;
  }
  if (!standalone && !dialog.open) {
    dialog.showModal();
    trackAssistant('assistant_open', placement);
    watchViewport();
  }
  if (trigger.dataset.holkinsTab === 'chat') showTab(false, false);
  try {
    applyState((await leadClient.session()).state);
    restoreDraft();
    setBusy(Boolean(state.pending));
    syncTyping();
    if (state.pending || state.lead) schedulePoll();
  } catch (error) { showError(error); }
}
async function send(text, kind = 'message', retry = false) {
  if (busy || !text.trim() || pendingMessage && !retry) return;
  if (!retry) {
    pendingMessage = { request_id: crypto.randomUUID(), expected_revision: state?.revision ?? 0, text: text.trim(), kind };
    input.value = '';
    showOutgoing();
    resizeInput();
  }
  messageInFlight = true;
  setBusy(true);
  $('.assistant-retry').hidden = true;
  status();
  syncTyping();
  $('.assistant-messages').scrollTop = $('.assistant-messages').scrollHeight;
  saveDraft();
  try {
    await connect();
    if (!retry) pendingMessage.expected_revision = state.revision;
    saveDraft();
    const result = await api('/messages', 'POST', pendingMessage, true);
    messageInFlight = false;
    applyState(result.state, true);
    pendingMessage = null;
    optimisticMessage = null;
    status(result.code ? 'Можно продолжить через форму заявки или написать в Holkins напрямую.' : '');
    // An invitation never navigates away from the conversation by itself.
    if (state.pending) schedulePoll();
  } catch (error) {
    messageInFlight = false;
    const rejected = error.status >= 400 && error.status < 500;
    const original = pendingMessage;
    syncTyping();
    showError(error);
    try { applyState((await api('/session')).state); } catch { /* Keep the request identity when delivery is uncertain. */ }
    const accepted = original && state?.messages.some(message => message.request_id === original.request_id);
    if (accepted || rejected || !state) {
      if (!accepted) {
        optimisticMessage?.remove();
        if (!input.value) input.value = original?.text || text;
      }
      optimisticMessage = null;
      pendingMessage = null;
      if (accepted) { status(); if (state.pending) schedulePoll(); }
    }
    $('.assistant-retry').hidden = !pendingMessage;
  } finally {
    messageInFlight = false;
    syncTyping();
    resizeInput();
    saveDraft();
    setBusy(Boolean(state?.pending));
  }
}
launcher.addEventListener('click', open);
document.querySelectorAll('[data-holkins-open]').forEach(button => button.addEventListener('click', open));
$('.assistant-close').addEventListener('click', () => {
  if (standalone) {
    saveDraft();
    let destination = new URL('/', location.origin);
    try {
      const from = new URL(new URLSearchParams(location.search).get('from') || '/', location.origin);
      if (from.origin === location.origin && !from.pathname.startsWith('/chat')) destination = from;
    } catch { /* Direct visits return to the home page. */ }
    if (document.referrer && new URL(document.referrer).origin === location.origin && new URL(document.referrer).pathname === destination.pathname && history.length > 1) history.back();
    else location.assign(destination.href);
  } else dialog.close();
});
dialog.addEventListener('close', () => { closeMenu(); clearTimeout(pollTimer); unwatchViewport(); trigger?.focus({ preventScroll: true }); });
chatTab.addEventListener('click', () => showTab(false));
leadTab.addEventListener('click', () => showTab(true));
$('.assistant-tabs').addEventListener('keydown', event => {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
  event.preventDefault();
  const lead = event.key === 'End' || event.key !== 'Home' && chatTab.getAttribute('aria-selected') === 'true';
  showTab(lead, false);
  (lead ? leadTab : chatTab).focus();
});
dialog.querySelectorAll('[data-start]').forEach(button => button.addEventListener('click', () => send(button.textContent, button.dataset.start)));
composer.addEventListener('submit', event => { event.preventDefault(); send(input.value); });
input.addEventListener('input', resizeInput);
input.addEventListener('focus', updateStarters);
input.addEventListener('blur', updateStarters);
input.addEventListener('keydown', event => { if (!standalone && event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); if (composer.reportValidity()) send(input.value); } });
$('.assistant-retry').addEventListener('click', () => { if (pendingMessage) send(pendingMessage.text, pendingMessage.kind, true); });
description.addEventListener('input', () => { draftDirty = true; });
$('#assistant-contact-type').addEventListener('change', event => {
  const contact = $('#assistant-contact');
  contact.value = '';
  configureContact(contact, event.target.value);
});
leadForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (!leadForm.reportValidity()) return;
  const button = leadForm.querySelector('button');
  button.disabled = true;
  trackAssistant('lead_form_submit');
  status('Подготавливаем заявку к проверке…');
  try {
    await connect();
    preview = await api('/lead-preview', 'POST', { expected_revision: state.revision, description: description.value.trim(), name: $('#assistant-name').value.trim(), contact_type: $('#assistant-contact-type').value, contact: $('#assistant-contact').value.trim() }, true);
    state.revision = preview.revision;
    state.description = preview.payload.description;
    draftDirty = false;
    submitId = crypto.randomUUID();
    $('.assistant-preview-description').textContent = preview.payload.description;
    $('.assistant-preview-name').textContent = preview.payload.name || 'Не указано';
    $('.assistant-preview-contact').textContent = preview.payload.contact;
    $('.assistant-consent input').checked = false;
    $('.assistant-confirm').disabled = true;
    leadForm.hidden = true;
    previewPanel.hidden = false;
    trackAssistant('lead_review_open');
    $('.assistant-preview h3').focus({ preventScroll: true });
    $('#assistant-lead').scrollTop = 0;
    status('Заявка пока не отправлена. Проверьте сведения и подтвердите передачу в Holkins.');
  } catch (error) { await recoverLeadError(error); }
  finally { button.disabled = false; }
});
$('.assistant-edit').addEventListener('click', () => { previewPanel.hidden = true; leadForm.hidden = false; preview = null; status(); description.focus(); });
$('.assistant-consent input').addEventListener('change', event => { $('.assistant-confirm').disabled = !event.target.checked || submitting; });
$('.assistant-confirm').addEventListener('click', async () => {
  if (!preview || !$('.assistant-consent input').checked || submitting) return;
  submitting = true;
  setBusy(true);
  $('.assistant-confirm').disabled = true;
  $('.assistant-edit').disabled = true;
  $('.assistant-consent input').disabled = true;
  status('Сохраняем заявку…');
  try {
    const lead = await api('/leads', 'POST', { request_id: submitId, preview_id: preview.preview_id, confirmed: true });
    state.lead = lead;
    saveDraft();
    delivery(lead);
    document.dispatchEvent(new CustomEvent('holkins:lead-submitted', { detail: { lead, placement: 'assistant' } }));
    $('.assistant-result h3').focus({ preventScroll: true });
    $('#assistant-lead').scrollTop = 0;
    status('Заявка сохранена. Повторно отправлять её не нужно.');
    schedulePoll();
  } catch (error) { await recoverLeadError(error); }
  finally {
    submitting = false;
    setBusy(Boolean(state?.pending));
    $('.assistant-confirm').disabled = !$('.assistant-consent input').checked;
    $('.assistant-edit').disabled = false;
    $('.assistant-consent input').disabled = false;
  }
});
async function recoverLeadError(error) {
  showError(error);
  if (['already_submitted', 'preview_expired', 'revision_conflict', 'session_expired', 'csrf'].includes(error.code)) {
    draftDirty = true;
    preview = null;
    submitId = null;
    previewPanel.hidden = true;
    leadForm.hidden = false;
    $('.assistant-consent input').checked = false;
    $('.assistant-confirm').disabled = true;
    try { applyState((await leadClient.session()).state); } catch { /* Preserve the editable text. */ }
    if (!state?.lead) description.focus();
  }
}
$('.assistant-new').addEventListener('click', async event => {
  const button = event.currentTarget;
  if (busy || submitting) return;
  button.disabled = true;
  status('Открываем новую заявку…');
  try {
    await leadClient.newRequest();
    showTab(true);
    status('Новая заявка. Можно заполнить форму или вернуться к беседе.');
  } catch (error) { showError(error); }
  finally { button.disabled = false; }
});
document.addEventListener('holkins:request-started', event => {
  draftDirty = false;
  input.value = '';
  if (standalone) {
    $('#assistant-name').value = '';
    $('#assistant-contact').value = '';
  }
  resizeInput();
  applyState(event.detail);
  $('.assistant-consent input').checked = false;
  $('#assistant-form-privacy').checked = false;
  $('.assistant-confirm').disabled = true;
  setBusy(Boolean(state.pending));
  saveDraft();
});
$('.assistant-copy').addEventListener('click', async () => {
  try { await navigator.clipboard.writeText(description.value); status('Описание скопировано. Его можно отправить в Holkins через MAX или email.'); }
  catch { description.focus(); description.select(); status('Выделили описание — скопируйте его обычным способом.'); }
});
document.addEventListener('holkins:lead-submitted', event => {
  if (state) { state.lead = event.detail.lead; delivery(state.lead); }
});

function closeMenu(focus = false) {
  $('#assistant-menu').hidden = true;
  $('.assistant-menu-toggle').setAttribute('aria-expanded', 'false');
  if (focus) $('.assistant-menu-toggle').focus({ preventScroll: true });
}
function showScreen(view, focus = true) {
  closeMenu();
  dialog.dataset.view = view;
  updateHint();
  for (const name of ['chat', 'lead', 'privacy']) $('#assistant-' + name).hidden = name !== view;
  $('#assistant-title').textContent = { chat: 'Holkins AI', lead: 'Заявка', privacy: 'О данных' }[view];
  $('.assistant-back').hidden = view === 'chat';
  const feedback = $('.assistant-feedback');
  if (view === 'chat') composer.before(feedback);
  else if (view === 'lead') $('#assistant-lead').prepend(feedback);
  // Opening a section should not summon the keyboard before the visitor chooses a field.
  if (focus) $('#assistant-title').focus({ preventScroll: true });
  queueViewportSync();
}

function setupMenu() {
  const header = $('.assistant-header');
  const back = document.createElement('button');
  back.type = 'button';
  back.className = 'assistant-back';
  back.setAttribute('aria-label', 'Вернуться к беседе');
  back.innerHTML = '<svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="m14 6-6 6 6 6"/></svg>';
  header.prepend(back);
  back.hidden = true;
  back.addEventListener('click', () => standalone ? showScreen('chat') : showTab(false));
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'assistant-menu-toggle';
  toggle.setAttribute('aria-label', 'Меню чата');
  toggle.setAttribute('aria-expanded', 'false');
  toggle.setAttribute('aria-controls', 'assistant-menu');
  toggle.innerHTML = '<svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/></svg>';
  $('.assistant-close').before(toggle);
  if (standalone) $('.assistant-close').setAttribute('aria-label', 'Вернуться на сайт');
  $('.assistant-close').innerHTML = '<svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg>';
  const menu = document.createElement('nav');
  menu.id = 'assistant-menu';
  menu.className = 'assistant-menu';
  menu.setAttribute('aria-label', 'Действия чата');
  menu.hidden = true;
  menu.innerHTML = '<button type="button" data-view="chat">Беседа</button><button type="button" data-view="lead">Заявка</button><a href="https://holkins.ru/kontakty/">Связаться с Holkins</a><button type="button" data-view="privacy">Как обрабатываются сообщения</button>';
  header.append(menu);
  toggle.addEventListener('click', () => {
    if (!menu.hidden) { closeMenu(true); return; }
    menu.hidden = false;
    toggle.setAttribute('aria-expanded', 'true');
    menu.querySelector('button').focus({ preventScroll: true });
  });
  menu.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click', () => {
    const view = button.dataset.view;
    if (standalone) { showScreen(view); return; }
    if (view !== 'privacy') { showTab(view === 'lead'); return; }
    closeMenu();
    dialog.dataset.view = 'privacy';
    $('.assistant-navigation').hidden = true;
    $('#assistant-chat').hidden = true;
    $('#assistant-lead').hidden = true;
    $('#assistant-privacy').hidden = false;
    back.hidden = false;
    $('#assistant-privacy h2').focus({ preventScroll: true });
  }));
  dialog.addEventListener('click', event => { if (!menu.contains(event.target) && !toggle.contains(event.target)) closeMenu(); });
  dialog.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !menu.hidden) { event.preventDefault(); closeMenu(true); }
  });
  const privacy = document.createElement('section');
  privacy.id = 'assistant-privacy';
  privacy.className = 'assistant-privacy';
  privacy.hidden = true;
  privacy.setAttribute('aria-labelledby', 'assistant-privacy-title');
  privacy.innerHTML = '<h2 id="assistant-privacy-title" tabindex="-1">Как обрабатываются сообщения</h2>';
  privacy.append($('.assistant-footer p'));
  if (standalone) {
    const draftNote = document.createElement('p');
    draftNote.textContent = 'Неотправленный текст и поля формы временно сохраняются в этой вкладке браузера, чтобы не потеряться при возврате на сайт. После отправки заявки этот черновик удаляется.';
    privacy.append(draftNote);
  }
  $('.assistant-footer').replaceWith(privacy);
}
setupMenu();

if (standalone) {
  const title = document.createElement('h1');
  title.id = 'assistant-title';
  title.tabIndex = -1;
  $('#assistant-title').replaceWith(title);
  $('.assistant-eyebrow').remove();
  $('.assistant-capability').remove();
  const hint = document.createElement('p');
  hint.className = 'assistant-hint';
  hint.textContent = 'Такой консультант может быть и у вас';
  $('.assistant-header').after(hint);
  $('.assistant-navigation').hidden = true;
  input.placeholder = 'Сообщение…';
  input.enterKeyHint = 'enter';
  for (const name of ['chat', 'lead']) {
    $('#assistant-' + name).removeAttribute('role');
    $('#assistant-' + name).removeAttribute('aria-labelledby');
    $('#assistant-' + name).setAttribute('aria-label', name === 'chat' ? 'Беседа' : 'Заявка');
  }
  showScreen('chat', false);
  const rememberDraft = () => { draftTouched = true; saveDraft(); };
  dialog.addEventListener('input', rememberDraft);
  dialog.addEventListener('change', rememberDraft);
  window.addEventListener('pagehide', () => { saveDraft(); clearTimeout(pollTimer); unwatchViewport(); });
  window.addEventListener('pageshow', event => { if (event.persisted) { watchViewport(); open(); } });
  watchViewport();
  open();
} else {
  const updateLauncher = () => {
    if (mobileScreen.matches) launcher.removeAttribute('aria-haspopup');
    else launcher.setAttribute('aria-haspopup', 'dialog');
  };
  mobileScreen.addEventListener('change', updateLauncher);
  updateLauncher();
}
