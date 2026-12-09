'use strict';

// confirmação antes de ações destrutivas: <form data-confirmar="..."> ou <button data-confirmar="...">
document.addEventListener('submit', e => {
  const form = e.target;
  const botao = e.submitter;
  const msg = (botao && botao.dataset.confirmar) || form.dataset.confirmar;
  if (msg && !window.confirm(msg)) e.preventDefault();
}, true);

// responder pelo whatsapp: registra a mensagem no histórico e abre a conversa já escrita
document.addEventListener('submit', async e => {
  const botao = e.submitter;
  if (e.defaultPrevented || !botao || !('wa' in botao.dataset)) return;
  e.preventDefault();
  const form = e.target;
  const aba = window.open('', '_blank');          // abre já no clique, para o navegador não bloquear
  if (aba) aba.opener = null;
  const dados = new FormData(form);
  dados.set('canal', 'whatsapp');
  try {
    const r = await fetch(form.action, { method: 'POST', body: dados, headers: { 'X-Requested-With': 'fetch' } });
    const j = await r.json();
    if (!j.ok) { if (aba) aba.close(); window.alert(j.erro || 'não foi possível registrar a mensagem'); return; }
    if (aba) aba.location = j.url; else window.location = j.url;
    setTimeout(() => window.location.reload(), 600);
  } catch {
    if (aba) aba.close();
    const canal = Object.assign(document.createElement('input'), { type: 'hidden', name: 'canal', value: 'whatsapp' });
    form.appendChild(canal);
    form.submit();                                  // sem JS de rede: registra e volta para a página
  }
});
