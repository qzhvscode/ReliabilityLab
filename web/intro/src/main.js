/**
 * 滚动式介绍页。画面全部实时渲染，柱子、曲线和误差都来自 data.json 中的真实实验结果。
 * 时间轴 s 从 0 到 7，由页面滚动位置决定；同一组 136 根柱子在四种排列之间变形。
 */
import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { emberBars, roughGround, valueLabels } from './material.js';
import { worldType } from './type.js';
import data from './data.json';

const N = data.intervals.length;
const END = 7;
const START = data.start; // 滚动预测从这里开始
const root = document.documentElement;
const $ = (id) => document.getElementById(id);

/* ---------- 进入工作台：先压暗 250 ms 再跳转，工作台那边接着播放过渡动画 ---------- */
const shade = document.createElement('div');
shade.style.cssText = 'position:fixed;inset:0;z-index:9999;background:#000;opacity:0;pointer-events:none;transition:opacity .25s cubic-bezier(.4,0,.2,1)';
document.body.append(shade);
for (const link of document.querySelectorAll('a[href^="/questions"]')) {
  link.addEventListener('click', (e) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; // 新标签页打开等照常
    e.preventDefault();
    shade.style.pointerEvents = 'auto';
    shade.style.opacity = '1';
    setTimeout(() => location.assign(link.href), 250);
  });
}
// 从工作台按“后退”回来时，浏览器可能直接恢复这一页，要把黑幕撤掉
addEventListener('pageshow', () => {
  shade.style.opacity = '0';
  shade.style.pointerEvents = 'none';
});

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const ease = (v) => v * v * v * (v * (v * 6 - 15) + 10);
const span = (s, a, b) => ease(clamp((s - a) / (b - a)));
const mix = (a, b, t) => a + (b - a) * t;

/* ---------- 四种排列：x, y（底）, z, 宽, 高, 深, 绕 y 的转角 ---------- */
const H = 9 / Math.max(...data.intervals);
const spiral = [];
{
  let angle = 0;
  for (let i = 0; i < N; i++) {
    const r = 1.5 + angle * 0.29;
    spiral.push([Math.cos(angle) * r, 0, Math.sin(angle) * r, 0.5, Math.max(0.05, data.intervals[i] * H), 0.5, -angle]);
    angle += 1.18 / r;
  }
}
// 结尾的柱环：中间留出放标题的空地
const halo = [];
{
  let angle = 0;
  for (let i = 0; i < N; i++) {
    const r = 6.6 + angle * 0.2;
    halo.push([Math.cos(angle) * r, 0, Math.sin(angle) * r, 0.5, Math.max(0.05, data.intervals[i] * H * 0.38), 0.5, -angle]);
    angle += 1.12 / r;
  }
}
const STEP = 0.44;
const rowX = (i) => (i - (N - 1) / 2) * STEP;
const row = data.intervals.map((v, i) => [rowX(i), 0, 0, 0.27, Math.max(0.05, v * H), 0.27, 0]);

const T_END = data.times[N - 1];
const timeX = (t) => (t / T_END) * 34 - 17;
const countY = (n) => (n / N) * 12;
const stairs = data.times.map((t, i) => {
  const next = data.times[i + 1] ?? t + T_END * 0.004;
  const w = Math.max(0.012, timeX(next) - timeX(t));
  return [timeX(t) + w / 2, 0, 0, w, countY(i + 1), 1.1, 0];
});

const PER = N / data.mae.length; // 136 / 8 = 17 片叠成一座
const maeH = 8.6 / Math.max(...data.mae.map((m) => m.value));
const towerX = (k) => (k - (data.mae.length - 1) / 2) * 3.3;
const towers = Array.from({ length: N }, (_, i) => {
  const k = Math.floor(i / PER);
  const h = (data.mae[k].value * maeH) / PER;
  return [towerX(k), (i % PER) * h, 0, 1.7, h * 0.985, 1.7, 0];
});

/* ---------- 场景 ---------- */
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas: $('stage'), antialias: true, powerPreference: 'high-performance' });
} catch {
  root.classList.add('no-gl');
}
if (renderer) start();

