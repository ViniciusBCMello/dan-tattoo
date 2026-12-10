'use strict';

// cronômetro da tela de manutenção. O servidor manda quanto falta (data-restante, em ms):
// assim o relógio errado do celular do visitante não atrapalha a contagem.
(() => {
  const caixa = document.getElementById('contagem');
  if (!caixa) return;

  const fim = Date.now() + Number(caixa.dataset.restante || 0);
  const auto = caixa.dataset.auto === '1';
  const campo = u => caixa.querySelector(`[data-unidade="${u}"]`);
  const dois = n => String(n).padStart(2, '0');
  let timer;

  function terminou() {
    clearInterval(timer);
    if (auto) {
      // o site volta sozinho: recarrega (com um pequeno atraso para o servidor já ter virado a hora)
      setTimeout(() => window.location.reload(), 1500 + Math.random() * 1500);
    } else {
      caixa.hidden = true;
      document.getElementById('instantes').hidden = false;
    }
  }

  function tique() {
    let t = Math.max(0, Math.round((fim - Date.now()) / 1000));
    if (t === 0) { terminou(); }
    const d = Math.floor(t / 86400); t %= 86400;
    const h = Math.floor(t / 3600); t %= 3600;
    campo('d').textContent = dois(d);
    campo('h').textContent = dois(h);
    campo('m').textContent = dois(Math.floor(t / 60));
    campo('s').textContent = dois(t % 60);
  }

  timer = setInterval(tique, 1000);
  tique();
})();
