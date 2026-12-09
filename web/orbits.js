const launch = document.createElement('button');
launch.textContent = 'Orbital Lab';
document.getElementById('resetCam').after(launch);

const dialog = document.createElement('dialog');
dialog.setAttribute('aria-labelledby', 'orbitHeading');
dialog.innerHTML = `
  <style>
    #orbitLab { width: min(940px, 94vw); max-height: 92vh; padding: 22px; box-sizing: border-box;
      border: 1px solid #587898; border-radius: 12px; color: #e6eff9; background: #101e2d; }
    #orbitLab::backdrop { background: #050d16cb; }
    #orbitLab header, #orbitActions { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
    #orbitLab h2 { margin: 0; font-size: 22px; }
    #orbitLab p { line-height: 1.45; }
    #orbitLayout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr); gap: 18px; }
    #orbitLab textarea { width: 100%; height: 310px; padding: 10px; box-sizing: border-box;
      color: #ecf5ff; background: #091422; border: 1px solid #587898; border-radius: 6px; font: 12px monospace; }
    #orbitLab canvas { display: block; width: 100%; height: auto; aspect-ratio: 10 / 7;
      background: #081322; border-radius: 6px; }
    #orbitLab input[type=range] { width: 100%; margin: 10px 0; }
    #orbitLab output { display: block; min-height: 2em; }
    @media (max-width: 720px) { #orbitLayout { grid-template-columns: 1fr; } }
  </style>
  <header><h2 id="orbitHeading">Orbital Lab</h2><button id="orbitClose" class="secondary">Close</button></header>
  <p>Run a Newtonian gravity experiment with catalogued masses. The Sun–Earth example uses an idealized circular orbit.</p>
  <div id="orbitLayout">
    <div>
      <label for="orbitInput">Initial conditions (JSON, SI units)</label>
      <textarea id="orbitInput" spellcheck="false"></textarea>
      <div id="orbitActions"><button id="orbitExample" class="secondary">Load Sun–Earth</button><button id="orbitRun">Run experiment</button></div>
    </div>
    <div>
      <label for="orbitTime">Trajectory (XY projection)</label>
      <canvas id="orbitPlot" width="600" height="420" aria-label="Orbital trajectories projected onto the XY plane"></canvas>
      <input id="orbitTime" type="range" min="0" max="0" value="0" disabled>
      <output id="orbitStats" aria-live="polite"></output>
    </div>
  </div>
  <details><summary>Equation and validity</summary>
    <p id="orbitEquation"></p><p id="orbitDomain"></p>
  </details>
  <p id="orbitStatus" role="status"></p>`;
dialog.id = 'orbitLab';
document.body.append(dialog);

const input = dialog.querySelector('#orbitInput');
const status = dialog.querySelector('#orbitStatus');
const stats = dialog.querySelector('#orbitStats');
const slider = dialog.querySelector('#orbitTime');
const canvas = dialog.querySelector('#orbitPlot');
const runButton = dialog.querySelector('#orbitRun');
const exampleButton = dialog.querySelector('#orbitExample');
let result;
const colors = ['#ffd477', '#65cbff', '#fc98b4', '#94e8a9', '#b0a7ff', '#ff9d72', '#64e3d3', '#f4e3a1'];

async function request(path, options) {
  const response = await fetch(path, options);
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('Orbital Lab requires the World Sim Python service.');
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

function draw() {
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!result) return;

  const frameIndex = Number(slider.value);
  const allPoints = result.frames.flatMap(frame => frame.positions_m);
  const xs = allPoints.map(point => point[0]);
  const ys = allPoints.map(point => point[1]);
  const [left, right, bottom, top] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const scale = Math.min((canvas.width - 80) / Math.max(1, right - left),
    (canvas.height - 80) / Math.max(1, top - bottom));
  const project = ([x, y]) => [
    canvas.width / 2 + (x - (left + right) / 2) * scale,
    canvas.height / 2 - (y - (bottom + top) / 2) * scale,
  ];

  result.bodies.forEach((body, index) => {
    ctx.strokeStyle = ctx.fillStyle = colors[index];
    ctx.lineWidth = 2;
    ctx.beginPath();
    for (let frame = 0; frame <= frameIndex; frame++) {
      const [x, y] = project(result.frames[frame].positions_m[index]);
      if (frame === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
    const [x, y] = project(result.frames[frameIndex].positions_m[index]);
    ctx.beginPath();
    ctx.arc(x, y, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.font = '15px system-ui';
    ctx.fillText(body.name, x + 9, y - 8);
  });
  const days = result.frames[frameIndex].time_s / 86400;
  const error = result.diagnostics.relative_max_energy_deviation;
  stats.textContent = `${days.toFixed(2)} days · maximum relative energy deviation ${error === null ? 'undefined' : error.toExponential(2)}`;
}

async function loadExample() {
  exampleButton.disabled = true;
  status.textContent = 'Loading example…';
  try {
    input.value = JSON.stringify(await request('api/orbit-example'), null, 2);
    status.textContent = '';
  } catch (error) {
    status.textContent = error.message;
  } finally {
    exampleButton.disabled = false;
  }
}

launch.addEventListener('click', () => {
  dialog.showModal();
  if (!input.value) loadExample();
});
dialog.querySelector('#orbitClose').addEventListener('click', () => dialog.close());
exampleButton.addEventListener('click', loadExample);
slider.addEventListener('input', draw);
runButton.addEventListener('click', async () => {
  runButton.disabled = true;
  status.textContent = 'Running experiment…';
  result = null;
  slider.disabled = true;
  stats.textContent = '';
  draw();
  try {
    const spec = JSON.parse(input.value);
    result = await request('api/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(spec),
    });
    slider.max = result.frames.length - 1;
    slider.value = slider.max;
    slider.disabled = false;
    dialog.querySelector('#orbitEquation').textContent = `${result.model.equation} · ${result.model.integrator}.`;
    dialog.querySelector('#orbitDomain').textContent =
      `${result.model.validity.join('. ')}. Omits ${result.model.omits.join(', ').toLowerCase()}.`;
    draw();
    status.textContent = '';
  } catch (error) {
    status.textContent = error.message;
  } finally {
    runButton.disabled = false;
  }
});
