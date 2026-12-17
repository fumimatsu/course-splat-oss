'use strict';
const $ = id => document.getElementById(id);
// Keep the current camera, comparison, and selection when switching languages.
let english = !navigator.language.toLowerCase().startsWith('ja');
const t = (ja, en) => english ? en : ja;
function copy(el, ja, en) {
  el.dataset.ja = ja;
  el.dataset.en = en;
  el.textContent = t(ja, en);
}
function language() {
  document.documentElement.lang = english ? 'en' : 'ja';
  $('language').lang = english ? 'ja' : 'en';
  $('language').textContent = t('English', '日本語');
  for (const el of document.querySelectorAll('[data-en]')) {
    el.dataset.ja ??= el.textContent;
    el.textContent = t(el.dataset.ja, el.dataset.en);
  }
  for (const el of document.querySelectorAll('[data-en-label]')) {
    const attr = el.hasAttribute('alt') ? 'alt' : 'aria-label';
    el.dataset.jaLabel ??= el.getAttribute(attr);
    el.setAttribute(attr, t(el.dataset.jaLabel, el.dataset.enLabel));
  }
}
language();
$('language').onclick = () => {
  english = !english;
  language();
};

const key = location.hash.slice(1);
const number = x => x.toLocaleString('en-US');
const size = x => x >= 1e9 ? (x / 1e9).toFixed(3)+' GB' : (x / 1e6).toFixed(2)+' MB';
const pressed = (el, on) => el.setAttribute('aria-pressed', String(on));
let state, version = 0, busy = false, preview, custom, mask = false, zoom = false;
let sample = false, scanStop = false, camera;
const slider = $('divide');
const count = () => $('count').valueAsNumber;
const frame = () => +$('frame').value;
const mode = () => $('mode').value;
const num = id => {
  const v = $(id).valueAsNumber;
  if (!Number.isFinite(v)) throw Error(t('カメラの数値を入力してください。', 'Enter a number for each camera setting.'));
  return v;
};

async function request(route, data={}, file=null) {
  const headers = {'X-Key':key, 'X-Version':String(version)};
  if (file) {
    headers['X-Name'] = encodeURIComponent(file.name);
    if (file.name.toLowerCase().endsWith('.csv')) {
      Object.assign(headers, {'X-Format':'csv','X-Fov':num('fov'),'X-Unit':num('unit'),'X-Hz':num('hz')});
    }
  }
  const response = await fetch('/'+route, {method:'POST',headers,body:file || JSON.stringify(data)});
  const value = await response.json();
  if (!response.ok) {
    if (response.status === 409) {
      $('work').hidden = $('initial').hidden = $('quit').hidden = true;
      throw Error(t('別のタブでデータが変更されました。再読み込みしてください。', 'Another tab changed this session. Reload the page.'));
    }
    if (value.version && value.version !== version) {
      version = value.version;
      invalidate();
    }
    throw Error(value.error || t('処理を完了できませんでした。', 'The operation failed.'));
  }
  if (value.version) {
    version = value.version;
    state = value;
  }
  return value;
}

function showError(error) {
  let reason = error.message;
  if (reason.includes('Failed to fetch')) reason = t('ローカルサーバーに接続できません。起動した端末を確認してください。', 'Cannot connect to the local server. Check its terminal.');
  if (/cuda|torch|gsplat/i.test(reason)) reason += t('　GPU の設定を確認するか、CPU 選別を選んでください。', ' Check the GPU setup or choose CPU scoring.');
  $('error').textContent = reason;
  $('error').hidden = false;
  $('error').scrollIntoView({block:'nearest'});
}

async function task(label, action) {
  if (busy) return;
  busy = true;
  $('error').hidden = true;
  $('notice').textContent = label;
  $('status').hidden = false;
  for (const id of ['initial','work','quit','language']) $(id).inert = true;
  try { await action(); }
  catch (error) {
    if (!$('stop').hidden) copy($('verdict'), '比較を完了できませんでした。推奨点数は未確定です。', 'Comparison failed. No recommendation is available.');
    showError(error);
  }
  finally {
    $('status').hidden = $('stop').hidden = true;
    for (const id of ['initial','work','quit','language']) $(id).inert = false;
    busy = false;
  }
}

