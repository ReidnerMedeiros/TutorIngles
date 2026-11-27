"use strict";

// ---------------------------------------------------------------- elementos
const $ = (id) => document.getElementById(id);
const video = $("video"), photo = $("photo"), overlay = $("overlay"), stage = $("stage");
const hint = $("hint");
const ctx = overlay.getContext("2d");
const grab = document.createElement("canvas");

// ---------------------------------------------------------------- estado
const STABLE_FRAMES = 3;      // quadros seguidos com a mesma palavra para disparar a aula
const GONE_FRAMES = 4;        // quadros sem nada para liberar a proxima palavra
const LOOP_MS = 450;
let busy = false;
let streak = 0, candidate = null, gone = 0;
let currentWord = null, lastSentence = null, lastLesson = null;
let uploadMode = false;
let voice = null;
let voiceOnline = false;
let serverStatus = null;
let stream = null;
let facing = /Android|iPhone|iPad/i.test(navigator.userAgent) ? "environment" : "user";

// ---------------------------------------------------------------- voz (somente vozes locais)
function pickVoice() {
  // Prefere voz local (funciona sem internet). Se nao houver, usa uma online e avisa na tela.
  const en = speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().replace("_", "-").startsWith("en"));
  const local = en.filter((v) => v.localService);
  const pool = local.length ? local : en;
  voiceOnline = !local.length && en.length > 0;
  voice = pool.find((v) => v.lang.toLowerCase().replace("_", "-") === "en-us") || pool[0] || null;
  renderStatusExtra();
}
if ("speechSynthesis" in window) {
  speechSynthesis.onvoiceschanged = pickVoice;
  pickVoice();
}

function speak(lesson) {
  if (!voice || !lesson) return;
  speechSynthesis.cancel();
  const w = new SpeechSynthesisUtterance(lesson.word);
  w.voice = voice; w.lang = voice.lang; w.rate = 0.7;
  const s = new SpeechSynthesisUtterance(lesson.sentence);
  s.voice = voice; s.lang = voice.lang; s.rate = 0.9;
  speechSynthesis.speak(w);
  speechSynthesis.speak(s);
}

// ---------------------------------------------------------------- status
function renderStatusExtra() {
  const el = $("status");
  if (!serverStatus) { el.textContent = ""; return; }
  const s = serverStatus;
  const line = (ok, text) => `<div class="${ok ? "good" : "bad"}">${text}</div>`;
  el.innerHTML =
    line(s.detector_ok, s.detector_ok ? `Detector carregado (${s.palavras} palavras)` : `Detector: ${s.detector_msg}`) +
    line(s.slm_ok, s.slm_ok ? `SLM pronto (${s.slm_model})` : `SLM: ${s.slm_msg}. As frases usarão o modelo de reserva.`) +
    line(!!voice && !voiceOnline, !voice ? "Sem voz em inglês: o som está desligado." : voiceOnline ? `Voz ${voice.name} precisa de internet` : `Voz local: ${voice.name}`);
}
async function loadStatus() {
  try {
    serverStatus = await (await fetch("/api/status")).json();
  } catch (e) {
    serverStatus = { detector_ok: false, detector_msg: "servidor não respondeu", slm_ok: false, slm_msg: "-", palavras: 0 };
  }
  renderStatusExtra();
}

