import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as L from "../static/mobile/logic.js";

const vocab = JSON.parse(readFileSync(new URL("../static/mobile/vocab.json", import.meta.url)));
const E = Object.fromEntries(vocab.map((e) => [e.word, e]));
let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log("ok  ", name); });

await t("validate decide igual ao Python", () => {
  const cases = JSON.parse(readFileSync(new URL("./validate_cases.json", import.meta.url)));
  for (const [w, lvl, s, prev, ok, reason] of cases) {
    const [jok, jr] = L.validate(s, E[w], lvl, prev);
    assert.deepEqual([jok, jr], [ok, reason], `${w} | ${s}`);
  }
});

await t("todas as frases de reserva passam na validacao", () => {
  for (const e of vocab.filter(L.isLesson)) for (const lvl of Object.keys(L.LEVELS)) {
    for (let i = 0; i < 6; i++) {
      const s = L.fallbackSentence(e, lvl);
      const [ok, r] = L.validate(s, e, lvl);
      assert.ok(ok, `${e.word} ${lvl}: ${s} -> ${r}`);
    }
  }
});

await t("extractSentence limpa rotulo, aspas, think e linhas extras", () => {
  assert.equal(L.extractSentence('Sentence: "I eat an apple."\nWord: pear'), "I eat an apple.");
  assert.equal(L.extractSentence("<think>hmm</think>\nI see a dog."), "I see a dog.");
  assert.equal(L.extractSentence(null), "");
});

await t("generate usa o SLM quando valido e cai na reserva quando nao", async () => {
  const good = await L.generate(E.apple, "beginner", null, async () => "I eat an apple every day.");
  assert.equal(good.source, "slm");
  const bad = await L.generate(E.apple, "beginner", null, async () => "Hello there.");
  assert.equal(bad.source, "fallback");
  assert.equal(bad.attempts.length, 2);
  const boom = await L.generate(E.apple, "beginner", null, async () => { throw new Error("x"); });
  assert.equal(boom.source, "fallback");
  assert.ok(L.validate(boom.sentence, E.apple, "beginner")[0]);
});

await t("iscas cobrem a deteccao e filtro de categorias", () => {
  const d = (w, conf, box) => ({ entry: E[w], conf, box });
  const dets = [d("apple", 0.5, [0.1, 0.1, 0.3, 0.3]), d("hand", 0.7, [0.1, 0.1, 0.32, 0.3]), d("dog", 0.9, [0.5, 0.5, 0.9, 0.9])];
  assert.deepEqual(L.clean(dets, null).map((x) => x.entry.word), ["dog"]);
  assert.deepEqual(L.clean(dets, ["food"]).map((x) => x.entry.word), []);
  const dets2 = [d("apple", 0.5, [0.1, 0.1, 0.3, 0.3]), d("banana", 0.7, [0.5, 0.1, 0.7, 0.3])];
  assert.deepEqual(L.clean(dets2, ["food"]).map((x) => x.entry.word), ["banana", "apple"]);
});

await t("decodeYolo converte caixa do letterbox para a imagem original e aplica NMS", () => {
  const nc = vocab.length, N = 5, size = 640;
  const info = L.letterboxInfo(1280, 720, size); // r=0.5, 640x360, padY=140
  assert.equal(info.padY, 140);
  const data = new Float32Array((4 + nc) * N);
  const set = (i, cx, cy, w, h, cls, s) => { data[i] = cx; data[N + i] = cy; data[2 * N + i] = w; data[3 * N + i] = h; data[(4 + cls) * N + i] = s; };
  const ia = vocab.findIndex((e) => e.word === "apple");
  set(0, 320, 320, 100, 100, ia, 0.9);   // maca no centro da imagem
  set(1, 322, 322, 100, 100, ia, 0.6);   // duplicata, deve sumir no NMS
  set(2, 100, 200, 50, 50, ia, 0.1);     // abaixo do limiar
  const out = L.decodeYolo(data, nc, N, info, vocab, 0.3);
  assert.equal(out.length, 1);
  assert.equal(out[0].entry.word, "apple");
  const [x1, y1, x2, y2] = out[0].box;
  assert.ok(Math.abs(x1 - 0.421875) < 1e-6 && Math.abs(x2 - 0.578125) < 1e-6, `${x1} ${x2}`);
  assert.ok(Math.abs(y1 - (270 - 140) / 0.5 / 720) < 1e-6 && Math.abs(y2 - (370 - 140) / 0.5 / 720) < 1e-6);
});

await t("pedido do visitante por palavras-chave", () => {
  const cats = [...new Set(vocab.map((e) => e.category))].filter((c) => c !== "ignore");
  assert.deepEqual(L.interpretFocus("só frutas", cats).categories, ["food"]);
  assert.equal(L.interpretFocus("tudo", cats).categories, null);
  assert.equal(L.interpretFocus("blablabla", cats).source, "nao_entendi");
});

console.log(`\n${n} testes passaram`);
