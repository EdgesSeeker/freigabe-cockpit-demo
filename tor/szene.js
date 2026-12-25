// Das Tor, schlanke Fassung: immer nur eine Karte und eine Sache zu tun. WebGL 2, ohne Bibliothek und ohne fremden Code.
// Stufe 1 fährt einmal von selbst durch, Stufe 3 wartet auf ein Ja. Die Fassung mit allen Wegen liegt in szene.js.
(() => {
  "use strict";
  const wurzel = document.getElementById("tor");
  const leinwand = wurzel.querySelector("canvas");
  const ruhig = matchMedia("(prefers-reduced-motion: reduce)");

  function ohne3d() {
    if (wurzel.classList.contains("ohne-3d")) return;
    wurzel.classList.add("ohne-3d");
    const bild = new Image();
    bild.className = "tor-ersatz";
    bild.alt = "Ein Tor, auf dem steht: Ab Stufe 2 nur mit Freigabe. Eine Karte der Stufe 3, Tagesbudget von 80 auf 140 EUR, wartet davor.";
    bild.src = "tor/standbild.webp";
    leinwand.after(bild);
  }

  const gl = leinwand.getContext("webgl2", { alpha: true, antialias: true, powerPreference: "low-power" });
  if (!gl) return ohne3d();

  // ---------- Rechnen ----------
  const mal = (a, b) => { const o = new Float32Array(16); for (let s = 0; s < 4; s++) for (let z = 0; z < 4; z++) for (let k = 0; k < 4; k++) o[s * 4 + z] += a[k * 4 + z] * b[s * 4 + k]; return o; };
  const minus = (a, b) => a.map((v, i) => v - b[i]);
  const kreuz = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const punkt = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const eins = (a) => { const l = Math.hypot(...a); return a.map((v) => v / l); };
  const blick = (von, zu) => { const z = eins(minus(von, zu)), x = eins(kreuz([0, 1, 0], z)), y = kreuz(z, x); return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -punkt(x, von), -punkt(y, von), -punkt(z, von), 1]); };
  const perspektive = (f, seite, n, w) => new Float32Array([f / seite, 0, 0, 0, 0, f, 0, 0, 0, 0, (w + n) / (n - w), -1, 0, 0, 2 * w * n / (n - w), 0]);
  const parallel = (b, h, n, w) => new Float32Array([1 / b, 0, 0, 0, 0, 1 / h, 0, 0, 0, 0, 2 / (n - w), 0, 0, 0, (w + n) / (n - w), 1]);
  // Lage: verschieben, um die Unterkante kippen (kx), um die Hochachse drehen (dy)
  const lage = (x, y, z, kx = 0, dy = 0) => { const c = Math.cos(kx), s = Math.sin(kx), C = Math.cos(dy), S = Math.sin(dy); return new Float32Array([C, 0, -S, 0, S * s, c, C * s, 0, S * c, -s, C * c, 0, x, y, z, 1]); };
  const linear = (hex) => [1, 3, 5].map((i) => (parseInt(hex.slice(i, i + 2), 16) / 255) ** 2);
  const klemme = (v, a, b) => Math.min(b, Math.max(a, v));
  const sanft = (t) => { t = klemme(t, 0, 1); return t * t * t * (t * (t * 6 - 15) + 10); };

  // ---------- Form: Platte mit runden Ecken und gebrochener Kante, unten auf y = 0 ----------
  function platte(b, h, t, r, k) {
    const ecke = r > .06 ? 7 : 2, fase = r > .06 ? 2 : 1, umriss = [], v = [], idx = [];
    for (let e = 0; e < 4; e++) for (let i = 0; i <= ecke; i++) {
      const w = (e + i / ecke) * Math.PI / 2, mx = (e === 0 || e === 3 ? 1 : -1) * (b / 2 - r), my = (e < 2 ? 1 : -1) * (h / 2 - r);
      umriss.push([mx, my, Math.cos(w), Math.sin(w)]);
    }
    const n = umriss.length, ringe = [];
    for (let i = 0; i <= fase; i++) { const w = i / fase * Math.PI / 2; ringe.push([k * (1 - Math.sin(w)), t / 2 - k + k * Math.cos(w), Math.sin(w), Math.cos(w)]); }
    for (let i = fase; i >= 0; i--) { const [e, z, nr, nz] = ringe[i]; ringe.push([e, -z, nr, -nz]); }
    for (const [ein, z, nr, nz] of ringe) for (const [mx, my, c, s] of umriss) v.push(mx + c * (r - ein), my + s * (r - ein) + h / 2, z, c * nr, s * nr, nz);
    for (let q = 0; q < ringe.length - 1; q++) for (let i = 0; i < n; i++) { const a = q * n + i, c = q * n + (i + 1) % n; idx.push(a, a + n, c, c, a + n, c + n); }
    const letzter = (ringe.length - 1) * n;
    for (let i = 1; i < n - 1; i++) idx.push(0, i, i + 1, letzter, letzter + i + 1, letzter + i);
    const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(v), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(idx), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 24, 0);
    gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 24, 12);
    return { vao, anzahl: idx.length, mass: [b, h] };
  }

  // ---------- Schattierung ----------
  const KANTE = 768; // klein und viermal weich gelesen: ruhiger Schattenrand ohne Körnung
  const VS = `#version 300 es
    layout(location=0) in vec3 p; layout(location=1) in vec3 n;
    uniform mat4 uM, uVP, uL; uniform vec2 uMass;
    out vec3 vW, vN, vL; out vec2 vT; out float vVorn;
    void main(){ vec4 w = uM * vec4(p, 1.); vW = w.xyz; vN = mat3(uM) * n; vec4 l = uL * w; vL = l.xyz * .5 + .5;
      vT = vec2(p.x / uMass.x + .5, 1. - p.y / uMass.y); vVorn = n.z; gl_Position = uVP * w; }`;
  const FS = `#version 300 es
    precision highp float; precision mediump sampler2DShadow;
    in vec3 vW, vN, vL; in vec2 vT; in float vVorn; out vec4 aus;
    uniform vec3 uFarbe, uKante, uLicht, uAuge, uHimmel, uGrund, uSchatten, uRand; uniform float uDeck, uArt; uniform sampler2D uBild; uniform sampler2DShadow uTiefe;
    uniform vec4 uNah[8];
    float schatten(float s){ if (any(greaterThan(abs(vL - .5), vec3(.49)))) return 1.; const float e = 1.25 / ${KANTE}.; vec3 q = vec3(vL.xy, vL.z - s);
      return .25 * (texture(uTiefe, q + vec3(e, e, 0)) + texture(uTiefe, q + vec3(-e, e, 0)) + texture(uTiefe, q + vec3(e, -e, 0)) + texture(uTiefe, q + vec3(-e, -e, 0))); }
    float nah(vec2 q){ float o = 0.; for (int i = 0; i < 8; i++) { vec4 k = uNah[i]; if (k.z <= 0.) break; vec2 d = max(abs(q - k.xy) - k.zw, 0.); float e = dot(d, d); o = max(o, .6 * exp(-e * 60.) + .4 * exp(-e * 7.)); } return o; }
    void main(){
      float q = gl_FragCoord.x / uRand.x, rand = smoothstep(0., uRand.y, q) * smoothstep(0., uRand.y, 1. - q) * smoothstep(0., uRand.z, gl_FragCoord.y) * smoothstep(-8.5, -2.5, vW.z);
      if (uArt > 1.5) { aus = vec4(uSchatten, 1.) * ((1. - schatten(.003)) * .26 * rand); return; }
      vec3 n = normalize(vN), v = normalize(uAuge - vW); float l = max(dot(n, uLicht), 0.), s = schatten(mix(.010, .0035, l));
      vec3 f = vVorn > .9 || uArt < .5 ? uFarbe : uKante; if (uArt > .5 && vVorn > .9) { vec4 b = texture(uBild, vT, -.8); vec3 t = b.rgb / max(b.a, .001); f = mix(f, t * t, b.a); }
      float o = 1.; if (uArt < .5 && n.y > .9 && vW.y < .01) o -= .6 * nah(vW.xz);
      vec3 c = f * (mix(uGrund, uHimmel, n.y * .5 + .5) * o + vec3(1., .985, .96) * l * s * .62);
      float g = max(dot(n, normalize(uLicht + v)), 0.); g *= g; g *= g; g *= g; g *= g; g *= g; c += g * .08 * s;
      aus = vec4(sqrt(min(c, 1.)), 1.) * uDeck * rand;
    }`;
  const VS2 = `#version 300 es
    layout(location=0) in vec3 p; uniform mat4 uM, uL; void main(){ gl_Position = uL * uM * vec4(p, 1.); }`;
  const FS2 = `#version 300 es
    precision highp float; uniform float uDeck; void main(){ if (fract(52.98 * fract(dot(gl_FragCoord.xy, vec2(.0671, .00584)))) > uDeck) discard; }`;
  function programm(a, b) {
    const p = gl.createProgram();
    for (const [art, text] of [[gl.VERTEX_SHADER, a], [gl.FRAGMENT_SHADER, b]]) { const s = gl.createShader(art); gl.shaderSource(s, text); gl.compileShader(s); gl.attachShader(p, s); }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) { console.warn(gl.getProgramInfoLog(p), gl.getAttachedShaders(p).map((s) => gl.getShaderInfoLog(s))); return null; }
    const u = {}; for (let i = 0, z = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i < z; i++) { const name = gl.getActiveUniform(p, i).name; u[name.replace("[0]", "")] = gl.getUniformLocation(p, name); }
    return { p, u };
  }
  const haupt = programm(VS, FS), tief = programm(VS2, FS2);
  if (!haupt || !tief) return ohne3d();

  const tiefe = gl.createTexture(), puffer = gl.createFramebuffer();
  gl.bindTexture(gl.TEXTURE_2D, tiefe);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.DEPTH_COMPONENT24, KANTE, KANTE, 0, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT, null);
  for (const [k, w] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE], [gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL]]) gl.texParameteri(gl.TEXTURE_2D, k, w);
  gl.bindFramebuffer(gl.FRAMEBUFFER, puffer);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, tiefe, 0);

  // ---------- Aufdruck der Karten ----------
  function aufdruck(b, h, malen) {
    const c = document.createElement("canvas"); c.width = b; c.height = h; const g = c.getContext("2d"); g.textBaseline = "alphabetic"; malen(g);
    const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c); gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    const a = gl.getExtension("EXT_texture_filter_anisotropic"); if (a) gl.texParameteri(gl.TEXTURE_2D, a.TEXTURE_MAX_ANISOTROPY_EXT, 2);
    return t;
  }

  const F = { bahn: "#E6ECF4", rahmen: "#173456", schiene: "#6F87A3", lamelle: "#CBD6E3", schrift: "#173456", himmel: [.60, .61, .63], grund: [.58, .595, .62], schatten: [.05, .12, .22] };
  // Maße. Die Unterkante des Tors hängt knapp über Stufe 1, die Messlatte am Pfosten teilt die Höhe in drei Stufen.
  const B = 2.2, HOCH = { 1: .62, 3: 1.52 }, SPALT = .7, STURZ = 1.74, BALKEN = .62, HUB = .98, LAMELLE = .17, HALB = 2.36, BREIT = HALB * 2 + .5;
  const form = { 1: platte(B, HOCH[1], .14, .09, .02), 3: platte(B, HOCH[3], .14, .09, .02), lamelle: platte(HALB * 2 - .2, LAMELLE - .012, .07, .02, .018), leiste: platte(HALB * 2 - .2, .11, .15, .03, .02), pfosten: platte(.34, STURZ + .1, .36, .03, .02), schiene: platte(.07, STURZ, .2, .01, .008), sockel: platte(.44, .13, .6, .04, .025), sturz: platte(BREIT, BALKEN, .5, .06, .025), latte: platte(.25, 1.62, .03, .03, .008), bahn: platte(HALB * 2 + .75, 26, .16, .05, .03), grund: platte(8, 13, .02, .1, .001) };
  const bild = {};
  function druckeKarten() {
    const s = `"Inter Tight", "Inter", -apple-system, "Segoe UI", sans-serif`;
    // Man schaut leicht von oben auf die Karten. STRECK gleicht das aus, damit die Schrift nicht breit gezogen wirkt.
    const STRECK = 1.09;
    const karte = (nr, farbe, zeilen, durch) => aufdruck(1000, Math.round(1000 * HOCH[nr] / B), (g) => {
      g.scale(1, STRECK); g.fillStyle = farbe; g.font = `600 108px ${s}`; g.fillText(`Stufe ${nr}`, 54, 122);
      let y = g.canvas.height / STRECK - 44; // von unten nach oben
      for (const [text, schnitt, gross] of zeilen) { g.font = `${schnitt} ${gross}px ${s}`; g.fillText(text, 54, y); y -= gross * 1.08; }
      if (!durch) return;
      g.strokeStyle = "#2C7A46"; g.lineWidth = 24; g.lineCap = g.lineJoin = "round"; g.beginPath(); g.moveTo(808, 92); g.lineTo(850, 134); g.lineTo(938, 40); g.stroke();
    });
    const budget = [["80 → 140 EUR", 600, 138], ["Tagesbudget", 400, 112]];
    bild[1] = karte(1, F.schrift, [["Defekter Link", 400, 102]]); bild[3] = karte(3, "#FFFFFF", budget); bild.durch = karte(3, F.schrift, budget, true);
    bild.sturz = aufdruck(2048, Math.round(2048 * BALKEN / BREIT), (g) => { g.fillStyle = "#FFFFFF"; g.textAlign = "center"; g.font = `600 156px ${s}`; g.fillText("Ab Stufe 2 nur mit Freigabe", 1024, 176); });
    bild.latte = aufdruck(160, 1037, (g) => {
      const y = (hoch) => 1037 - (hoch - .06) * 640; g.fillStyle = F.schrift; g.textAlign = "center"; g.font = `600 132px ${s}`;
      [["1", .38], ["2", .93], ["3", 1.40]].forEach(([z, m]) => g.fillText(z, 80, y(m) + 47));
      [SPALT, 1.16].forEach((m) => g.fillRect(0, y(m) - 5, 160, 10));
    });
  }

  // ---------- Ablauf ----------
  const FARBE = { 1: ["#FFFFFF", "#B9C6D6"], 3: ["#1B3C63", "#2C5080"], durch: ["#D5DEE8", F.schiene] };
  const VORN = 5.4, START = 2, HALT = .23, AN = 1.5;
  const k = { nr: 1, x: 0, z: START, dreh: 0, deck: 1, durch: false }; // die eine Karte
  let torHub = 0, art = "vorspann", t = 0;
  // Anfahren und am Tor sanft aufsetzen: kurz berühren, ein kleines Stück zurückfedern
  const anfahrt = (t) => { const w = t - AN; return HALT + (VORN - HALT) * (1 - sanft(t / AN)) + (w > 0 ? .09 * Math.sin(Math.min(w * 9, Math.PI)) * Math.exp(-w * 3) : 0); };
  // Das Tor ist schwer: es läuft langsam an, fällt zügig zu und setzt mit einem kleinen Nachgeben auf
  const heben = (t) => sanft(t / .75), senken = (t) => { t = klemme(t, 0, 1.4); return t < .55 ? 1 - Math.pow(t / .55, 2.2) : .035 * Math.sin((t - .55) * 11) ** 2 * Math.exp(-(t - .55) * 7); };

  const fern = (z) => klemme((z + 4) / .9, 0, 1); // blendet aus, solange der Balken die Karte noch verdeckt
  function beginne(neu) {
    art = neu; t = 0; torHub = 0;
    if (neu === "vorspann") Object.assign(k, { nr: 1, x: 0, z: START, dreh: 0, deck: 1, durch: false });
    if (neu === "kommt" || neu === "replay") Object.assign(k, { nr: 3, x: 0, z: VORN, dreh: 0, deck: 1, durch: neu === "replay" });
  }
  // Rückt alles um dt Sekunden vor. true heißt: die Szene ruht.
  function schritt(dt) {
    t += dt;
    if (art === "vorspann") {
      const w = klemme((t - .5) / 2.1, 0, 1); k.z = START - 6.1 * w * w * (1.6 - .6 * w); k.deck = fern(k.z);
      if (w === 1) { beginne("kommt"); zeige("wartet"); } return false;
    }
    if (art === "kommt" || art === "replay") {
      k.z = anfahrt(t); if (t < AN + .4) return false;
      if (art === "kommt") { art = "wartet"; zeige("wartet", ["ja", "nein"]); } else { art = "ruhe"; zeige("replay", ["neu"]); }
    }
    if (art === "frei") {
      const f = t - .15, w = klemme((f - .45) / 1.9, 0, 1); torHub = HUB * (f < 1.75 ? heben(f) : senken(f - 1.75)); k.z = HALT - 9 * w * w * (1.6 - .6 * w); k.deck = fern(k.z);
      if (f < 2.6) return false; art = "ruhe"; torHub = 0; zeige("frei", ["replay"]);
    }
    if (art === "nein") { // zurücksetzen, abdrehen, zur Seite weg
      const w = klemme(t / 1.5, 0, 1); k.z = HALT + .9 * sanft(w * 1.6); k.dreh = -.9 * sanft((w - .1) * 1.5); k.x = -4.2 * w * w * w; k.deck = 1 - sanft((w - .6) / .4);
      if (w < 1) return false; art = "ruhe"; zeige("nein", ["neu"]);
    }
    return true;
  }

  // ---------- Bedienung: ein Satz und höchstens zwei Knöpfe ----------
  const satzfeld = wurzel.querySelector(".tor-stand"), wahlfeld = wurzel.querySelector(".tor-wahl"), staende = [...satzfeld.children], knoepfe = [...wahlfeld.children];
  function zeige(satz, wahl = []) {
    const innen = document.activeElement === satzfeld || wahlfeld.contains(document.activeElement);
    staende.forEach((e) => { e.hidden = e.dataset.stand !== satz; }); knoepfe.forEach((e) => { e.hidden = !wahl.includes(e.dataset.tor); });
    // Wer mit der Tastatur bedient, behält den Fokus: solange die Karte fährt auf dem Satz, danach auf dem nächsten Knopf
    if (innen) (knoepfe.find((e) => !e.hidden) || satzfeld).focus({ preventScroll: true });
  }
  // Bei reduzierter Bewegung springt die Szene sofort ins Ergebnis
  function los(neu) { beginne(neu); if (ruhig.matches) { for (let i = 0; i < 400 && !schritt(.05); i++); zeichne(voll()); } else weiter(); }
  const vonVorn = () => { if (ruhig.matches) return los("kommt"); zeige("eins"); los("vorspann"); };
  wahlfeld.addEventListener("click", (e) => {
    const f = e.target.closest("[data-tor]"); if (!f || !fertig) return; const was = f.dataset.tor;
    if (was === "neu") vonVorn(); else if (was === "replay") { zeige("frei"); los("replay"); } else { const n = was === "ja" ? "frei" : "nein"; zeige(n); los(n); }
  });
  // Ein Tipp in die Szene gibt nie frei. Er zeigt nur kurz auf die Knöpfe.
  leinwand.addEventListener("click", () => { wahlfeld.classList.remove("hin"); void wahlfeld.offsetWidth; wahlfeld.classList.add("hin"); });

  // ---------- Zeichnen ----------
  const licht = eins([-.55, 1, .72]);
  const L = mal(parallel(4.6, 4.6, 1, 24), blick([licht[0] * 12, licht[1] * 12, licht[2] * 12 + 1], [0, 0, 1]));
  function kamera(seite) {
    const zu = [0, 1.0, .6], az = -.07, ho = .4;
    const r = [Math.sin(az) * Math.cos(ho), Math.sin(ho), Math.cos(az) * Math.cos(ho)];
    const f = 4.2, d = Math.max(2.8 * f / seite, 1.95 * f), auge = zu.map((v, i) => v + r[i] * d);
    return { auge, vp: mal(perspektive(f, seite, 1, 60), blick(auge, zu)) };
  }
  // teiler: Bildpunkte je CSS-Punkt. In Ruhe die volle Dichte des Geräts bis 3.
  function zeichne(teiler) {
    const w = Math.round(leinwand.clientWidth * teiler), hh = Math.round(leinwand.clientHeight * teiler);
    if (!w || !hh) return;
    if (leinwand.width !== w || leinwand.height !== hh) { leinwand.width = w; leinwand.height = hh; }
    const dinge = [{ f: form.bahn, m: new Float32Array([1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, -.08, 9, 1]), c: F.bahn }];
    for (const x of [-HALB, HALB]) dinge.push({ f: form.pfosten, m: lage(x, 0, 0), c: F.rahmen }, { f: form.sockel, m: lage(x, 0, 0), c: F.rahmen, nah: [x, 0, .21, .29] }, { f: form.schiene, m: lage(x - Math.sign(x) * .19, 0, 0), c: F.schiene });
    dinge.push({ f: form.sturz, m: lage(0, STURZ, 0), c: F.rahmen, kante: F.rahmen, bild: bild.sturz }, { f: form.latte, m: lage(HALB, .06, .195), c: "#FFFFFF", bild: bild.latte });
    const unten = SPALT + torHub;
    dinge.push({ f: form.leiste, m: lage(0, unten, 0), c: F.rahmen });
    for (let y = unten + .115; y < STURZ + .1; y += LAMELLE) dinge.push({ f: form.lamelle, m: lage(0, y, 0), c: F.lamelle });
    const [c, kante] = FARBE[k.durch ? "durch" : k.nr];
    if (k.deck > 0) dinge.push({ f: form[k.nr], m: lage(k.x, 0, k.z, 0, k.dreh), c, kante, bild: bild[k.durch ? "durch" : k.nr], nah: k.dreh ? null : [k.x, k.z, B / 2, .07], deck: k.deck });
    const nah = new Float32Array(32); dinge.filter((d) => d.nah).forEach((d, i) => nah.set(d.nah, i * 4));

    gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE); gl.disable(gl.BLEND);
    gl.bindFramebuffer(gl.FRAMEBUFFER, puffer); gl.viewport(0, 0, KANTE, KANTE); gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.useProgram(tief.p); gl.uniformMatrix4fv(tief.u.uL, false, L);
    for (const d of dinge) { gl.uniform1f(tief.u.uDeck, d.deck ?? 1); gl.uniformMatrix4fv(tief.u.uM, false, d.m); gl.bindVertexArray(d.f.vao); gl.drawElements(gl.TRIANGLES, d.f.anzahl, gl.UNSIGNED_SHORT, 0); }

    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, w, hh); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    const kam = kamera(w / hh), u = haupt.u; gl.useProgram(haupt.p);
    gl.uniformMatrix4fv(u.uVP, false, kam.vp); gl.uniformMatrix4fv(u.uL, false, L); gl.uniform3fv(u.uAuge, kam.auge); gl.uniform3fv(u.uLicht, licht);
    gl.uniform3fv(u.uHimmel, F.himmel); gl.uniform3fv(u.uGrund, F.grund); gl.uniform3fv(u.uSchatten, F.schatten); gl.uniform4fv(u.uNah, nah); gl.uniform3f(u.uRand, w, .02, hh * .06);
    gl.uniform1i(u.uBild, 0); gl.uniform1i(u.uTiefe, 1); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, tiefe); gl.activeTexture(gl.TEXTURE0);
    const setze = (d, art) => { gl.bindTexture(gl.TEXTURE_2D, d.bild || bild[1]); gl.uniform1f(u.uArt, art); gl.uniform1f(u.uDeck, d.deck ?? 1); gl.uniform3fv(u.uFarbe, linear(d.c)); gl.uniform3fv(u.uKante, linear(d.kante || d.c)); gl.uniform2fv(u.uMass, d.f.mass); gl.uniformMatrix4fv(u.uM, false, d.m); gl.bindVertexArray(d.f.vao); gl.drawElements(gl.TRIANGLES, d.f.anzahl, gl.UNSIGNED_SHORT, 0); };
    // Von vorn nach hinten: verdeckte Punkte kosten dann nichts. Der Boden zeigt nur Schatten und kommt zuletzt.
    for (let i = dinge.length - 1; i >= 0; i--) { const d = dinge[i]; if ((d.deck ?? 1) === 1) setze(d, d.bild ? 1 : 0); }
    setze({ f: form.grund, m: new Float32Array([1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, -.17, 4.5, 1]), c: "#FFFFFF" }, 2);
    for (const d of dinge) if (d.deck && d.deck < 1) setze(d, 1);
  }

  // ---------- Takt: läuft nur, solange sich etwas bewegt und die Szene zu sehen ist ----------
  let laeuft = 0, vorher = 0, sichtbar = false, fertig = false, sparsam = false; const letzte = [];
  const voll = () => Math.min(devicePixelRatio || 1, 3);
  function takt(jetzt) {
    laeuft = 0; if (!fertig || !sichtbar || document.hidden) return;
    const dauer = Math.max(jetzt - vorher, 0), dt = Math.min(dauer / 1000, .1); vorher = jetzt;
    // 30 gleichmäßige Bilder reichen, so zeichnet ein Handy im Stromsparmodus. Erst wenn zwölf Bilder im Schnitt länger
    // als 42 ms brauchen, geht es einmal herunter, am Handy auf Dichte 2 und nie darunter, und in der Bewegung nicht zurück.
    if (!sparsam && dauer && letzte.push(dauer) > 12) { letzte.shift(); if (letzte.reduce((a, c) => a + c) / 12 > 42) sparsam = true; }
    const ruht = schritt(dt);
    zeichne(ruht || !sparsam ? voll() : Math.min(voll(), leinwand.clientWidth < 480 ? 2 : 1.25));
    if (ruht) letzte.length = 0; else laeuft = requestAnimationFrame(takt);
  }
  function weiter() { if (!laeuft && fertig) { vorher = performance.now(); laeuft = requestAnimationFrame(takt); } }

  leinwand.addEventListener("webglcontextlost", (e) => { e.preventDefault(); fertig = false; ohne3d(); });
  document.addEventListener("visibilitychange", weiter);
  new ResizeObserver(() => { if (fertig) zeichne(voll()); }).observe(leinwand);
  new IntersectionObserver((e) => { sichtbar = e[e.length - 1].isIntersecting; if (sichtbar) weiter(); }, { threshold: .6 }).observe(leinwand);

  // Erst die Schrift, dann der Aufdruck. Lädt sie nicht, nimmt der Aufdruck die Schrift des Geräts.
  const schrift = document.fonts ? Promise.race([Promise.all(["400 84px 'Inter Tight'", "600 84px 'Inter Tight'"].map((f) => document.fonts.load(f, "80 EUR → 140"))), new Promise((r) => setTimeout(r, 1200))]) : Promise.resolve();
  schrift.catch(() => {}).then(() => {
    druckeKarten(); fertig = true;
    if (ruhig.matches) los("kommt"); else { zeichne(voll()); weiter(); }
  });
})();
