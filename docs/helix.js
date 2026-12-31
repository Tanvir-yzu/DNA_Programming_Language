(() => {
  const canvas = document.querySelector('.art canvas');
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const control = document.getElementById('motion');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let paused = reduced.matches;
  let visible = true;
  let frame = 0, elapsed = 0, last = 0;

  // Cache small, grainy cross-sections instead of redrawing every dot.
  let seed = 128;
  const random = () => ((seed = (1664525 * seed + 1013904223) >>> 0) / 4294967296);
  const tau = 2 * Math.PI;
  function grain(color) {
    const tile = document.createElement('canvas');
    tile.width = tile.height = 144;
    const brush = tile.getContext('2d');
    for (let i = 0; i < 460; i++) {
      const a = random() * tau;
      const r = i < 390 ? Math.sqrt(random()) * 30 : 29 + random() * 40;
      brush.fillStyle = i % 7 ? color : '#e3fffc';
      brush.globalAlpha = (0.2 + random() * 0.7) * (r > 30 ? 0.44 : 1);
      const size = 0.9 + random() * 1.6;
      brush.fillRect(72 + Math.cos(a) * r, 72 + Math.sin(a) * r, size, size);
    }
    return tile;
  }
  const strands = ['#21ffb3', '#a58aff'].map(color => Array.from({length: 9}, () => grain(color)));
  const dust = Array.from({length: 1200}, () => ({
    x: random() * 800, y: random() * 800, phase: random() * tau, size: random() * 1.7 + 0.4
  }));

  function draw(time) {
    const scale = canvas.width / 800;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.clearRect(0, 0, 800, 800);
    ctx.fillStyle = '#99ffe8';
    for (const p of dust) {
      ctx.globalAlpha = 0.24 + 0.19 * Math.sin(time * 0.8 + p.phase);
      ctx.fillRect(p.x + 10 * Math.cos(time * 0.32 + p.phase), (p.y + 800 - time * p.size * 3 % 800) % 800, p.size, p.size);
    }
    ctx.translate(400, 400);
    ctx.rotate(-0.975);
    const samples = [];
    // Project two opposite strands around a tilted axis. Depth controls
    // the brightness, diameter and draw order at each crossover.
    for (let i = 0; i <= 440; i++) {
      const x = (i - 220) * 2.4;
      const angle = x * 0.01385 + 0.78 + time * 0.32;
      const y = 136 * Math.cos(angle), z = Math.sin(angle);
      if (i % 6 === 0) {
        const gradient = ctx.createLinearGradient(x + z * 40, y, x - z * 40, -y);
        gradient.addColorStop(0, '#54ffd0');
        gradient.addColorStop(1, '#bc9eff');
        ctx.strokeStyle = gradient;
        ctx.globalAlpha = 0.32;
        ctx.lineWidth = 2.1;
        ctx.beginPath();
        ctx.moveTo(x + z * 40, y);
        ctx.lineTo(x - z * 40, -y);
        ctx.stroke();
      }
      samples.push({x:x + z * 40, y, z, tile:strands[0][i % 9]},
                   {x:x - z * 40, y:-y, z:-z, tile:strands[1][i % 9]});
    }
    samples.sort((a,b) => a.z - b.z);
    for (const p of samples) {
      const radius = 35 + p.z * 5;
      ctx.globalAlpha = 0.48 + 0.30 * p.z;
      ctx.drawImage(p.tile, p.x - radius, p.y - radius, radius * 2, radius * 2);
    }
  }

  function resize() {
    const size = Math.min(1600, Math.round(canvas.clientWidth * devicePixelRatio));
    if (!size) return;
    canvas.width = canvas.height = size;
    draw(elapsed);
  }
  function tick(now) {
    if (!last) last = now;
    if (now - last >= 1000 / 30) {
      elapsed += Math.min(now - last, 100) / 1000;
      last = now;
      draw(elapsed);
    }
    frame = requestAnimationFrame(tick);
  }
  function sync() {
    cancelAnimationFrame(frame);
    last = 0;
    if (!paused && visible && !document.hidden) frame = requestAnimationFrame(tick);
    control.classList.toggle('paused', paused);
    control.title = paused ? 'Play animation' : 'Pause animation';
    control.setAttribute('aria-label', control.title);
  }
  resize();
  canvas.parentElement.classList.add('ready');
  control.hidden = false;
  control.addEventListener('click', () => { paused = !paused; sync(); });
  document.addEventListener('visibilitychange', sync);
  window.addEventListener('resize', resize);
  reduced.addEventListener('change', () => { paused = reduced.matches; sync(); });
  new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; sync(); }).observe(canvas);
  sync();
})();
