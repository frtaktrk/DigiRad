// 3B çevre: sinyal gücünden oluşan arazi, cihaz işaretleri ve gök kubbesi
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { HALKALAR, GOK_YARICAPI, ADIM_10DB, yaricap, genlik, yayilim, araziYuksekligi, konum, gosterimAdi } from "./olcek.js";
import { el, renk } from "./yardimci.js";

const EN_COK = 64, KARE_MS = 1000 / 40;
const sakin = matchMedia("(prefers-reduced-motion: reduce)");

const TEPE_KODU = `
uniform vec4 uC[${EN_COK}]; uniform int uN;
float arazi(vec2 p){ float s=0.; for(int i=0;i<${EN_COK};i++){ if(i>=uN) break; vec4 c=uC[i]; vec2 d=p-c.xy;
  float g=c.z*exp(-dot(d,d)/(2.*c.w*c.w)); g*=g; s+=g*g; } return s>0. ? pow(s,.25) : 0.; }`;
const KOSE = `${TEPE_KODU}
varying vec2 vP; void main(){ vec3 p=position; vP=p.xz; p.y=arazi(p.xz); gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.); }`;
const PARCA = `${TEPE_KODU}
varying vec2 vP; uniform vec3 uB[7]; uniform vec3 uM; uniform vec3 uV; uniform vec3 uZ; uniform float uH[5]; uniform vec2 uS;
void main(){
  float r=length(vP); if(r>11.) discard;
  float h=arazi(vP), e=.02;
  vec2 egim=vec2(arazi(vP+vec2(e,0.))-h, arazi(vP+vec2(0.,e))-h)/e;
  float k=h/${ADIM_10DB.toFixed(3)}; int b=int(clamp(floor(k),0.,6.));
  vec3 c=uB[0]; for(int i=1;i<7;i++){ if(i<=b) c=uB[i]; }
  vec3 n=normalize(vec3(-egim.x,1.,-egim.y));
  c*=mix(1., .62+.5*dot(n,normalize(vec3(-.6,.75,-.6))), .85*smoothstep(0.,.25,length(egim)));
  float w=max(fwidth(k),1e-4), f=abs(fract(k+.5)-.5);
  c=mix(c,uM,(1.-smoothstep(w*.5,w*1.5,f))*step(.5,k)*.72);
  float wr=max(fwidth(r),1e-4), aci=atan(vP.x,-vP.y);
  for(int i=0;i<5;i++){ float d=abs(r-uH[i]); float kesik=step(.45,fract(aci*uH[i]*1.6)); c=mix(c,uM,(1.-smoothstep(wr*.4,wr*1.4,d))*kesik*.42); }
  if(uS.y>0. && r>uS.x && r<uS.y){ float t=fract((vP.x+vP.y)*2.4); c=mix(c,uV,.07+.24*step(.74,t)); }
  if(uS.y>0.){ float d=min(abs(r-uS.x),abs(r-uS.y)); c=mix(c,uV,1.-smoothstep(wr*.8,wr*2.,d)); }
  if(r>10.45){ float d=degrees(aci)+180.; float ic=step(10.72,r);
    float dolu=mix(step(.5,fract(d/20.)),1.-step(.5,fract(d/20.)),ic); c=mix(uB[0],uM,dolu*.82);
    if(abs(r-10.72)<wr||r<10.45+wr*1.5||r>11.-wr*2.) c=uM; }
  gl_FragColor=vec4(c,1.);
  #include <colorspace_fragment>
}`;

const SEKIL = {
  wifi: () => new THREE.OctahedronGeometry(0.17),
  ble: () => new THREE.SphereGeometry(0.125, 18, 12),
  ucak: () => new THREE.ConeGeometry(0.15, 0.42, 4).rotateX(Math.PI / 2),
  uydu: () => new THREE.BoxGeometry(0.17, 0.17, 0.17),
  sensor: () => new THREE.BoxGeometry(0.22, 0.22, 0.22),
};

