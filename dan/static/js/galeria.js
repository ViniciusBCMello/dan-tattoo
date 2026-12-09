'use strict';

// filtro por categoria na galeria pública (sem recarregar)
(() => {
  const btns  = document.querySelectorAll('.filtro-btn');
  const items = document.querySelectorAll('.gallery-item');

  btns.forEach(btn => {
    btn.addEventListener('click', () => {
      btns.forEach(b => b.classList.remove('ativo'));
      btn.classList.add('ativo');
      const cat = btn.dataset.cat;
      items.forEach(item => {
        item.style.display = (cat === 'todas' || item.dataset.cat === cat) ? 'block' : 'none';
      });
    });
  });
})();