// ---------------------------------------------------------------- camera
async function startCamera() {
  if (!window.isSecureContext || !navigator.mediaDevices) {
    hint.textContent = "Câmera ao vivo indisponível aqui (precisa de HTTPS ou localhost). Use Tirar foto.";
    return false;
  }
  hint.textContent = "Pedindo acesso à câmera... aceite a janela do Chrome";
  if (stream) stream.getTracks().forEach((t) => t.stop());
  const tries = [
    { video: { facingMode: { ideal: facing }, width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false },
    { video: true, audio: false },   // sem exigencias, para cameras USB que recusam as medidas acima
  ];
  let lastErr = null;
  for (const constraints of tries) {
    try {
      stream = await navigator.mediaDevices.getUserMedia(constraints);
      video.srcObject = stream;
      await video.play();
      fitStage(video.videoWidth, video.videoHeight);
      hint.textContent = "Mostre um objeto";
      $("camBtn").hidden = true;
      return true;
    } catch (e) {
      lastErr = e;
      if (e && (e.name === "NotAllowedError" || e.name === "SecurityError")) break;
    }
  }
  let n = "?";
  try { n = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput").length; } catch (e) { /* ignora */ }
  const why = {
    NotAllowedError: "o Chrome ou o Windows bloqueou a câmera (veja as permissões do site e a privacidade do Windows)",
    NotFoundError: "nenhuma câmera encontrada",
    NotReadableError: "outro programa está usando a câmera",
    OverconstrainedError: "a câmera não aceita as medidas pedidas",
  }[lastErr && lastErr.name] || "erro desconhecido";
  hint.textContent = `Câmera: ${lastErr ? lastErr.name : "erro"}, ${why}. Câmeras vistas: ${n}. Toque em Ligar câmera para tentar de novo.`;
  $("camBtn").hidden = false;
  return false;
}
$("camBtn").onclick = () => startCamera();
video.addEventListener("loadedmetadata", () => fitStage(video.videoWidth, video.videoHeight));
$("flipBtn").onclick = () => {
  facing = facing === "user" ? "environment" : "user";
  startCamera();
};
function fitStage(w, h) {
  if (!w || !h) return;
  stage.style.aspectRatio = `${w} / ${h}`;
  overlay.width = w; overlay.height = h;
}

// ---------------------------------------------------------------- deteccao
function drawBoxes(dets, w, h) {
  ctx.clearRect(0, 0, overlay.width, overlay.height);
  dets.forEach((d, i) => {
    const [x1, y1, x2, y2] = d.box;
    const X = x1 * overlay.width, Y = y1 * overlay.height, W = (x2 - x1) * overlay.width, H = (y2 - y1) * overlay.height;
    ctx.lineWidth = Math.max(3, overlay.width / 300);
    ctx.strokeStyle = i === 0 ? "#2ecc71" : "#f1c40f";
    ctx.strokeRect(X, Y, W, H);
    const label = `${d.word} ${Math.round(d.conf * 100)}%`;
    const fs = Math.max(16, overlay.width / 45);
    ctx.font = `600 ${fs}px sans-serif`;
    const tw = ctx.measureText(label).width + 12;
    ctx.fillStyle = ctx.strokeStyle;
    ctx.fillRect(X, Math.max(0, Y - fs - 8), tw, fs + 8);
    ctx.fillStyle = "#111";
    ctx.fillText(label, X + 6, Math.max(fs, Y - 8));
  });
}

function frameBlob(source, sw, sh) {
  const scale = Math.min(1, 640 / sw);
  grab.width = Math.round(sw * scale); grab.height = Math.round(sh * scale);
  grab.getContext("2d").drawImage(source, 0, 0, grab.width, grab.height);
  return new Promise((res) => grab.toBlob(res, "image/jpeg", 0.85));
}

async function detectBlob(blob) {
  const r = await fetch("/api/detect", { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: blob });
  if (!r.ok) throw new Error((await r.json()).detail || r.status);
  return r.json();
}

async function loop() {
  if (busy || uploadMode || !video.videoWidth) return;
  busy = true;
  try {
    const blob = await frameBlob(video, video.videoWidth, video.videoHeight);
    const out = await detectBlob(blob);
    drawBoxes(out.detections);
    const top = out.detections[0];
    if (!top) {
      candidate = null; streak = 0;
      if (++gone >= GONE_FRAMES) currentWord = null;
      hint.textContent = "Mostre um objeto";
    } else {
      gone = 0;
      hint.textContent = `${top.word} (${Math.round(top.conf * 100)}%)`;
      if (top.word === candidate) streak++; else { candidate = top.word; streak = 1; }
      if (streak >= STABLE_FRAMES && candidate !== currentWord) await requestLesson(candidate, false);
    }
  } catch (e) {
    hint.textContent = "Erro na detecção: " + e.message;
  } finally {
    busy = false;
  }
}

// ---------------------------------------------------------------- aula
async function requestLesson(word, again) {
  currentWord = word;
  const body = { word, level: $("level").value, previous: again ? lastSentence : null };
  const r = await fetch("/api/lesson", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) return;
  const lesson = await r.json();
  showLesson(lesson);
  speak(lesson);
}

function showLesson(l) {
  lastLesson = l; lastSentence = l.sentence;
  $("card").classList.remove("empty");
  $("word").textContent = l.word;
  $("pt").textContent = l.pt;
  $("sentence").textContent = l.sentence;
  showTranslation(l);
  $("meta").textContent = l.source === "slm" ? `Frase escrita pelo SLM em ${l.slm_ms} ms` : "Frase do modelo de reserva";
  $("listenBtn").disabled = false;
  $("anotherBtn").disabled = false;
}

// Traducao da frase: chega depois, para nao atrasar a frase em ingles nem a voz.
async function showTranslation(l) {
  const box = $("sentencePt");
  box.hidden = false; box.className = "sentence-pt loading"; box.textContent = "traduzindo...";
  try {
    const r = await fetch("/api/translate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ word: l.word, sentence: l.sentence }) });
    if (lastLesson !== l) return;   // chegou uma aula mais nova, ignora esta resposta
    const out = r.ok ? await r.json() : { pt: null };
    if (out.pt) { box.className = "sentence-pt"; box.textContent = out.pt; }
    else box.hidden = true;
  } catch (e) {
    if (lastLesson === l) box.hidden = true;
  }
}

$("listenBtn").onclick = () => speak(lastLesson);
$("anotherBtn").onclick = () => { if (currentWord) requestLesson(currentWord, true); };

// ---------------------------------------------------------------- pedido do visitante (SLM -> categorias -> filtro do detector)
async function applyFocus() {
  const r = await fetch("/api/focus", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: $("focus").value }) });
  const out = await r.json();
  const info = $("focusInfo");
  if (!out.categories) info.textContent = out.source === "nao_entendi" ? "Não entendi o pedido, procurando de tudo." : "Procurando de tudo.";
  else info.textContent = `Procurando só: ${out.categories.join(", ")} (via ${out.source})`;
  currentWord = null; candidate = null; streak = 0;
}
$("focusBtn").onclick = applyFocus;
$("focus").addEventListener("keydown", (e) => { if (e.key === "Enter") applyFocus(); });