function configure() {
  const path = mode()==='path', area = mode()==='area';
  $('position').hidden = path || area;
  $('lens').hidden = area;
  $('pitch').hidden = mode()==='top';
  $('paths').hidden = !path;
  (path ? $('csvOptions') : $('settings')).insertBefore($('lens'),path ? null : $('paths'));
  for (const [id, n, ja, en] of [['pathInfo',state.train,'選別用','Scoring'], ['testInfo',state.test,'検証用','Validation']]) {
    copy($(id), ja+'　'+(n ? n+' 視点' : '未設定'), en+' · '+(n ? n+(n===1?' view':' views') : 'None'));
  }
  $('testOpen').disabled = !state.train;
  $('clearTest').hidden = !state.test;
  $('rank').disabled = path && !state.train;
  copy($('method'), ...{
    area:['カメラを使わずに選別します。画像比較と推奨点数には CUDA が必要です。', 'Select without cameras. Image comparison and recommendations require CUDA.'],
    path:['JSON はファイルの設定を使います。検証用を省くと選別と同じ視点で比較します。', 'JSON uses the settings in the file. Without a validation file, the scoring views are reused for comparison.'],
    orbit:['12 方向で選別し、中間の 12 方向で比較します。選別後に角度と距離を動かせます。', 'Score 12 angles and compare the 12 halfway views. Adjust the angle and distance after scoring.'],
    top:['真上に近い 1 視点を使います。距離と縦画角で範囲を調整できます。', 'Use one view from above. Adjust the distance and vertical field of view to frame the scene.']
  }[mode()]);
}

function empty(ja, en) {
  preview = null;
  $('image').hidden = $('compare').hidden = $('measurements').hidden = $('cameraData').hidden = true;
  $('placeholder').hidden = false;
  copy($('placeholder'), ja, en);
}

function invalidate() {
  $('budget').disabled = $('delivery').disabled = true;
  $('checks').hidden = $('table').hidden = true;
  $('results').replaceChildren();
  for (const id of ['verdict','feedback']) copy($(id), '', '');
  copy($('download'), '元の SH 次数を保ち、別ファイルで保存します。', 'Save a separate file at the original SH degree.');
  empty('視点を決めて「点を選別」を押してください。', 'Choose your views and click Score splats.');
}

function budget(value) {
  const m = state.model;
  if (!Number.isInteger(value) || value < 1 || value > m.n) {
    $('delivery').disabled = true;
    $('scan').disabled = true;
    copy($('estimate'), '1 〜 '+number(m.n)+' の整数を入力してください。', 'Enter an integer from 1 to '+number(m.n)+'.');
    return false;
  }
  $('scan').disabled = false;
  $('amount').value = $('count').value = value;
  const ratio = 100 * value / m.n;
  $('percent').textContent = ratio.toFixed(1)+'%';
  $('saving').textContent = (100-ratio).toFixed(1)+'%';
  const estimate = size(m.bytes) + ' → ' + size(m.stride*value + m.bytes-m.stride*m.n);
  copy($('estimate'), '推定容量　'+estimate, 'Estimated size · '+estimate);
  document.querySelectorAll('#presets button').forEach(b=>pressed(b,+b.dataset.n===value));
  copy($('download'), '元の SH 次数を保ち、別ファイルで保存します。', 'Save a separate file at the original SH degree.');
  return true;
}

async function setup() {
  const m = state.model;
  $('work').hidden = !m;
  $('initial').hidden = !!m;
  if (!m) return;
  sample = !!m.sample;
  $('name').textContent = m.name;
  const info = ' / '+size(m.bytes)+' / SH'+m.sh;
  copy($('summary'), number(m.n)+' 点'+info, number(m.n)+' splats'+info);
  ['x','y','z'].forEach((id,i)=>$(id).value=+m.center[i].toPrecision(6));
  $('radius').value = +m.radius.toPrecision(6);
  $('yaw').value = 0;
  $('elevation').value = 35;
  $('fov').value = 55;
  $('unit').value = 1;
  $('mode').value = state.train ? 'path' : 'orbit';
  $('amount').max = $('count').max = m.n;
  $('presets').replaceChildren();
  const presets = sample ? [120000,200000,300000] : [.25,.5,.75,1].map(p=>Math.max(1,Math.round(m.n*p)));
  for (const n of new Set(presets)) {
    const b = document.createElement('button');
    if (sample) copy(b, n/10000+'万点', n/1000+'k');
    else b.textContent = Math.round(100*n/m.n)+'%';
    b.dataset.n = n;
    b.onclick = () => update(n);
    $('presets').append(b);
  }
  invalidate();
  configure();
  budget(sample ? 200000 : Math.ceil(m.n/2));
  if (sample) await rank();
}

