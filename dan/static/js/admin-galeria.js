'use strict';

(() => {
  // ── preview antes de publicar + arrastar e soltar ──
  const input = document.getElementById('fotos');
  const zona = document.getElementById('dropzone');
  const prev = document.getElementById('previews');
  const texto = document.getElementById('drop-texto');
  const publicar = document.getElementById('btn-publicar');
  const LIMITE_ARQ = 25 * 1024 * 1024;   // arquivo original; o navegador reduz antes de enviar

  function mostrar() {
    prev.innerHTML = '';
    const arqs = Array.from(input.files);
    let grandes = 0;
    arqs.forEach(f => {
      if (f.size > LIMITE_ARQ) grandes++;
      const img = document.createElement('img');
      img.src = URL.createObjectURL(f);
      img.alt = f.name;
      prev.appendChild(img);
    });
    if (!arqs.length) texto.textContent = 'toque para escolher fotos, ou arraste aqui';
    else if (grandes) texto.textContent = `${grandes} foto(s) passam de 25 MB — escolha outras`;
    else texto.textContent = `${arqs.length} foto(s) selecionada(s)`;
    publicar.disabled = !arqs.length || grandes > 0;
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

    // envia uma foto por vez, já reduzida no navegador (rápido no 4G e dentro do limite da hospedagem)
    const form = document.getElementById('form-upload');
    form.addEventListener('submit', async e => {
      e.preventDefault();
      if (!form.reportValidity()) return;
      const arqs = Array.from(input.files);
      publicar.disabled = true;
      let enviadas = 0;
      const falhas = [];
      // da última para a primeira: cada foto nova entra no topo, então a ordem escolhida se mantém
      for (let i = arqs.length - 1, n = 1; i >= 0; i--, n++) {
        publicar.textContent = `publicando ${n} de ${arqs.length}…`;
        const dados = new FormData(form);
        dados.delete('fotos');
        const menor = await window.reduzirImagem(arqs[i], 2000);
        dados.append('fotos', menor, menor.name);
        try {
          const r = await fetch(form.action, { method: 'POST', body: dados, headers: { 'X-Requested-With': 'fetch' } });
          const j = await r.json().catch(() => ({ falhas: [`${arqs[i].name}: erro ${r.status}`] }));
          enviadas += j.enviadas || 0;
          falhas.push(...(j.falhas || []));
        } catch {
          falhas.push(`${arqs[i].name}: sem conexão`);
        }
      }
      if (falhas.length) alert('não foi possível publicar:\n' + falhas.join('\n'));
      location.href = location.pathname + (enviadas ? `?publicadas=${enviadas}` : '');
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
