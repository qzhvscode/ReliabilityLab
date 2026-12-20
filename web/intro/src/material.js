/** 柱子、地面和数字标签的材质。图案按真实尺寸计算，柱子拉伸时刻痕和倒角不变形。 */
import * as THREE from 'three';

export const NOISE = `
  float hash3(vec3 p){ p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  float noise3(vec3 x){
    vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(hash3(i), hash3(i + vec3(1,0,0)), f.x), mix(hash3(i + vec3(0,1,0)), hash3(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(hash3(i + vec3(0,0,1)), hash3(i + vec3(1,0,1)), f.x), mix(hash3(i + vec3(0,1,1)), hash3(i + vec3(1,1,1)), f.x), f.y), f.z);
  }
  vec3 spread(vec3 p){ p = fract(p * vec3(0.1031, 0.1030, 0.0973)); p += dot(p, p.yxz + 33.33); return fract((p.xxy + p.yxx) * p.zyx); }
  // 到最近两个晶胞边界的距离：得到折线状的裂纹
  float cells(vec3 x){
    vec3 n = floor(x), f = fract(x); float a = 9.0, b = 9.0;
    for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++) for (int k = -1; k <= 1; k++) {
      vec3 g = vec3(float(i), float(j), float(k)), q = n + g;
      float d = length(g + spread(q) - f);
      if (d < a) { b = a; a = d; } else if (d < b) b = d;
    }
    return b - a;
  }
  float fbm3(vec3 p){ return noise3(p) * 0.55 + noise3(p * 2.1 + 7.0) * 0.3 + noise3(p * 4.3 + 13.0) * 0.15; }
`;

export function emberBars(material, uniforms) {
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', `#include <common>
        attribute float aId;
        varying vec3 vP, vS, vN0, vAx, vAy, vAz; varying float vId;`)
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vS = vec3(length(instanceMatrix[0].xyz), length(instanceMatrix[1].xyz), length(instanceMatrix[2].xyz));
        vP = position * vS; vN0 = normal; vId = aId;
        vAx = normalMatrix * (instanceMatrix[0].xyz / vS.x);
        vAy = normalMatrix * (instanceMatrix[1].xyz / vS.y);
        vAz = normalMatrix * (instanceMatrix[2].xyz / vS.z);`);
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
        uniform float uTime, uHeat, uDetail, uNow, uTick;
        varying vec3 vP, vS, vN0, vAx, vAy, vAz; varying float vId;
        ${NOISE}
        float groove(float y, float unit, float w){ float d = abs(fract(y / unit - 0.5) - 0.5) * unit; return 1.0 - smoothstep(w * 0.5, w, d); }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        vec3 seedP = vP + vId * 3.7;
        vec3 edge = vec3(0.5 * vS.x - abs(vP.x), min(vP.y, vS.y - vP.y), 0.5 * vS.z - abs(vP.z));
        vec3 isFace = step(0.5, abs(vN0));
        float rim = min(min(edge.x + isFace.x * 9.0, edge.y + isFace.y * 9.0), edge.z + isFace.z * 9.0);
        float patina = fbm3(seedP * vec3(3.0, 1.2, 3.0));
        float brushed = noise3(vec3(seedP.x * 60.0, seedP.y * 2.0, seedP.z * 60.0));
        float wear = (1.0 - smoothstep(0.0, 0.03, rim + (patina - 0.5) * 0.03)) * uDetail;
        // 刻痕：每 100 秒一道短线，每 1000 秒一道贯通的长线
        float lateral = isFace.x > 0.5 ? vP.z / vS.z : vP.x / vS.x;
        float side = 1.0 - isFace.y;
        float cut = side * uDetail * max(groove(vP.y, uTick, 0.011) * step(lateral, -0.12), groove(vP.y, uTick * 10.0, 0.02));
        cut *= smoothstep(0.04, 0.07, vP.y);
        diffuseColor.rgb *= mix(1.0, 0.45 + 0.75 * patina + 0.25 * brushed, uDetail);
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.95, 0.66, 0.34), wear * 0.65);
        diffuseColor.rgb *= 1.0 - 0.85 * cut;`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        roughnessFactor = mix(roughnessFactor, clamp(0.24 + 0.5 * patina + 0.14 * brushed - 0.12 * wear + 0.4 * cut, 0.12, 1.0), uDetail);`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        vec3 bend = (1.0 - smoothstep(vec3(0.0), vec3(0.028), edge)) * (1.0 - isFace) * uDetail;
        bend.y *= step(0.5 * vS.y, vP.y);
        normal = normalize(normal + sign(vP.x) * bend.x * vAx + bend.y * vAy + sign(vP.z) * bend.z * vAz
          + (brushed - 0.5) * 0.06 * uDetail * (vAx + vAz));`)
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
        float down = vS.y - vP.y;
        float flick = 0.75 + 0.25 * sin(uTime * 2.3 + vId * 1.7) * sin(uTime * 3.7 + vId * 0.9);
        // 火光只占柱顶一段，矮柱按自身高度收窄
        float reach = 0.07 + 0.10 * min(vS.y, 4.0);
        float crack = 0.0;
        if (uHeat > 0.0 && down < reach * 3.5)
          crack = (1.0 - smoothstep(0.0, 0.07, cells(seedP * vec3(6.5, 4.0, 6.5) + (patina - 0.5) * 1.2))) * exp(-down / reach) * smoothstep(0.35, 0.6, patina + 0.35 * exp(-down / reach));
        float coal = exp(-down / 0.05) * smoothstep(0.35, 0.75, fbm3(seedP * 6.0 + vec3(0.0, uTime * 0.12, 0.0))) * 0.8;
        float fresh = 1.0 + 3.0 * exp(-max(uNow - vId, 0.0) * 0.7) * step(0.0, uNow);
        float alive = smoothstep(0.02, 0.045, vS.y) * uHeat * flick * fresh;
        totalEmissiveRadiance += alive * (crack * vec3(3.4, 0.75, 0.10) + coal * vec3(2.0, 0.42, 0.05));`);
  };
  return material;
}

