'use strict';

// zonas do corpo na página de inspirações
(() => {
  const gilImg     = document.getElementById('gil-img');
  const zonesFront = document.querySelectorAll('.zona-frente');
  const zonesBack  = document.querySelectorAll('.zona-costas');
  const label      = document.getElementById('zona-label');
  const dflt       = document.getElementById('panel-default');
  const toggleBtn  = document.getElementById('toggle-view');
  const debugBox   = document.getElementById('debug-toggle');

  // nome da região já traduzido, vindo do painel (data-nome)
  const nomeZona = zid => {
    const p = document.getElementById(`panel-${zid}`);
    return (p && p.dataset.nome) || zid;
  };

  let isFront = true;

  function setupZones(zones) {
    zones.forEach(z => {
      z.addEventListener('click', () => {
        const currentZones = isFront ? zonesFront : zonesBack;
        currentZones.forEach(x => x.classList.remove('on'));
        z.classList.add('on');

        const zid = z.dataset.zone;
        label.textContent = nomeZona(zid);
        label.style.color = 'var(--earth2)';

        dflt.style.display = 'none';
        document.querySelectorAll('[id^="panel-"]').forEach(p => {
          p.style.display = p.id === `panel-${zid}` ? 'block' : 'none';
        });

        // no celular as sugestões ficam abaixo do Gio: rola até elas se estiverem fora da tela
        const painel = document.getElementById('insp-painel');
        if (painel && window.matchMedia('(max-width: 640px)').matches) {
          const topo = painel.getBoundingClientRect().top;
          if (topo > window.innerHeight * 0.6) painel.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      });
    });
  }

  toggleBtn.addEventListener('click', () => {
    isFront = !isFront;

    if (isFront) {
      gilImg.src = gilImg.dataset.frente;
      toggleBtn.textContent = toggleBtn.dataset.txtCostas;
      zonesFront.forEach(z => z.style.display = 'block');
      zonesBack.forEach(z => z.style.display = 'none');
    } else {
      gilImg.src = gilImg.dataset.costas;
      toggleBtn.textContent = toggleBtn.dataset.txtFrente;
      zonesFront.forEach(z => z.style.display = 'none');
      zonesBack.forEach(z => z.style.display = 'block');
    }

    label.textContent = '—';
    label.style.color = 'var(--light)';
    zonesFront.forEach(z => z.classList.remove('on'));
    zonesBack.forEach(z => z.classList.remove('on'));
    dflt.style.display = 'block';
    document.querySelectorAll('[id^="panel-"]').forEach(p => p.style.display = 'none');
  });

  // modo calibração — mostra as caixas das zonas
  if (debugBox) debugBox.addEventListener('change', () => {
    document.querySelectorAll('.zona').forEach(z => {
      z.classList.toggle('debug', debugBox.checked);
    });
  });

  setupZones(zonesFront);
  setupZones(zonesBack);
})();