function openModel(file) {
  if (file && !file.name.toLowerCase().endsWith('.ply')) {
    showError(Error(t('3DGS の .ply ファイルを選択してください。', 'Choose a 3DGS .ply file.')));
    return;
  }
  task(file ? t('PLY を読み込んでいます', 'Loading PLY…') : t('合成コースを生成しています', 'Generating circuit…'),async()=>{
    await request(file?'model':'sample',{},file);
    await setup();
  });
}
$('demo').onclick = $('another').onclick = () => openModel(null);
$('open').onclick = $('change').onclick = () => $('source').click();
$('source').onchange = e => {
  const file = e.target.files[0];
  e.target.value = '';
  if (file) openModel(file);
};
window.ondragover = e => { e.preventDefault(); if (!busy) document.body.classList.add('dragging'); };
window.ondragleave = e => { if (!e.relatedTarget) document.body.classList.remove('dragging'); };
window.ondrop = e => {
  e.preventDefault();
  document.body.classList.remove('dragging');
  if (busy) return;
  if (e.dataTransfer.files.length !== 1) return showError(Error(t('PLY を 1 つ選んでください。', 'Choose one PLY file.')));
  openModel(e.dataTransfer.files[0]);
};

for (const [id,button] of [['train','pathOpen'],['validation','testOpen']]) {
  $(button).onclick = () => $(id).click();
  $(id).onchange = e => {
    const file = e.target.files[0];
    e.target.value = '';
    if (file) task(t('経路を確認しています', 'Checking camera path…'),async()=>{
      await request(id,{},file);
      invalidate();
      configure();
    });
  };
}
$('clearTest').onclick = () => task(t('経路を更新しています', 'Updating camera path…'),async()=>{
  await request('clear-validation');
  invalidate();
  configure();
});
$('mode').onchange = () => { invalidate(); configure(); };
$('settings').querySelectorAll('input[type=number]').forEach(el=>el.oninput=invalidate);

async function rank() {
  const kind = mode();
  invalidate();
  $('notice').textContent = t('点の優先順位を計算しています', 'Scoring splats…');
  camera = {mode:kind};
  if (kind==='orbit' || kind==='top') {
    Object.assign(camera,{center:['x','y','z'].map(num),unit:num('unit'),radius:num('radius'),
      yaw:num('yaw'),elevation:kind==='orbit'?num('elevation'):89.99,fov:num('fov')});
  }
  await request('rank', camera);
  const r = state.ranking;
  $('budget').disabled = false;
  if (r.frames) {
    copy($('feedback'), r.scored+' 視点で選別済み。点数だけ変えると、この順位を再利用します。',
      'Scored '+r.scored+(r.scored===1?' view.':' views.')+' Changing the count reuses this ranking.');
  } else copy($('feedback'), 'CPU 選別済み。画像の評価は行っていません。', 'CPU scoring complete. No image comparisons.');
  $('checks').hidden = !r.frames;
  $('orbit').hidden = kind!=='orbit';
  $('frame').max = Math.max(0,r.frames-1);
  $('frame').value = sample && kind==='path' ? Math.min(7,r.frames-1) : 0;
  custom = null;
  toggleZoom(false);
  split(50);
  if (!budget(count())) budget(Math.ceil(state.model.n/2));
  await refresh();
}
$('rank').onclick = () => task(t('選別しています', 'Scoring…'), rank);