export function roughGround(material) {
  material.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vW;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvW = (modelMatrix * vec4(position, 1.0)).xyz;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>\nvarying vec3 vW;\n${NOISE}`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        float near = 1.0 - smoothstep(12.0, 45.0, length(vViewPosition));
        float soil = fbm3(vec3(vW.x * 0.9, 0.0, vW.z * 0.9)), grit = noise3(vec3(vW.x * 22.0, 1.0, vW.z * 22.0));
        diffuseColor.rgb *= mix(1.0, 0.72 + 0.42 * soil + 0.16 * grit, near);`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        roughnessFactor = mix(0.94, 0.5 + 0.6 * soil, near);`);
  };
  return material;
}

/** 每根柱子顶上的秒数：一张贴图装下全部数字，始终朝向镜头，会被前面的柱子挡住。 */
export function valueLabels(values, renderer) {
  const COLS = 8, ROWS = Math.ceil(values.length / COLS), CW = 256, CH = 96;
  const canvas = document.createElement('canvas');
  canvas.width = COLS * CW;
  canvas.height = ROWS * CH;
  const pen = canvas.getContext('2d');
  pen.font = '700 88px "Times New Roman", serif';
  pen.textAlign = 'center';
  pen.textBaseline = 'middle';
  pen.fillStyle = '#fff';
  values.forEach((v, i) => pen.fillText(String(Math.round(v)), ((i % COLS) + 0.5) * CW, (Math.floor(i / COLS) + 0.54) * CH));
  const map = new THREE.CanvasTexture(canvas);
  map.anisotropy = renderer.capabilities.getMaxAnisotropy();

  const base = new THREE.PlaneGeometry(1, CH / CW);
  const geometry = new THREE.InstancedBufferGeometry();
  geometry.index = base.index;
  geometry.setAttribute('position', base.attributes.position);
  geometry.setAttribute('uv', base.attributes.uv);
  const spot = new THREE.InstancedBufferAttribute(new Float32Array(values.length * 4), 4); // xyz + 宽
  const cell = new THREE.InstancedBufferAttribute(new Float32Array(values.length * 3), 3); // 贴图格 + 透明度
  geometry.setAttribute('spot', spot);
  geometry.setAttribute('cell', cell);
  geometry.instanceCount = values.length;
  const uniforms = { map: { value: map }, fade: { value: 1 }, far: { value: 14 }, quiet: { value: 0 } };
  const material = new THREE.ShaderMaterial({
    uniforms, transparent: true, depthWrite: false,
    vertexShader: `uniform float far, quiet; attribute vec4 spot; attribute vec3 cell; varying vec2 vUv; varying float vA;
      void main(){
        vec4 eye = modelViewMatrix * vec4(spot.xyz, 1.0);
        float w = spot.w * clamp(-eye.z / 11.0, 0.3, 1.0); // 近处不放大
        vec4 mid = projectionMatrix * eye; mid /= mid.w;
        eye.xy += position.xy * w; eye.y += w * 0.24 + 0.1;
        vUv = vec2((cell.x + uv.x) / ${COLS}.0, 1.0 - (cell.y + 1.0 - uv.y) / ${ROWS}.0);
        vA = cell.z * smoothstep(far * 1.5, far, -eye.z) * smoothstep(1.2, 2.6, -eye.z);
        vA *= 1.0 - quiet * smoothstep(0.02, -0.12, mid.x) * smoothstep(0.12, 0.0, mid.y); // 给左下角的文字让位
        gl_Position = projectionMatrix * eye;
      }`,
    fragmentShader: `uniform sampler2D map; uniform float fade; varying vec2 vUv; varying float vA;
      void main(){
        float a = texture2D(map, vUv).a * vA * fade;
        if (a < 0.02) discard;
        gl_FragColor = vec4(vec3(1.0, 0.80, 0.52), a);
      }`,
  });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.frustumCulled = false;
  mesh.renderOrder = 3;
  return {
    mesh, uniforms,
    set(i, x, y, z, width, alpha) {
      spot.setXYZW(i, x, y, z, width);
      cell.setXYZ(i, i % COLS, Math.floor(i / COLS), alpha);
    },
    update() { spot.needsUpdate = cell.needsUpdate = true; },
  };
}
