/** 场景里的文字：标题是有厚度、会投影的实体字，说明文字画在同一透视的平面上。出现和消失都像余烬一样烧开。 */
import * as THREE from 'three';
import { SVGLoader } from 'three/examples/jsm/loaders/SVGLoader.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { NOISE } from './material.js';
import glyphs from './glyphs.json';

const clamp01 = (v) => Math.min(1, Math.max(0, v));
const FONT = '"Noto Serif SC", "Source Han Serif SC", "STZhongsong", "Songti SC", "SimSun", serif';

// night：烧红的铁字；day：墨色的字
export const COPY = [
  { id: 'hero', a: -1, b: 0.55, night: true, title: ['下一次失效，', '还要等多久？'],
    text: '向下滚动，跟着一组真实的软件失效记录走一遍。' },
  { id: 'wait', a: 1.28, b: 2.0, night: true, title: ['136 次失效，', '136 段等待'],
    text: '每根柱子是相邻两次失效的间隔，从中心向外排开。柱顶数字是秒数，每道刻痕 100 秒，火光就是失效的那一刻。' },
  { id: 'now', a: 2.4, b: 3.5, night: true, title: ['站在第 68 次，', '只看得到过去'],
    text: '模型用已经发生的失效预测下一段等待，结果揭晓后再往前走一步。红色横片是 MO 模型的预测。' },
  { id: 'rise', a: 4.2, b: 4.95, night: false, title: ['失效来得', '越来越慢'],
    text: '把次数沿测试时间累加，就得到这段阶梯。两条曲线是 GO 和 MO 模型的拟合，越平缓，失效越稀疏。' },
  { id: 'rank', a: 5.35, b: 6.2, night: false, title: ['八个模型，', '同一批考题'],
    text: '在同样的 68 次失效上比较平均绝对误差，单位是秒。越矮，预测越准。' },
  { id: 'end', a: 6.6, b: 9, night: false, title: ['现在能发布吗？', '让数据来回答'],
    text: '导入失效记录，比较模型，算出还需要测试多久。' },
];

function letters(lines, align) {
  const parts = [];
  lines.forEach((line, row) => {
    const chars = [...line];
    const width = chars.reduce((sum, c) => sum + (c === ' ' ? 0.22 : glyphs[c].w), 0);
    const trail = /[，？]$/.test(line) ? 0.5 : 0; // 行末标点悬挂，居中时不计半个空位
    let x = align === 'center' ? -(width - trail) / 2 : 0;
    for (const c of chars) {
      if (c === ' ') { x += 0.22; continue; }
      const path = new THREE.ShapePath();
      for (const [op, ...n] of glyphs[c].d) {
        if (op === 'M') path.moveTo(n[0], n[1]);
        else if (op === 'L') path.lineTo(n[0], n[1]);
        else if (op === 'Q') path.quadraticCurveTo(...n);
        else if (op === 'C') path.bezierCurveTo(...n);
      }
      const shapes = SVGLoader.createShapes(Object.assign(path, { userData: { style: { fillRule: 'nonzero' } } }));
      const body = new THREE.ExtrudeGeometry(shapes, {
        depth: 0.2, bevelEnabled: true, bevelThickness: 0.014, bevelSize: 0.009, bevelOffset: -0.006, bevelSegments: 1, curveSegments: 5,
      });
      body.translate(x, (lines.length - 1 - row) * 1.14 + 0.1, 0); // 字形最低处约 -0.1，抬到地面上
      parts.push(body);
      x += glyphs[c].w;
    }
  });
  return mergeGeometries(parts);
}

const BURN = `
  uniform float uBurn, uTime;
  float burnAt(vec3 p){ return fbm3(p * 2.4) * 0.8 + noise3(p * 11.0) * 0.2; }`;

