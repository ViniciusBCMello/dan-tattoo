'use strict';

// Reduz uma foto no próprio navegador antes de enviar (JPEG, lado máximo `maxLado`).
// Fotos de celular têm 3–10 MB; reduzidas ficam com algumas centenas de KB. Isso deixa
// o envio rápido no 4G e cabe no limite de ~4,5 MB por requisição da hospedagem.
// Se algo falhar (navegador antigo), devolve o arquivo original — o servidor ainda valida.
window.reduzirImagem = async function (arquivo, maxLado = 2000, qualidade = 0.86) {
  if (!arquivo || !/^image\/(jpeg|png|webp)$/.test(arquivo.type)) return arquivo;
  try {
    let fonte;
    try {
      fonte = await createImageBitmap(arquivo, { imageOrientation: 'from-image' });
    } catch {
      fonte = await new Promise((ok, erro) => {
        const img = new Image();
        img.onload = () => ok(img);
        img.onerror = erro;
        img.src = URL.createObjectURL(arquivo);
      });
    }
    const w = fonte.width, h = fonte.height;
    const escala = Math.min(1, maxLado / Math.max(w, h));
    if (escala === 1 && arquivo.type === 'image/jpeg' && arquivo.size < 1.5 * 1024 * 1024) return arquivo;

    const canvas = document.createElement('canvas');
    canvas.width = Math.round(w * escala);
    canvas.height = Math.round(h * escala);
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff';                        // PNG transparente → fundo branco
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(fonte, 0, 0, canvas.width, canvas.height);
    if (fonte.close) fonte.close();

    const blob = await new Promise(ok => canvas.toBlob(ok, 'image/jpeg', qualidade));
    if (!blob) return arquivo;
    const nome = arquivo.name.replace(/\.[^.]+$/, '') + '.jpg';
    return new File([blob], nome, { type: 'image/jpeg' });
  } catch {
    return arquivo;
  }
};

// Formulários do admin com data-reduzir: reduz as imagens e envia sem recarregar duas vezes.
document.addEventListener('submit', async e => {
  const form = e.target;
  if (e.defaultPrevented || !form.hasAttribute('data-reduzir')) return;
  e.preventDefault();
  const botao = e.submitter;
  if (botao) { botao.disabled = true; botao.dataset.txt = botao.textContent; botao.textContent = 'enviando…'; }
  const dados = new FormData();
  for (const [campo, valor] of new FormData(form, botao).entries()) {
    if (valor instanceof File && valor.size) {
      const menor = await window.reduzirImagem(valor);
      dados.append(campo, menor, menor.name);
    } else {
      dados.append(campo, valor);
    }
  }
  try {
    const r = await fetch(form.action || location.href, { method: 'POST', body: dados });
    location.href = r.url;                         // segue o redirecionamento do servidor
  } catch {
    if (botao) { botao.disabled = false; botao.textContent = botao.dataset.txt; }
    alert('não foi possível enviar. verifique a internet e tente de novo.');
  }
});