function displayMask() {
  $('after').src = mask ? preview.marked : preview.after;
  pressed($('mask'),mask);
}
function split(n) {
  slider.value = n;
  $('image').style.setProperty('--split',n+'%');
  $('bar').hidden = n===0 || n===100;
  $('left').hidden = n < 27;
  $('right').hidden = n > 73;
  document.querySelectorAll('[data-pct]').forEach(b=>pressed(b,+b.dataset.pct===n));
}
function zoomAt(x,y) {
  $('image').style.setProperty('--px',-200*x+'%');
  $('image').style.setProperty('--py',-200*y+'%');
}
function toggleZoom(on) {
  zoom = on;
  $('image').classList.toggle('zoom',on);
  pressed($('zoom'),on);
  copy($('zoom'), on?'全体':'拡大', on?'Zoom out':'Zoom in');
  zoomAt(sample && mode()==='path' && frame()===7 ? .96:.5,.5);
  if (preview) describeView();
}
$('zoom').onclick = () => toggleZoom(!zoom);
$('mask').onclick = () => { mask=!mask; displayMask(); if (mask && +slider.value===100) split(0); };
slider.oninput = () => split(+slider.value);
let start;
slider.onpointerdown = e => { start = [e.clientX,e.clientY,+slider.value]; };
slider.onpointerup = e => {
  if (!zoom || !start || Math.hypot(e.clientX-start[0],e.clientY-start[1])>4) return;
  const b = slider.getBoundingClientRect();
  const x = parseFloat($('image').style.getPropertyValue('--px'))/-100;
  const y = parseFloat($('image').style.getPropertyValue('--py'))/-100;
  const clamp = v=>Math.min(1,Math.max(0,v));
  zoomAt(clamp((x+(e.clientX-b.left)/b.width-.5)/2),clamp((y+(e.clientY-b.top)/b.height-.5)/2));
  split(start[2]);
};
document.querySelectorAll('[data-pct]').forEach(b=>b.onclick=()=>split(+b.dataset.pct));

function describeView() {
  const [ja, en] = custom ? ['選別後に動かした視点','Adjusted view'] :
    state.ranking.separate ? ['検証用の視点','Validation view'] : ['選別と同じ視点','Scoring view'];
  const pixels = ' · '+preview.width+' × '+preview.height+' · ';
  copy($('tip'), ja+pixels+(zoom?'画像をクリックして拡大位置を変更':'左右の境界をドラッグして比較'),
    en+pixels+(zoom?'Click to recenter the zoom':'Drag the divider to compare'));
}

async function refresh() {
  $('delivery').disabled = true;
  const r = state.ranking;
  if (!r.frames) {
    empty('CPU 選別済み。画像比較には CUDA とカメラ設定が必要です。', 'CPU scoring complete. Image comparison requires CUDA and cameras.');
    $('delivery').disabled = false;
    return;
  }
  $('notice').textContent = t('同じカメラで比較しています', 'Rendering both models from the same view…');
  const args = {count:count(),frame:custom?0:frame()};
  if (custom) args.custom = custom;
  try {
    preview = await request('preview',args);
    $('before').src = preview.before;
    displayMask();
    await Promise.all([$('before').decode(),$('after').decode()]);
  } catch (e) {
    empty('この視点は表示できません。経路またはカメラ設定を確認してください。', 'Cannot render this view. Check the camera settings or path.');
    $('cameraData').hidden = false;
    throw e;
  }
  const p = preview;
  $('image').style.setProperty('--shape', p.width+' / '+p.height);
  $('image').style.setProperty('--limit', (66*p.width/p.height)+'vh');
  $('image').hidden = $('compare').hidden = $('measurements').hidden = $('cameraData').hidden = false;
  $('placeholder').hidden = true;
  $('psnr').textContent = p.db.toFixed(2)+' dB';
  $('gaps').textContent = number(p.gaps)+' px';
  const pos = (frame()+1)+' / '+r.frames;
  copy($('label'), custom?'自由視点':pos, custom?'Free view':pos);
  describeView();
  $('prev').disabled = frame()===0;
  $('next').disabled = frame()===r.frames-1;
  if (r.mode==='orbit' && !custom) {
    $('az').value = ((camera.yaw + 15 + frame()*30 + 180)%360+360)%360-180;
    $('el').value = camera.elevation;
    $('dist').value = 100;
  }
  $('delivery').disabled = false;
}
function update(n) {
  if (!budget(n)) return;
  task(t('比較しています', 'Comparing…'),refresh);
}
$('count').oninput = () => { $('delivery').disabled = true; };
$('count').onchange = () => update(count());
$('amount').oninput = e => { budget(+e.target.value); $('delivery').disabled = true; };
$('amount').onchange = () => update(+$('amount').value);
function go(i) {
  custom = null;
  $('frame').value = i;
  task(t('視点を変更しています', 'Changing view…'),refresh);
}
$('frame').onchange = () => go(frame());
$('prev').onclick = () => go(frame()-1);
$('next').onclick = () => go(frame()+1);
$('reset').onclick = () => go(frame());
for (const id of ['az','el','dist']) $(id).onchange = () => {
  custom = {...camera,yaw:num('az'),elevation:num('el'),radius:camera.radius*num('dist')/100};
  task(t('視点を変更しています', 'Changing view…'),refresh);
};

