'use strict';

// ── formulário de orçamento: validação, preview da imagem e envio sem reload ──
(() => {
  const form = document.getElementById('orc-form');
  if (!form) return;

  const enviar   = document.getElementById('orc-enviar');
  const formErro = document.getElementById('form-erro');
  const sucesso  = document.getElementById('orc-sucesso');
  const waLink   = document.getElementById('wa-link');

  const inputImg = document.getElementById('referencia');
  const preview  = document.getElementById('ref-preview');
  const refNome  = document.getElementById('ref-nome');
  const remover  = document.getElementById('ref-remover');

  const MAX_BYTES = 25 * 1024 * 1024;     // arquivo original; o navegador reduz antes de enviar
  // mensagens no idioma da página (vêm do template, em data-msgs)
  const M = JSON.parse(form.dataset.msgs || '{}');
  const TIPOS = ['image/jpeg', 'image/png', 'image/webp'];

  // ── erros por campo ──
  function setErro(campo, msg) {
    const f = form.querySelector(`[data-campo="${campo}"]`);
    if (!f) return;
    f.classList.toggle('tem-erro', !!msg);
    f.querySelector(':scope > .erro').textContent = msg || '';
    // "contato" vale para os dois campos: destaca whatsapp e e-mail juntos
    if (campo === 'contato') ['whatsapp', 'email'].forEach(c =>
      form.querySelector(`[data-campo="${c}"]`).classList.toggle('tem-erro', !!msg));
  }

  function limparErros() {
    form.querySelectorAll('[data-campo]').forEach(f => setErro(f.dataset.campo, ''));
    formErro.textContent = M.confira;
    formErro.hidden = true;
  }

  function mostrarErros(erros) {
    Object.entries(erros).forEach(([c, m]) => setErro(c, m));
    if (erros.form) formErro.textContent = erros.form;
    formErro.hidden = false;
    const primeiro = form.querySelector('.tem-erro');
    if (primeiro) primeiro.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  // espelha a validação do servidor (orcamento.validar)
  function validar() {
    const v = n => (form.elements[n].value || '').trim();
    const erros = {};
    if (v('nome').length < 2) erros.nome = M.nome;
    const dig = v('whatsapp').replace(/\D/g, '');
    if (!v('whatsapp') && !v('email')) erros.contato = M.contato;
    else {
      if (v('whatsapp') && (dig.length < 8 || dig.length > 15)) erros.whatsapp = M.whatsapp;
      if (v('email') && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v('email'))) erros.email = M.email;
    }
    if (!v('regiao'))  erros.regiao  = M.regiao;
    if (!v('estilo'))  erros.estilo  = M.estilo;
    if (!v('tamanho')) erros.tamanho = M.tamanho;
    if (v('descricao').length < 10) erros.descricao = M.descricao;
    const f = inputImg.files[0];
    if (f && !TIPOS.includes(f.type)) erros.referencia = M.tipo;
    else if (f && f.size > MAX_BYTES) erros.referencia = M.grande;
    return erros;
  }

  // limpa o erro do campo assim que a pessoa corrige
  form.addEventListener('input', e => {
    const f = e.target.closest('[data-campo]');
    if (f && f.classList.contains('tem-erro')) setErro(f.dataset.campo, '');
    if (e.target.name === 'whatsapp' || e.target.name === 'email') setErro('contato', '');
  });

  // ── preview da imagem ──
  function resetImg() {
    inputImg.value = '';
    preview.hidden = true;
    preview.removeAttribute('src');
    refNome.textContent = M.escolher;
    remover.hidden = true;
  }

  inputImg.addEventListener('change', () => {
    const f = inputImg.files[0];
    if (!f) return resetImg();
    refNome.textContent = f.name.length > 28 ? f.name.slice(0, 25) + '…' : f.name;
    remover.hidden = false;
    if (TIPOS.includes(f.type)) {
      preview.src = URL.createObjectURL(f);
      preview.hidden = false;
    }
    setErro('referencia', '');
  });

  remover.addEventListener('click', e => { e.preventDefault(); resetImg(); });

  // ── envio ──
  form.addEventListener('submit', async e => {
    e.preventDefault();
    limparErros();

    const erros = validar();
    if (Object.keys(erros).length) return mostrarErros(erros);

    enviar.disabled = true;
    enviar.textContent = M.enviando;

    try {
      const dados = new FormData(form);
      const ref = inputImg.files[0];
      if (ref) {
        const menor = await window.reduzirImagem(ref, 1600);
        dados.set('referencia', menor, menor.name);
      }
      const resp = await fetch(form.action || window.location.pathname, {
        method: 'POST',
        body: dados,
        headers: { 'X-Requested-With': 'fetch' },
      });
      const json = await resp.json().catch(() => ({}));

      if (!resp.ok || !json.ok) {
        mostrarErros(json.erros || {});
        if (!json.erros) formErro.textContent = M.falha;
        return;
      }

      if (json.whatsapp_url) waLink.href = json.whatsapp_url;
      form.hidden = true;
      sucesso.classList.add('on');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch {
      formErro.textContent = M.offline;
      formErro.hidden = false;
    } finally {
      enviar.disabled = false;
      enviar.textContent = M.enviar;
    }
  });
})();
