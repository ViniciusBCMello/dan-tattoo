'use strict';

(() => {
  // ── preview antes de publicar + arrastar e soltar ──
  const input = document.getElementById('fotos');
  const zona = document.getElementById('dropzone');
  const prev = document.getElementById('previews');
  const texto = document.getElementById('drop-texto');
  const publicar = document.getElementById('btn-publicar');
  const LIMITE = 40 * 1024 * 1024, LIMITE_ARQ = 10 * 1024 * 1024;

  function mostrar() {
    prev.innerHTML = '';
    const arqs = Array.from(input.files);
    let total = 0, grandes = 0;
    arqs.forEach(f => {
      total += f.size;
      if (f.size > LIMITE_ARQ) grandes++;
      const img = document.createElement('img');
      img.src = URL.createObjectURL(f);
      img.alt = f.name;
      prev.appendChild(img);
    });
    const mb = (total / 1024 / 1024).toFixed(1);
    if (!arqs.length) texto.textContent = 'toque para escolher fotos, ou arraste aqui';
    else if (grandes) texto.textContent = `${grandes} foto(s) passam de 10 MB — escolha outras`;
    else if (total > LIMITE) texto.textContent = `${arqs.length} foto(s) · ${mb} MB — passa de 40 MB, envie em partes`;
    else texto.textContent = `${arqs.length} foto(s) selecionada(s) · ${mb} MB`;
    publicar.disabled = !arqs.length || grandes > 0 || total > LIMITE;
  }

  if (input) {
    input.addEventListener('change', mostrar);
    ['dragenter', 'dragover'].forEach(ev => zona.addEventListener(ev, e => {
      e.preventDefault(); zona.classList.add('sobre');
    }));
    ['dragleave', 'drop'].forEach(ev => zona.addEventListener(ev, e => {
      e.preventDefault(); zona.classList.remove('sobre');
    }));
    zona.addEventListener('drop', e => { input.files = e.dataTransfer.files; mostrar(); });

    document.getElementById('form-upload').addEventListener('submit', () => {
      publicar.disabled = true; publicar.textContent = 'publicando…';
    });
  }

  function avisar(foto, j) {
    foto.classList.toggle('oculta', !j.visivel);
    foto.querySelector('.foto-aviso').textContent =
      j.visivel ? '' : (j.destaque ? 'só no início (★)' : 'fora do site');
  }

  // ── visível / oculta na galeria, sem recarregar ──
  document.querySelectorAll('.js-visivel').forEach(form => {
    form.addEventListener('submit', async e => {
      e.preventDefault();
      const btn = form.querySelector('button');
      try {
        const r = await fetch(form.action, {
          method: 'POST', body: new FormData(form),
          headers: { 'X-Requested-With': 'fetch' },
        });
        const j = await r.json();
        if (!j.ok) return;
        btn.setAttribute('aria-pressed', !j.visivel);
        btn.title = j.visivel ? 'ocultar da galeria' : 'mostrar na galeria';
        btn.querySelector('span').textContent = j.visivel ? 'visível' : 'oculta';
        btn.querySelector('.risco').toggleAttribute('hidden', j.visivel);
        avisar(form.closest('.foto'), j);
      } catch { form.submit(); }
    });
  });

  // ── destaque sem recarregar a página ──
  document.querySelectorAll('.js-destaque').forEach(form => {
    form.addEventListener('submit', async e => {
      e.preventDefault();
      const btn = form.querySelector('button');
      try {
        const r = await fetch(form.action, {
          method: 'POST', body: new FormData(form),
          headers: { 'X-Requested-With': 'fetch' },
        });
        const j = await r.json();
        if (j.ok) {
          btn.classList.toggle('on', j.destaque);
          btn.setAttribute('aria-pressed', j.destaque);
          btn.title = j.destaque ? 'tirar do destaque' : 'destacar no início';
          avisar(form.closest('.foto'), j);
        }
      } catch { form.submit(); }
    });
  });
})();