// ---------------------------------------------------------------- foto enviada
async function handleFile(e) {
  const f = e.target.files[0];
  if (!f) return;
  uploadMode = true;
  photo.src = URL.createObjectURL(f);
  photo.hidden = false; video.hidden = true;
  $("backBtn").hidden = false;
  await photo.decode();
  fitStage(photo.naturalWidth, photo.naturalHeight);
  try {
    const out = await detectBlob(await frameBlob(photo, photo.naturalWidth, photo.naturalHeight));
    drawBoxes(out.detections);
    if (out.detections[0]) await requestLesson(out.detections[0].word, false);
    else hint.textContent = "Não reconheci nada nessa foto";
  } catch (err) { hint.textContent = "Erro: " + err.message; }
  e.target.value = "";
}
$("file").addEventListener("change", handleFile);
$("shot").addEventListener("change", handleFile);
$("backBtn").onclick = () => {
  uploadMode = false; photo.hidden = true; video.hidden = false; $("backBtn").hidden = true;
  fitStage(video.videoWidth, video.videoHeight); ctx.clearRect(0, 0, overlay.width, overlay.height);
  currentWord = null; candidate = null; streak = 0;
};

// ---------------------------------------------------------------- inicio
loadStatus();
startCamera();
setInterval(loop, LOOP_MS);