function start() {
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0, 10, 60);
  scene.background = new THREE.Color();
  scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
  const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 200);

  const sun = new THREE.DirectionalLight(0xffffff, 1);
  sun.castShadow = true;
  sun.shadow.mapSize.set(3072, 3072);
  Object.assign(sun.shadow.camera, { left: -34, right: 34, top: 24, bottom: -24, near: 1, far: 120 });
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.03;
  const sky = new THREE.HemisphereLight(0xffffff, 0x6b5a42, 1);
  scene.add(sun, sky);

  // 天幕：夜里地平线上有一道暖光，天亮后褪成纸色
  const dome = new THREE.Mesh(
    new THREE.SphereGeometry(180, 48, 24),
    new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false,
      uniforms: { base: { value: new THREE.Color() }, glow: { value: new THREE.Color(0xff7a2a) }, power: { value: 1 }, dir: { value: new THREE.Vector2() } },
      vertexShader: 'varying vec3 v; void main(){ v = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: `varying vec3 v; uniform vec3 base, glow; uniform float power; uniform vec2 dir;
        void main(){
          vec3 n = normalize(v);
          float side = pow(max(dot(normalize(n.xz), dir), 0.0), 5.0);
          float low = exp(-max(n.y, 0.0) * 9.0);
          gl_FragColor = vec4(base + glow * power * low * (0.10 + 0.75 * side), 1.0);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
    })
  );
  scene.add(dome);

  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(400, 400),
    roughGround(new THREE.MeshStandardMaterial({ color: 0xdcc793, roughness: 0.94, envMapIntensity: 0.25 }))
  );
  ground.rotation.x = -Math.PI / 2;
  ground.receiveShadow = true;
  scene.add(ground);

  const box = new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0);
  box.setAttribute('aId', new THREE.InstancedBufferAttribute(new Float32Array(N).map((_, i) => i), 1));
  const look = { uTime: { value: 0 }, uHeat: { value: 1 }, uDetail: { value: 1 }, uNow: { value: -99 }, uTick: { value: 100 * H } };
  const bars = new THREE.InstancedMesh(box, emberBars(new THREE.MeshStandardMaterial({ roughness: 0.36, metalness: 0.62 }), look), N);
  bars.castShadow = bars.receiveShadow = true;
  bars.frustumCulled = false;
  scene.add(bars);

  // MO 对下一次间隔的点预测：红色短横片
  const M = data.predictions.length;
  const marks = new THREE.InstancedMesh(
    new THREE.BoxGeometry(1, 1, 1),
    new THREE.MeshStandardMaterial({ color: 0xb5301c, roughness: 0.5, emissive: 0xa02010, emissiveIntensity: 0.75 }),
    M
  );
  marks.frustumCulled = false;
  scene.add(marks);

  const curve = (points, color) => {
    const path = new THREE.CatmullRomCurve3(points.filter(([t]) => t <= T_END).map(([t, m]) => new THREE.Vector3(timeX(t), countY(m), 0.85)));
    const mesh = new THREE.Mesh(
      new THREE.TubeGeometry(path, 320, 0.075, 8),
      new THREE.MeshStandardMaterial({ color, roughness: 0.45, emissive: color, emissiveIntensity: 0.3 })
    );
    mesh.castShadow = true;
    scene.add(mesh);
    return mesh;
  };
  const goLine = curve(data.curves.GO, 0xa32a18);
  const moLine = curve(data.curves.MO, 0x27507f);

  const labels = valueLabels(data.intervals, renderer);
  scene.add(labels.mesh);

  // 火星从柱顶升起
  const SPARKS = N * 3;
  const seed = new Float32Array(SPARKS * 3).map(() => Math.random());
  const sparkAt = new THREE.BufferAttribute(new Float32Array(SPARKS * 3), 3);
  const sparkColor = new THREE.BufferAttribute(new Float32Array(SPARKS * 3), 3);
  const dot = document.createElement('canvas');
  dot.width = dot.height = 32;
  const pen = dot.getContext('2d');
  const soft = pen.createRadialGradient(16, 16, 0, 16, 16, 16);
  soft.addColorStop(0, '#fff');
  soft.addColorStop(1, 'transparent');
  pen.fillStyle = soft;
  pen.fillRect(0, 0, 32, 32);
  const dust = new THREE.Points(
    new THREE.BufferGeometry().setAttribute('position', sparkAt).setAttribute('color', sparkColor),
    new THREE.PointsMaterial({
      size: 0.06, map: new THREE.CanvasTexture(dot), vertexColors: true, transparent: true, depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
  );
  dust.frustumCulled = false;
  scene.add(dust);

  /* ---------- 时间轴关键帧 ---------- */
  // [s, 相机 xyz, 目标 xyz, 视角]
  const shots = [
    [0.0, 0.6, 1.25, 18.6, -0.4, 2.35, 0, 40],
    [0.45, -1.4, 1.3, 16.4, -0.2, 2.4, 0, 40],
    [0.9, -5.2, 1.5, 11.2, 0.2, 2.5, -0.6, 40],
    [1.7, -12.5, 5.2, 9.8, 0, 1.8, 0, 38],
    [2.15, -9, 9.5, 16, 0, 1.2, 0, 38],
    [2.65, 1.5, 4.4, 17, 3.2, 0.3, 0, 36],
    [3.55, 24, 5.4, 20, 22, 0.8, 0, 38],
    [4.15, -3, 8.6, 45, 0.6, 5.6, 0, 30],
    [4.9, 3, 7.4, 42, 0.6, 5.6, 0, 30],
    [5.5, -8, 5.4, 35, 0, 3.9, 0, 31],
    [6.15, 5, 4.4, 33.5, 0, 3.9, 0, 31],
    [6.6, 3, 20, 25, 0, 0.5, 0, 36],
    [7.0, 0, 37, 7, 0, 0, 0, 36],
  ];
  const lights = [
    // s, 背景雾色, 太阳色, 太阳强度, 天光, 环境反射, 太阳方位 xyz, 雾近, 雾远
    [0.0, 0x120c07, 0xff9444, 7.5, 0.12, 0.2, [13, 5.6, -24], 9, 44],
    [1.8, 0x1a110a, 0xffa053, 6.0, 0.2, 0.22, [22, 8.5, -17], 16, 62],
    [2.6, 0x1d140c, 0xffb06a, 4.2, 0.2, 0.34, [-20, 13, 13], 24, 70],
    [3.5, 0x2a1c10, 0xffb06a, 4.2, 0.25, 0.36, [-22, 14, 13], 26, 80],
    [4.15, 0xdcc594, 0xffdfae, 3.5, 1.2, 0.6, [-18, 24, 24], 48, 130],
    [5.5, 0xe9d9b0, 0xffedcf, 3.2, 1.5, 0.7, [-20, 22, 22], 50, 130],
    [7.0, 0xeee0bb, 0xfff0d6, 3.3, 1.6, 0.7, [-22, 17, 12], 55, 150],
  ];
  const at = (keys, s) => {
    let i = 0;
    while (i < keys.length - 2 && s > keys[i + 1][0]) i++;
    return [i, clamp((s - keys[i][0]) / (keys[i + 1][0] - keys[i][0]))];
  };
  // 非均匀 Catmull-Rom：镜头经过关键帧时不停顿
  const shot = (s, col) => {
    const [i, t] = at(shots, s);
    const k = (n) => shots[clamp(n, 0, shots.length - 1)];
    const [a, b, c, d] = [k(i - 1), k(i), k(i + 1), k(i + 2)];
    const h = c[0] - b[0];
    const m1 = a === b ? 0 : ((c[col] - a[col]) / (c[0] - a[0])) * h;
    const m2 = c === d ? 0 : ((d[col] - b[col]) / (d[0] - b[0])) * h;
    const t2 = t * t, t3 = t2 * t;
    return (2 * t3 - 3 * t2 + 1) * b[col] + (t3 - 2 * t2 + t) * m1 + (3 * t2 - 2 * t3) * c[col] + (t3 - t2) * m2;
  };

  const brass = new THREE.Color(0xa67a3c), ash = new THREE.Color(0x77654a), red = new THREE.Color(0xa8321f);
  const tint = new THREE.Color(), c1 = new THREE.Color(), c2 = new THREE.Color();
  const dummy = new THREE.Object3D();
  const point = new THREE.Vector3();

  const tags = data.mae.map((m, k) => {
    const el = document.createElement('div');
    el.className = k === 0 ? 'tag best' : 'tag';
    el.innerHTML = `<b>${m.model}</b><span>${Math.round(m.value)}</span>`;
    $('tags').append(el);
    return el;
  });
  const lineTags = [['GO', goLine, data.curves.GO], ['MO', moLine, data.curves.MO]].map(([name, , pts]) => {
    const el = document.createElement('div');
    el.className = `tag line ${name}`;
    el.textContent = name;
    $('tags').append(el);
    return [el, pts.filter(([t]) => t <= T_END).at(-1)];
  });

  const words = worldType(scene);
  const forge = new THREE.PointLight(0xff8a3a, 0, 16, 1.6); // 烧红的字照亮周围
  scene.add(forge);

  const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 2 }));
  const bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), 0.3, 0.5, 1);
  composer.addPass(new RenderPass(scene, camera));
  composer.addPass(bloom);
  composer.addPass(new OutputPass());

  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const pointer = { x: 0, y: 0, tx: 0, ty: 0 };
  let W = 0, HT = 0;
  const place = (el, x, y, z, opacity) => {
    point.set(x, y, z).project(camera);
    el.style.opacity = opacity;
    el.style.transform = `translate(${Math.min(W - 18, ((point.x + 1) / 2) * W)}px, ${((1 - point.y) / 2) * HT}px) translate(-50%, -100%)`;
  };

  let quality = 1; // 显卡吃力时自动降低渲染分辨率
  function resize() {
    W = innerWidth;
    HT = innerHeight;
    renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5) * quality);
    renderer.setSize(W, HT, false);
    composer.setPixelRatio(renderer.getPixelRatio());
    composer.setSize(W, HT);
    camera.aspect = W / HT;
    layoutWords();
  }

  const pose = (s, sway = false) => {
    camera.position.set(shot(s, 1) + (sway ? pointer.x * 0.5 : 0), Math.max(0.4, shot(s, 2) - (sway ? pointer.y * 0.25 : 0)), shot(s, 3));
    const fov = (shot(s, 7) * Math.PI) / 360;
    camera.fov = Math.min(88, (Math.atan(Math.tan(fov) * Math.max(1, 1.55 / camera.aspect)) * 360) / Math.PI);
    camera.lookAt(shot(s, 4), shot(s, 5), shot(s, 6));
    const full = span(s, 2.0, 2.4);
    if (W / HT > 1.1) camera.setViewOffset(W, HT, -W * 0.1 * (1 - full), 0, W, HT);
    else camera.setViewOffset(W, HT, 0, HT * 0.13 * (1 - span(s, 6.5, 7)), W, HT);
    camera.updateMatrixWorld();
  };

  /** 每段文字在场景里的位置。按它出场时的镜头摆放，之后固定在世界里，镜头移动时自然产生视差。 */
  function layoutWords() {
    const wide = W / HT > 1.1;
    const up = new THREE.Vector3(0, 1, 0), flat = new THREE.Quaternion();
    const ray = new THREE.Vector3();
    // 屏幕上 (nx, ny) 处、离镜头 d 的点，只取水平朝向，让字保持直立
    const facing = (s, nx, ny, d) => {
      pose(s);
      ray.set(nx, ny, 0.5).unproject(camera).sub(camera.position);
      const position = camera.position.clone().addScaledVector(ray, d / ray.dot(camera.getWorldDirection(new THREE.Vector3())));
      const face = camera.getWorldDirection(new THREE.Vector3());
      if (position.y < 0) { // 落点在地面以下时，沿视线拉近到正好立在地上
        const k = camera.position.y / (camera.position.y - position.y);
        position.lerpVectors(camera.position, position, k);
        d *= k;
      }
      const tall = 2 * d * Math.tan((camera.fov * Math.PI) / 360); // 该距离上屏幕的高度
      return { position, quaternion: new THREE.Quaternion().setFromAxisAngle(up, Math.atan2(-face.x, -face.z)), tall, across: tall * camera.aspect,
        local: position.clone().applyMatrix4(camera.matrixWorldInverse) };
    };
    const put = (id, at, size, noteSize, columns, { follow, grounded, ...more } = {}) => {
      Object.assign(words.byId[id], { follow, grounded, local: at.local, turn: at.quaternion.clone() });
      words.layout(id, { position: at.position, quaternion: at.quaternion, size: at.across * size, noteSize: at.across * noteSize, columns, ...more });
    };

    let at = facing(0, -0.88, -0.5, 6.4);
    if (wide) at.position.y = 0;
    put('hero', at, wide ? 0.088 : 0.148, wide ? 0.0125 : 0.038, wide ? 24 : 21, { gap: 0.12, forward: 0.05, follow: wide ? 0.6 : 0.95, grounded: true });
    at = wide ? facing(1.45, -0.9, -0.36, 4.6) : facing(1.45, -0.9, -0.42, 4.2);
    put('wait', at, wide ? 0.058 : 0.125, wide ? 0.0118 : 0.038, wide ? 28 : 22, { gap: 0.1, forward: 0.1, follow: wide ? 0.9 : 0.97 });
    at = facing(2.75, -0.88, wide ? -0.5 : -0.34, 11);
    put('now', at, wide ? 0.046 : 0.115, wide ? 0.0122 : 0.038, wide ? 36 : 22, { gap: 0.2, follow: 0.98, grounded: true });
    // 浮雕在阶梯的正面
    words.layout('rise', { position: new THREE.Vector3(wide ? 1.2 : -1.5, wide ? 4.3 : 5.5, 0.46), quaternion: flat, size: wide ? 2.1 : 1.8,
      noteSize: wide ? 0.54 : 0.95, columns: wide ? 28 : 17, gap: 0.35, forward: 0.12 });
    at = wide ? facing(5.75, -0.88, 0.42, 33) : facing(5.75, -0.9, -0.42, 26);
    put('rank', at, wide ? 0.044 : 0.125, wide ? 0.0132 : 0.038, wide ? 24 : 22, { gap: wide ? 0.5 : 0.8, follow: wide ? 0.4 : 0.98, grounded: !wide });
    // 平躺在柱环中央
    words.layout('end', { position: new THREE.Vector3(0, 0, 0.3), quaternion: flat.clone().setFromAxisAngle(new THREE.Vector3(1, 0, 0), -Math.PI / 2),
      size: wide ? 1.65 : 1.6, noteSize: wide ? 0.58 : 0.95, columns: wide ? 14 : 9, gap: 0.5, forward: 0.1 });
  }

  function draw(s, time) {
    const toRow = [1.95, 2.5], toStairs = [3.6, 4.1], toTowers = [4.95, 5.45], toSpiral = [6.2, 6.75];
    const now = START + clamp((s - 2.62) / 0.93) * (N - START);
    const hide = span(s, 2.05, 2.5);
    const heat = 1 - span(s, 3.5, 3.95);
    const sparks = heat * (1 - 0.6 * hide);
    look.uTime.value = still.matches ? 0 : time;
    look.uHeat.value = heat;
    look.uDetail.value = 1 - span(s, 3.55, 3.95);
    look.uNow.value = hide > 0.9 ? now : -99;
    labels.uniforms.fade.value = 1 - span(s, 3.5, 3.7);
    labels.uniforms.far.value = mix(10.5, 30, span(s, 1.5, 2.1));
    labels.uniforms.quiet.value = W / HT > 1.1 && s > 0.95 && s < 1.9 ? 1 : 0;
    labels.mesh.visible = labels.uniforms.fade.value > 0.01;
    bloom.strength = 0.32 * heat;
    bloom.enabled = heat > 0.01;

    for (let i = 0; i < N; i++) {
      const lag = (i / N) * 0.35;
      const part = ([a, b]) => ease(clamp(((s - a) / (b - a)) * 1.35 - lag));
      const [p1, p2, p3, p4] = [toRow, toStairs, toTowers, toSpiral].map(part);
      const v = spiral[i].map((base, c) =>
        mix(mix(mix(mix(base, row[i][c], p1), stairs[i][c], p2), towers[i][c], p3), halo[i][c], p4));
      // 还没发生的失效沉到地面以下，随“现在”逐根升起
      const known = i < START ? 1 : mix(1, ease(clamp(now - i)), hide * (1 - p2));
      dummy.position.set(v[0], v[1], v[2]);
      dummy.rotation.y = v[6];
      dummy.scale.set(v[3], Math.max(0.004, v[4] * known), v[5]);
      dummy.updateMatrix();
      bars.setMatrixAt(i, dummy.matrix);
      labels.set(i, v[0], v[1] + v[4] * known, v[2], mix(0.8, 0.44, p1), clamp(known * 3 - 2) * (1 - p2));
      for (let q = i * 3; q < i * 3 + 3; q++) {
        const life = (time * (0.1 + seed[q * 3] * 0.16) + seed[q * 3 + 1]) % 1;
        const a = seed[q * 3 + 2] * 6.28 + life * 3;
        sparkAt.setXYZ(q, v[0] + Math.sin(a) * (0.12 + life * 0.35), v[1] + v[4] * known + life * 2.2, v[2] + Math.cos(a * 1.3) * (0.12 + life * 0.35));
        const c = Math.sin(life * Math.PI) ** 2 * known * sparks;
        sparkColor.setXYZ(q, 3.2 * c, 1.15 * c, 0.3 * c);
      }
      tint.copy(brass).lerp(ash, 0.75 * p3 * (1 - p4));
      if (i < PER) tint.lerp(red, p3 * (1 - p4));
      bars.setColorAt(i, tint);
    }
    bars.instanceMatrix.needsUpdate = true;
    bars.instanceColor.needsUpdate = true;
    sparkAt.needsUpdate = sparkColor.needsUpdate = true;
    labels.update();
    dust.visible = sparks > 0.01;

    const showMarks = span(s, 2.45, 2.62) * (1 - span(s, 3.55, 3.75));
    marks.visible = showMarks > 0.01;
    for (let j = 0; marks.visible && j < M; j++) {
      const i = START + j;
      const seen = clamp(now - i + 1) * showMarks;
      dummy.position.set(rowX(i), data.predictions[j] * H, 0.02);
      dummy.rotation.y = 0;
      dummy.scale.set(0.4 * seen + 1e-4, 0.07 * seen + 1e-4, 0.42 * seen + 1e-4);
      dummy.updateMatrix();
      marks.setMatrixAt(j, dummy.matrix);
    }
    marks.instanceMatrix.needsUpdate = true;

    const gone = 1 - span(s, 4.95, 5.1);
    [[goLine, 4.1, 4.6], [moLine, 4.2, 4.7]].forEach(([mesh, a, b]) => {
      const part = clamp((s - a) / (b - a));
      mesh.visible = part > 0 && gone > 0.02;
      mesh.geometry.setDrawRange(0, Math.floor(320 * part) * 48);
      mesh.scale.y = gone;
    });

    /* 光线：从夜到日 */
    const [li, lt] = at(lights, s);
    const A = lights[li], B = lights[li + 1];
    scene.background.copy(c1.set(A[1]).lerp(c2.set(B[1]), lt));
    const night = 1 - span(s, 3.5, 4.05);
    scene.fog.color.copy(scene.background).lerp(c1.set(0x5a2408), night * mix(0.75, 0.2, span(s, 1.9, 2.6)));
    ground.material.color.set(0xdcc793).lerp(c1.set(0x5c4326).lerp(c2.set(0x33241a), span(s, 1.9, 2.6)), night);
    const sunAt = A[6].map((v, n) => mix(v, B[6][n], lt));
    dome.material.uniforms.base.value.copy(scene.background);
    dome.material.uniforms.power.value = 1 - span(s, 1.9, 2.9) * 0.75 - span(s, 3.5, 4.0) * 0.25;
    dome.material.uniforms.dir.value.set(sunAt[0], sunAt[2]).normalize();
    dome.position.copy(camera.position).setY(0);
    sun.color.copy(c1.set(A[2]).lerp(c2.set(B[2]), lt));
    sun.intensity = mix(A[3], B[3], lt);
    sky.intensity = mix(A[4], B[4], lt);
    scene.environmentIntensity = mix(A[5], B[5], lt);
    sun.position.set(...sunAt);
    scene.fog.near = mix(A[7], B[7], lt);
    scene.fog.far = mix(A[8], B[8], lt);

    /* 相机：窄屏放大视角，文字占左侧（窄屏占下方），主体让到另一侧 */
    pose(s, !still.matches);

    /* 文字与标注 */
    root.classList.toggle('day', s > 3.85);
    words.update(s, time, still.matches);
    const nowText = words.byId.now;
    for (const item of Object.values(words.byId)) {
      if (!item.follow || !item.group.visible) continue;
      // 字在场景里，同时按比例跟随镜头：有视差，又不会滑出画面
      point.copy(item.local).applyMatrix4(camera.matrixWorld);
      if (item.grounded) point.y = item.home.y;
      item.group.position.lerpVectors(item.home, point, item.follow);
      const face = camera.getWorldDirection(new THREE.Vector3());
      item.group.quaternion.copy(item.turn).slerp(new THREE.Quaternion().setFromAxisAngle(camera.up, Math.atan2(-face.x, -face.z)), item.follow);
    }
    const lit = [words.byId.hero, words.byId.wait, nowText].find((w) => w.group.visible);
    forge.intensity = lit ? lit.uniforms.uBurn.value * (lit === nowText ? 26 : 14) * (0.94 + 0.06 * Math.sin(time * 7) * Math.sin(time * 4.3)) : 0;
    if (lit) forge.position.copy(lit.group.position).add(point.set(2.2, 1.2, 1.6).applyQuaternion(lit.group.quaternion));
    const j = clamp(Math.floor(now) - START, 0, M - 1);
    if (nowText.group.visible) words.stats([
      [String(START + j + 1), '第几次失效'],
      [String(Math.round(data.predictions[j])), '预测（秒）', '#ff8a5c'],
      [now - START - j > 0.5 || j === M - 1 ? String(Math.round(data.intervals[START + j])) : '…', '实际（秒）'],
    ]);
    const cta = $('cta');
    cta.style.opacity = clamp((s - 6.85) / 0.12);
    cta.style.visibility = s > 6.86 ? 'visible' : 'hidden';

    const showTowers = span(s, 5.35, 5.55) * (1 - span(s, 6.15, 6.28));
    tags.forEach((el, k) => place(el, towerX(k), data.mae[k].value * maeH + 0.35, 0.85, showTowers));
    const showLines = span(s, 4.6, 4.75) * gone;
    lineTags.forEach(([el, [t, m]]) => place(el, timeX(t) + 1.1, countY(m) + (el.textContent === 'MO' ? 0.5 : -0.5), 0.85, showLines));
    $('rail').style.transform = `scaleX(${s / END})`;
    composer.render();
  }

  /* ---------- 滚动与主循环 ---------- */
  addEventListener('pointermove', (e) => {
    if (e.pointerType !== 'mouse') return;
    pointer.tx = (e.clientX / W) * 2 - 1;
    pointer.ty = (e.clientY / HT) * 2 - 1;
  });
  const target = () => (scrollY / Math.max(1, root.scrollHeight - innerHeight)) * END;
  addEventListener('resize', resize);
  resize();
  let s = target(), last = performance.now(), frames = 0, spent = 0;
  renderer.setAnimationLoop((ms) => {
    const dt = Math.min(0.1, (ms - last) / 1000);
    last = ms;
    spent += dt;
    if (++frames === 45) {
      if (spent / frames > 1 / 48 && quality > 0.55 && ms > 2500) {
        quality *= 0.85;
        resize();
      }
      frames = spent = 0;
    }
    const k = still.matches ? 1 : 1 - Math.exp(-dt * 5.5); // 阻尼跟随，消除滚轮的一格一格
    s += (target() - s) * k;
    pointer.x += (pointer.tx - pointer.x) * Math.min(1, dt * 3);
    pointer.y += (pointer.ty - pointer.y) * Math.min(1, dt * 3);
    draw(clamp(s, 0, END), ms / 1000);
  });
  root.classList.add('ready');
}