function letterMaterial(night) {
  const uniforms = { uBurn: { value: 0 }, uTime: { value: 0 }, uNight: { value: night ? 1 : 0 } };
  const material = new THREE.MeshStandardMaterial(night
    ? { color: 0x8a5a2a, roughness: 0.42, metalness: 0.6 }
    : { color: 0x3a2614, roughness: 0.5, metalness: 0.35 });
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vP, vN0;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvP = position; vN0 = normal;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>\nvarying vec3 vP, vN0; uniform float uNight;\n${NOISE}${BURN}`)
      .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
        float left = uBurn * 1.1 - burnAt(vP) ;
        if (left < 0.0) discard;`)
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
        float face = smoothstep(0.6, 0.95, vN0.z);
        float cool = fbm3(vP * vec3(2.6, 2.6, 1.0) + vec3(0.0, -uTime * 0.05, 0.0));
        float vein = 1.0 - smoothstep(0.0, 0.05, cells(vP * 4.5 + cool * 0.8));
        // 正面像刚出炉的铁：亮处浅金，冷却处偏橙，侧面只透一点红
        vec3 iron = mix(vec3(0.82, 0.36, 0.09), vec3(1.15, 0.80, 0.44), smoothstep(0.3, 0.62, cool));
        totalEmissiveRadiance += uNight * (face * iron * (1.0 + 0.45 * vein) + (1.0 - face) * vec3(0.16, 0.035, 0.005));
        totalEmissiveRadiance += (1.0 - smoothstep(0.0, 0.07, left)) * (1.0 - smoothstep(0.97, 1.0, uBurn)) * vec3(4.5, 1.1, 0.16);`);
  };
  return { material, uniforms };
}

function notePlane(night) {
  const canvas = document.createElement('canvas');
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = 8;
  const uniforms = { map: { value: map }, uBurn: { value: 0 }, uTime: { value: 0 } };
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShaderMaterial({
    uniforms, transparent: true, depthTest: false, depthWrite: false, toneMapped: false,
    vertexShader: 'varying vec2 vUv; varying vec3 vP; void main(){ vUv = uv; vP = (modelMatrix * vec4(position, 1.0)).xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `varying vec2 vUv; varying vec3 vP; uniform sampler2D map;\n${NOISE}${BURN}
      void main(){
        vec4 ink = texture2D(map, vUv);
        ink.a *= smoothstep(0.0, 0.12, uBurn * 1.12 - burnAt(vP * 1.5));
        if (ink.a < 0.01) discard;
        ink.a = pow(ink.a, ${night ? '0.62' : '0.45'}); // 缩小后笔画不发虚
        ink.rgb *= ${night ? '1.5' : '0.5'};
        gl_FragColor = ink;
      }`,
  }));
  mesh.renderOrder = 5;
  const EM = 64; // 每个字的贴图像素
  /** 按每行字数排版；stats 为 [数值, 名称, 颜色]。返回以字为单位的宽高。 */
  const draw = (text, columns, stats) => {
    const lines = [];
    let line = '', used = 0;
    for (const token of text.match(/[A-Za-z0-9]+|./g)) {
      const w = /^[ -~]+$/.test(token) ? token.length * 0.55 : 1;
      if (used + w > columns && !/[，。；：]/.test(token)) { lines.push(line); line = ''; used = 0; if (token === ' ') continue; }
      line += token;
      used += w;
    }
    lines.push(line);
    const wide = columns + 1.5, high = lines.length * 1.75 + (stats ? 4.6 : 0.3);
    if (canvas.width !== wide * EM || canvas.height !== Math.ceil(high * EM)) {
      canvas.width = wide * EM;
      canvas.height = Math.ceil(high * EM);
      map.dispose();
    }
    const pen = canvas.getContext('2d');
    pen.clearRect(0, 0, canvas.width, canvas.height);
    pen.textBaseline = 'top';
    pen.shadowColor = night ? 'rgba(12,7,3,.95)' : 'rgba(0,0,0,0)';
    pen.shadowBlur = 34;
    pen.fillStyle = night ? '#f7dfb0' : '#33200f';
    pen.font = `700 ${EM}px ${FONT}`;
    for (let pass = night ? 5 : 1; pass--;) lines.forEach((l, i) => pen.fillText(l, 8, i * 1.75 * EM + 12));
    (stats ?? []).forEach(([value, label, color], i) => {
      const x = 8 + i * EM * 6.2, y = (lines.length * 1.75 + 0.7) * EM;
      pen.fillStyle = color ?? '#ffe9bf';
      pen.font = `900 ${EM * 2.1}px ${FONT}`;
      pen.fillText(value, x, y);
      pen.fillStyle = '#d9b983';
      pen.font = `600 ${EM * 0.85}px ${FONT}`;
      pen.fillText(label, x, y + EM * 2.6);
    });
    map.needsUpdate = true;
    return [canvas.width / EM, canvas.height / EM];
  };
  return { mesh, uniforms, draw };
}

export function worldType(scene) {
  const items = COPY.map((copy) => {
    const group = new THREE.Group();
    const { material, uniforms } = letterMaterial(copy.night);
    const title = new THREE.Mesh(letters(copy.title, copy.id === 'end' ? 'center' : 'left'), material);
    title.castShadow = title.receiveShadow = true;
    const note = notePlane(copy.night);
    group.add(title, note.mesh);
    group.visible = false;
    scene.add(group);
    return { ...copy, group, title, note, uniforms };
  });
  const byId = Object.fromEntries(items.map((item) => [item.id, item]));
  let statsKey = '';
  return {
    byId,
    /** size：标题字高；noteSize：说明字高；columns：每行字数；gap：说明与标题的距离 */
    layout(id, { position, quaternion, size, noteSize, columns, gap = 0.35, forward = 0.3 }) {
      const item = byId[id];
      Object.assign(item, { columns, noteSize, home: position.clone() });
      item.group.position.copy(position);
      item.group.quaternion.copy(quaternion);
      item.title.scale.setScalar(size);
      const stats = id === 'now' ? [['0', '', null]] : undefined;
      const [w, h] = item.note.draw(item.text, columns, stats);
      statsKey = '';
      item.note.mesh.scale.set(w * noteSize, h * noteSize, 1);
      item.note.mesh.position.set(id === 'end' ? 0.75 * noteSize : (w * noteSize) / 2, -gap - (h * noteSize) / 2, forward);
    },
    stats(values) {
      const key = values.map((v) => v[0]).join();
      if (key === statsKey) return;
      statsKey = key;
      byId.now.note.draw(byId.now.text, byId.now.columns, values);
    },
    update(s, time, instant) {
      for (const item of items) {
        const on = clamp01((s - item.a) / 0.22) * clamp01((item.b - s) / 0.22);
        const burn = instant ? Math.round(on) : on;
        item.group.visible = burn > 0.01;
        item.title.castShadow = burn > 0.55;
        item.uniforms.uBurn.value = item.note.uniforms.uBurn.value = burn;
        item.uniforms.uTime.value = time;
      }
    },
  };
}
