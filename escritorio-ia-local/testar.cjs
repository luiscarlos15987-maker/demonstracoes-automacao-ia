/* Minimal DOM harness; not a browser, CSS/layout or keyboard certification. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const read = f => fs.readFileSync(path.join(__dirname, f), 'utf8');
const html = read('Escritorio-IA.html');
const script = html.match(/<script>([\s\S]+?)<\/script>/)[1];
class FakeElement {
  constructor(tag) { this.tagName = tag; this.dataset = {}; this.children = []; this.attributes = {}; }
  setAttribute(a, b) { this.attributes[a] = b; }
  append(...children) { this.children.push(...children); }
  replaceChildren() { this.children = []; }
  focus() { focused = this; }
  querySelector(selector) {
    const id = selector.match(/data-agent="([^"]+)"/)?.[1];
    return this.children.flatMap(r => r.children).find(n => n.dataset.agent === id);
  }
}
const ids = Object.fromEntries([...html.matchAll(/id="([\w-]+)"/g)].map(m => [m[1], new FakeElement(m[1])]));
let focused;
ids.filter.value = 'todos';
const sandbox = vm.createContext({document:{getElementById:key=>ids[key],createElement:tag=>new FakeElement(tag)}});
const run = str => vm.runInContext(str,sandbox);
const fixture = JSON.parse(read('exemplo.json'));
const field = (name, value) => { ids[name].value = value; ids[name].onchange?.(); };
const press = name => ids[name].onclick();
const desk = id => ids.rooms.querySelector('[data-agent="'+id+'"]');
const importAs = (data,size=100) => {
  sandbox.file = {size,text: async()=>JSON.stringify(data)};
  return run('importFile(file)');
};
async function test() {
  run(script);
  assert.equal(ids.count.textContent,'8 de 8 mesas');
  assert.equal(ids.mode.textContent,'Demonstração');
  assert.equal(ids['desk-title'].textContent,'Nina');
  desk('lara').onclick();
  assert.equal(ids['desk-title'].textContent,'Lara');
  assert.equal(desk('lara').attributes['aria-pressed'],'true');
  assert.equal(focused,desk('lara'));
  field('filter','bloqueado');
  assert.equal(ids.count.textContent,'1 de 8 mesas');
  assert.equal(ids['desk-title'].textContent,'Rui');
  field('new-status','inativo');
  let prevented = false;
  ids['status-form'].onsubmit({preventDefault:()=>{prevented=true;}});
  assert(prevented);
  assert.equal(ids.mode.textContent,'Anotação manual');
  assert.equal(ids.count.textContent,'0 de 8 mesas');
  assert.equal(focused,ids.filter);
  await importAs(fixture);
  assert.equal(ids.count.textContent,'2 de 2 mesas');
  assert.equal(ids.mode.textContent,'Importado');
  assert.equal(ids.reference.textContent,'Data do arquivo: 10/12/2026');
  assert.equal(ids['desk-title'].textContent,'Nina');
  for(const bad of [
    {versao:1,data:'2026-02-30',agentes:fixture.agentes},
    {...fixture,agentes:Array(2).fill(fixture.agentes[0])},
    {...fixture,agentes:[{...fixture.agentes[0],status:'ao-vivo'}]},
    {...fixture,agentes:[{...fixture.agentes[0],id:'" inv'}]},
  ]) {
    await importAs(bad);
    assert.match(ids.feedback.textContent,/não carregado/);
    assert.equal(ids.count.textContent,'2 de 2 mesas');
  }
  await importAs(fixture,65537);
  assert.match(ids.feedback.textContent,/não carregado/);
  const htmlLike = '<img src=x onerror=alert(1)>';
  await importAs({...fixture,agentes:[{...fixture.agentes[0],nome:htmlLike}]});
  assert.equal(ids['desk-title'].textContent,htmlLike);
  assert.equal(ids['desk-title'].children.length,0);
  press('reset');
  assert.equal(ids.count.textContent,'8 de 8 mesas');
  assert.equal(ids.mode.textContent,'Demonstração');
  let finish;
  sandbox.file = {size:100,text:()=>new Promise(done=>{finish=done;})};
  const inFlight = run('importFile(file)');
  press('reset');
  finish(JSON.stringify(fixture));
  await inFlight;
  assert.equal(ids.mode.textContent,'Demonstração');
  assert.match(html,/connect-src 'none'/);
  assert.doesNotMatch(html,/<(?:script|img)\s[^>]*src=|<link\s|fetch\(|XMLHttpRequest/);
  console.log('OK: abertura, seleção e foco, filtros, anotação e estado vazio, JSON válido/inválido, tamanho, texto literal, reset, corrida e verificação estática de rede.');
}
test().catch(error=>{console.error(error);process.exitCode=1;});