export function sahneKur(kap, onSec) {
  let cizici;
  try {
    cizici = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  } catch {
    kap.append(el("p", { class: "aciklama", metin: "Bu tarayıcıda 3B çizim (WebGL) açılamadı. Cihazları sağdaki listeden izleyebilirsin." }));
    return { guncelle() {}, sec() {}, tema() {}, bak() {}, gorunur() {} };
  }
  cizici.setPixelRatio(Math.min(devicePixelRatio, 1.75));
  const katman = el("div", { class: "etiketler", "aria-hidden": "true" });
  kap.append(cizici.domElement, katman);

  const sahne = new THREE.Scene(), kamera = new THREE.PerspectiveCamera(38, 1, 0.1, 200);
  const denetim = new OrbitControls(kamera, cizici.domElement);
  Object.assign(denetim, { enableDamping: !sakin.matches, dampingFactor: 0.08, maxPolarAngle: 1.5, minDistance: 6, maxDistance: 48, enablePan: false });

  const uC = Array.from({ length: EN_COK }, () => new THREE.Vector4(0, 0, 0, 1));
  const u = {
    uC: { value: uC }, uN: { value: 0 }, uB: { value: Array.from({ length: 7 }, () => new THREE.Color()) }, uM: { value: new THREE.Color() },
    uV: { value: new THREE.Color() }, uZ: { value: new THREE.Color() }, uH: { value: HALKALAR.map(yaricap) }, uS: { value: new THREE.Vector2() },
  };
  sahne.add(new THREE.Mesh(new THREE.PlaneGeometry(22.2, 22.2, 260, 260).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({ uniforms: u, vertexShader: KOSE, fragmentShader: PARCA })));

  // Merkez: nirengi noktası işareti
  const cizgiMalz = new THREE.LineBasicMaterial(), kubbeMalz = new THREE.LineBasicMaterial({ transparent: true, opacity: 0.35 });
  const ucgen = [0, 1, 2, 0].map((i) => new THREE.Vector3(0.36 * Math.sin((i * 2 * Math.PI) / 3), 0, -0.36 * Math.cos((i * 2 * Math.PI) / 3)));
  const ben = new THREE.Group();
  const benMalz = new THREE.MeshBasicMaterial();
  ben.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(ucgen), cizgiMalz), new THREE.Mesh(new THREE.SphereGeometry(0.085, 16, 12), benMalz));
  sahne.add(ben);

  const kubbe = new THREE.Group();
  for (const derece of [0, 30, 60]) {
    const a = (derece * Math.PI) / 180, r = GOK_YARICAPI * Math.cos(a);
    kubbe.add(new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(Array.from({ length: 96 }, (_, i) => new THREE.Vector3(r * Math.sin((i * Math.PI) / 48), GOK_YARICAPI * Math.sin(a), r * Math.cos((i * Math.PI) / 48)))), kubbeMalz));
  }
  for (const az of [0, 90]) {
    kubbe.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(Array.from({ length: 65 }, (_, i) => {
      const a = (i * Math.PI) / 64, y = GOK_YARICAPI * Math.sin(a), d = GOK_YARICAPI * Math.cos(a);
      return az ? new THREE.Vector3(d, y, 0) : new THREE.Vector3(0, y, d);
    })), kubbeMalz));
  }
  kubbe.visible = false;
  sahne.add(kubbe);

  const bagGeo = new THREE.BufferGeometry().setFromPoints(Array.from({ length: 41 }, () => new THREE.Vector3()));
  const bagCizgisi = new THREE.Line(bagGeo, cizgiMalz.clone());
  bagCizgisi.visible = false;
  bagCizgisi.frustumCulled = false;
  sahne.add(bagCizgisi);

  const geo = Object.fromEntries(Object.entries(SEKIL).map(([k, f]) => [k, f()]));
  const malz = Object.fromEntries(Object.keys(SEKIL).map((k) => [k, [1, 0.35].map((o) => new THREE.MeshBasicMaterial({ transparent: o < 1, opacity: o }))]));
  const direkGeo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3(0, 1, 0)]);
  const direkMalz = Object.fromEntries(Object.keys(SEKIL).map((k) => [k, new THREE.LineBasicMaterial({ transparent: true, opacity: 0.75 })]));
  const halkaGeo = new THREE.RingGeometry(0.9, 1, 40).rotateX(-Math.PI / 2);

  const cihazlar = new Map(), etiketler = new Map();
  let secili = null, sonKare = 0, yerlesti = false, dokunuldu = false, gorunur = true, gen = 1, yuk = 1, hedefKamera = null;

  function etiketAl(k, sinif) {
    let e = etiketler.get(k);
    if (!e) { e = el("div", { class: `etiket ${sinif}` }); katman.append(e); etiketler.set(k, e); }
    return e;
  }

  function tema() {
    const bg = renk("zemin");
    sahne.background = new THREE.Color(bg);
    ["derin", "su-1", "su-2", "su-3", "kara-1", "kara-2", "kara-3"].forEach((r, i) => u.uB.value[i].set(renk(r)));
    u.uM.value.set(renk("murekkep")); u.uV.value.set(renk("vurgu"));
    cizgiMalz.color.set(renk("murekkep")); kubbeMalz.color.set(renk("uydu")); benMalz.color.set(renk("vurgu")); bagCizgisi.material.color.set(renk("wifi"));
    for (const k of Object.keys(SEKIL)) { malz[k].forEach((m) => m.color.set(renk(k))); direkMalz[k].color.set(renk(k)); }
  }

  function guncelle(liste) {
    const var_ = new Set();
    for (const c of liste) {
      const p = konum(c);
      if (!p) continue;
      var_.add(c.anahtar);
      let o = cihazlar.get(c.anahtar);
      if (!o) {
        const govde = new THREE.Mesh(geo[c.kaynak], malz[c.kaynak][0]), direk = new THREE.Line(direkGeo, direkMalz[c.kaynak]);
        const dalga = new THREE.Mesh(halkaGeo, new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false }));
        sahne.add(govde, direk, dalga);
        o = { govde, direk, dalga, x: p.x, z: p.z, y: 0, a: 0, son: c.son_gorulme, vurus: -1 };
        cihazlar.set(c.anahtar, o);
      }
      if (c.son_gorulme !== o.son) { o.son = c.son_gorulme; o.vurus = performance.now(); }
      Object.assign(o, { c, p, hedefA: p.gok ? 0 : genlik(c.dbm) });
      o.govde.material = malz[c.kaynak][c.soluk ? 1 : 0];
    }
    for (const [k, o] of cihazlar) if (!var_.has(k)) {
      sahne.remove(o.govde, o.direk, o.dalga); o.dalga.material.dispose(); cihazlar.delete(k);
      etiketler.get(k)?.remove(); etiketler.delete(k);
    }
    const gok = [...cihazlar.values()].some((o) => o.p.gok);
    if (gok !== kubbe.visible) { kubbe.visible = gok; if (yerlesti && !dokunuldu) bak(false); }
  }

  const v = new THREE.Vector3();
  function izdus(x, y, z) {
    v.set(x, y, z).project(kamera);
    return v.z > 1 ? null : { x: ((v.x + 1) / 2) * gen, y: ((1 - v.y) / 2) * yuk };
  }

  function etiketleriYerlestir() {
    const dolu = [], goster = new Set();
    const koy = (k, sinif, yazi, s, renkAdi, zorunlu, ortala) => {
      if (!s || s.x < -40 || s.x > gen + 40 || s.y < 0 || s.y > yuk) return;
      const e = etiketAl(k, sinif);
      if (e.textContent !== yazi) { e.textContent = yazi; e._g = 0; }
      e.classList.toggle("secili", k === secili);
      const g = (e._g ||= Math.min(190, e.offsetWidth || yazi.length * 8)), kutu = [ortala ? s.x - g / 2 : s.x + 10, s.y - 9, g, 18];
      if (!zorunlu && dolu.some((d) => kutu[0] < d[0] + d[2] + 4 && kutu[0] + kutu[2] + 4 > d[0] && kutu[1] < d[1] + d[3] && kutu[1] + kutu[3] > d[1])) return;
      dolu.push(kutu); goster.add(k);
      if (renkAdi) e.style.setProperty("--e", `var(--${renkAdi})`);
      e.style.transform = `translate(${kutu[0].toFixed(1)}px, ${kutu[1].toFixed(1)}px)`;
    };
    const sirali = [...cihazlar.entries()].sort(([ka, a], [kb, b]) => (kb === secili) - (ka === secili) || (b.c.ek.bagli ? 1 : 0) - (a.c.ek.bagli ? 1 : 0) || !!b.c.ad - !!a.c.ad || (b.c.dbm ?? -200) - (a.c.dbm ?? -200));
    koy("_ben", "", "Sen", izdus(0, ben.position.y + 0.1, 0.5), "murekkep", true, true);
    for (const [k, o] of sirali) koy(k, "", gosterimAdi(o.c), izdus(o.govde.position.x, o.govde.position.y, o.govde.position.z), o.c.kaynak, k === secili);
    const a = denetim.getAzimuthalAngle() + 0.5;
    for (const m of HALKALAR) { const r = yaricap(m), x = r * Math.sin(a), z = r * Math.cos(a); koy(`_h${m}`, "olcu", `${m} m`, izdus(x, araziYuksekligi(tepeler, x, z), z), null, false, true); }
    // Pusula yalnızca sahnede yönü gerçekten bilinen bir şey varken anlamlıdır
    if (kubbe.visible) for (const [ad, x, z] of [["Kuzey", 0, -11.5], ["Doğu", 11.7, 0], ["Güney", 0, 11.5], ["Batı", -11.7, 0]]) koy(`_${ad}`, "olcu", ad, izdus(x, 0, z), null, true, true);
    for (const [k, e] of etiketler) e.style.visibility = goster.has(k) ? "visible" : "hidden";
  }

  let tepeler = [];
  function kare(t) {
    requestAnimationFrame(kare);
    if (!gorunur || !yerlesti || document.hidden || t - sonKare < KARE_MS) return;
    const dt = Math.min(0.1, (t - sonKare) / 1000), y = sakin.matches ? 1 : 1 - Math.exp(-dt * 3.2);
    sonKare = t;
    if (hedefKamera) {
      kamera.position.lerp(hedefKamera, sakin.matches ? 1 : 1 - Math.exp(-dt * 6));
      if (kamera.position.distanceTo(hedefKamera) < 0.05) hedefKamera = null;
    }
    for (const o of cihazlar.values()) {
      o.x += (o.p.x - o.x) * y; o.z += (o.p.z - o.z) * y; o.a += (o.hedefA - o.a) * y;
    }
    tepeler = [...cihazlar.values()].filter((o) => !o.p.gok && o.a > 0.02).sort((a, b) => b.a - a.a).slice(0, EN_COK).map((o) => ({ x: o.x, z: o.z, a: o.a, s: yayilim(o.a) }));
    tepeler.forEach((p, i) => uC[i].set(p.x, p.z, p.a, p.s));
    u.uN.value = tepeler.length;
    ben.position.y = araziYuksekligi(tepeler, 0, 0) + 0.12;
    for (const [k, o] of cihazlar) {
      const yer = o.p.gok ? 0 : araziYuksekligi(tepeler, o.x, o.z), ust = o.p.gok ? o.p.y : yer + 0.42, buyuk = k === secili ? 1.6 : 1;
      o.govde.position.set(o.x, ust, o.z); o.govde.scale.setScalar(buyuk);
      if (o.c.kaynak === "ucak") o.govde.rotation.y = Math.PI - ((o.c.ek.rota ?? 0) * Math.PI) / 180;
      o.direk.visible = !o.p.gok || o.c.kaynak === "ucak" || k === secili;
      o.direk.position.set(o.x, yer, o.z); o.direk.scale.y = Math.max(0.01, ust - yer);
      const g = (t - o.vurus) / 900;
      o.dalga.visible = !sakin.matches && !o.p.gok && o.vurus > 0 && g < 1;
      if (o.dalga.visible) {
        o.dalga.position.set(o.x, ust, o.z); o.dalga.scale.setScalar(0.2 + g * 0.75);
        o.dalga.material.color.copy(malz[o.c.kaynak][0].color); o.dalga.material.opacity = 0.75 * (1 - g);
      }
    }
    const bagli = [...cihazlar.values()].find((o) => o.c.ek.bagli);
    bagCizgisi.visible = !!bagli;
    if (bagli) {
      const n = bagGeo.attributes.position;
      for (let i = 0; i <= 40; i++) { const f = i / 40, x = bagli.x * f, z = bagli.z * f; n.setXYZ(i, x, araziYuksekligi(tepeler, x, z) + 0.06, z); }
      n.needsUpdate = true;
    }
    const s = cihazlar.get(secili)?.c;
    s?.uzaklik && s.yon.temsili ? u.uS.value.set(yaricap(s.uzaklik.alt), yaricap(s.uzaklik.ust)) : u.uS.value.set(0, 0);
    denetim.update();
    cizici.render(sahne, kamera);
    etiketleriYerlestir();
  }

  // Tıklama: ekranda en yakın işareti seç
  let bas = null;
  cizici.domElement.addEventListener("pointerdown", (e) => { bas = [e.clientX, e.clientY]; hedefKamera = null; dokunuldu = true; });
  cizici.domElement.addEventListener("wheel", () => { hedefKamera = null; dokunuldu = true; }, { passive: true });
  cizici.domElement.addEventListener("pointerup", (e) => {
    if (!bas || Math.hypot(e.clientX - bas[0], e.clientY - bas[1]) > 6) return;
    const k = kap.getBoundingClientRect();
    let en = null, uzak = 30;
    for (const [a, o] of cihazlar) {
      const s = izdus(o.govde.position.x, o.govde.position.y, o.govde.position.z);
      const d = s ? Math.hypot(s.x - (e.clientX - k.left), s.y - (e.clientY - k.top)) : 99;
      if (d < uzak) { uzak = d; en = a; }
    }
    onSec(en);
  });

  // Diskin tamamı kadraja sığsın; gök kubbesi görünüyorsa biraz daha geriden bak
  const bakis = (ustten) => {
    const k = Math.max(1, 1.28 / kamera.aspect) * (kubbe.visible || ustten ? 1 : 0.96);
    return ustten ? new THREE.Vector3(0, 35 * k, denetim.target.z + 0.05) : new THREE.Vector3(0, 18.5 * k, 24.5 * k);
  };
  function bak(ustten) { hedefKamera = bakis(ustten); }
  new ResizeObserver(() => {
    if (!kap.clientWidth || !kap.clientHeight) return;
    [gen, yuk] = [kap.clientWidth, kap.clientHeight];
    cizici.setSize(gen, yuk); kamera.aspect = gen / yuk; kamera.updateProjectionMatrix();
    if (!dokunuldu) { kamera.position.copy(bakis(false)); hedefKamera = null; yerlesti = true; }
  }).observe(kap);
  denetim.target.set(0, 0.9, 0.3);
  tema();
  requestAnimationFrame(kare);
  return { guncelle, sec: (k) => { secili = k; }, tema, bak, gorunur: (g) => { gorunur = g; } };
}