function budgets(n, current) {
  // Round up to two significant digits and always include the user's exact budget.
  const values = [.10,.20,.30,.35,.40,.5,.6,.7,.85,.95].map(r=>{
    const step = 10**Math.max(0, Math.floor(Math.log10(n*r))-1);
    return Math.ceil(n*r/step)*step;
  });
  return [...new Set([...values,current])].filter(x=>x>0 && x<n).sort((a,b)=>a-b);
}
$('stop').onclick = () => { scanStop = true; $('notice').textContent = t('現在の候補までで停止します', 'Stopping after this candidate…'); };
$('scan').onclick = () => task(t('候補を比較しています', 'Comparing counts…'),async()=>{
  const options = budgets(state.model.n, count());
  if (!options.length) throw Error(t('比較できる点数がありません。', 'No other counts to test.'));
  scanStop = false;
  $('stop').hidden = false;
  $('results').replaceChildren();
  $('verdict').textContent = t('計算中', 'Calculating…');
  $('table').hidden = false;
  let best, tested = 0, views;
  for (const n of options) {
    if (scanStop) break;
    $('notice').textContent = t('比較中　', 'Comparing ')+(++tested)+' / '+options.length;
    const item = await request('scan',{count:n});
    views = item.frames;
    const tr = $('results').insertRow();
    for (const value of [number(n),item.worst.db.toFixed(2)+' dB',number(item.gaps)+' px']) {
      tr.insertCell().textContent = value;
    }
    const button = document.createElement('button');
    copy(button, '確認', 'View');
    button.onclick = () => {
      $('frame').value = (item.gaps ? item.most : item.worst).frame;
      custom = null;
      toggleZoom(false);
      split(50);
      update(n);
      $('viewer').scrollIntoView({block:'nearest'});
    };
    tr.insertCell().append(button);
    tr.dataset.count = n;
    if (!best && !item.gaps && item.worst.db>=35) {
      best = n;
    }
  }
  if (best) {
    const picked = [...$('results').rows].find(tr=>+tr.dataset.count===best);
    picked.className = 'pick';
    copy(picked.querySelector('button'), '採用', 'Use');
  }
  copy($('verdict'),
    (scanStop?'中断しました。':'')+tested+' 候補・'+views+' 視点　'+
      (best?'推奨 '+number(best)+' 点（合格した中で最小）':'条件を満たす候補なし')+
      (state.ranking.separate?'':'　※ 選別と同じ経路です。'),
    (scanStop?'Stopped early. ':'')+tested+(tested===1?' count':' counts')+' · '+views+(views===1?' view':' views')+' · '+
      (best?'Recommended '+number(best)+' splats (smallest passing count)':'No count passed')+
      (state.ranking.separate?'':' · Scoring views reused'));
});
$('save').onclick = () => task(t('PLY を書き出しています', 'Exporting PLY…'),async()=>{
  const result = await request('export',{count:count()});
  const a = document.createElement('a');
  a.href = result.url;
  a.download = 'course-splat-'+count()+'.ply';
  copy(a, size(result.bytes)+' を再ダウンロード', 'Download again · '+size(result.bytes));
  delete $('download').dataset.en;
  delete $('download').dataset.ja;
  $('download').replaceChildren(a);
  a.click();
});
$('help').onclick = () => $('manual').showModal();
$('close').onclick = () => $('manual').close();
$('quit').onclick = () => task(t('終了しています', 'Stopping…'),async()=>{
  await request('quit');
  $('work').hidden = $('initial').hidden = $('quit').hidden = true;
  $('error').hidden = false;
  copy($('error'), '処理を終了しました。このタブを閉じてください。', 'Server stopped. You can close this tab.');
});
task(t('起動しています', 'Starting…'),async()=>{
  await request('status');
  await setup();
});
