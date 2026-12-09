/* Shared request transport and contact controls for the page and consultant. */
export const contactLabels = { email: 'Email', max: 'MAX', phone: 'Телефон', telegram: 'Telegram' };

export function configureContact(input, kind) {
  const options = {
    email: ['email', 'name@company.ru', 'email'],
    max: ['url', 'https://max.ru/u/…', 'off'],
    phone: ['tel', '+7 …', 'tel'],
    telegram: ['text', '@username', 'off'],
  };
  const [type, placeholder, autocomplete] = options[kind];
  input.type = type;
  input.placeholder = placeholder;
  input.autocomplete = autocomplete;
  input.minLength = 3;
  input.setCustomValidity('');
}

export function deliveryMessage(status) {
  return {
    queued: 'Заявка сохранена. Уведомление Holkins ожидает отправки.',
    sending: 'Заявка сохранена. Передаём уведомление в Holkins.',
    retry: 'Заявка сохранена. Повторим отправку уведомления, когда связь восстановится.',
    sent: 'Уведомление отправлено в Holkins. Ответим по указанному вами контакту.',
    unknown: 'Заявка сохранена, но подтвердить доставку уведомления пока не удалось. Повторно отправлять заявку не нужно.',
    failed: 'Заявка сохранена в журнале. Уведомление отправить не удалось; можно также написать в Holkins напрямую.',
  }[status] || 'Заявка сохранена. Статус уведомления пока неизвестен.';
}

class LeadClient {
  csrf = '';
  connecting = null;
  restarting = null;

  async request(path, method = 'GET', data, consent = false) {
    const headers = { 'Content-Type': 'application/json' };
    if (consent) headers['X-Holkins-Consent'] = '2026-10-11.1';
    if (this.csrf) headers['X-CSRF-Token'] = this.csrf;
    let response;
    try {
      response = await fetch('/api/assistant/v1' + path, {
        method, headers, credentials: 'same-origin',
        body: data ? JSON.stringify(data) : undefined,
        signal: AbortSignal.timeout(40000),
      });
    } catch {
      throw new Error('Связь прервалась. Не удалось получить подтверждение. Повторите действие или напишите в Holkins через MAX или email.');
    }
    let result;
    try { result = await response.json(); }
    catch { throw new Error('Сервис временно недоступен. Ваш текст сохранён на этом экране. Повторите действие или напишите в Holkins через MAX или email.'); }
    if (!response.ok) {
      const error = new Error(result.message || 'Не удалось выполнить запрос. Попробуйте позже.');
      error.code = result.code;
      error.status = response.status;
      if (error.code === 'session_expired') this.csrf = '';
      throw error;
    }
    return result;
  }

  async session() {
    if (!this.connecting) {
      this.connecting = this.request('/session', 'POST').then(result => {
        this.csrf = result.csrf;
        return result;
      }).finally(() => { this.connecting = null; });
    }
    return this.connecting;
  }

  async newRequest() {
    if (!this.restarting) {
      this.restarting = (async () => {
        let result = await this.session();
        if (result.state.lead) result = await this.request('/session/new', 'POST');
        this.csrf = result.csrf;
        document.dispatchEvent(new CustomEvent('holkins:request-started', { detail: result.state }));
        return result;
      })().finally(() => { this.restarting = null; });
    }
    return this.restarting;
  }
}

export const leadClient = new LeadClient();
