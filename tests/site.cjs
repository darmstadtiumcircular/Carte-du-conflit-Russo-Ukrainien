// Exécute le script réellement publié avec un DOM et une carte simulés.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const html = fs.readFileSync('index.html', 'utf8');
const script = html.split('<script>').at(-1).split('</script>')[0];
new vm.Script(script);
const eventsJSON = JSON.parse(fs.readFileSync('data/events.json')).events;
const noop = () => {};
const layer = new Proxy({}, {get: (_, key) => key === 'style' ? {} :
  key === 'attributionControl' || key === 'control' ? layer : () => layer});
for (const innerWidth of [390, 1440]) {
  const elements = {};
  const element = id => elements[id] ||= {style:{}, dataset:{}, classList:layer, add:noop,
    addEventListener:noop, querySelectorAll:()=>[], value:'', checked:false};
  const context = vm.createContext({innerWidth, URL, L:layer, addEventListener:noop,
    fetch:async()=>({ok:false}), Option:function(){}, matchMedia:()=>({}),
    document:{getElementById:element,querySelector:element},
    getComputedStyle:()=>({getPropertyValue:()=>''})});
  const run = code => vm.runInContext(code,context);
  run(script);
  assert.equal(run('JSON.stringify(D.events)'), JSON.stringify(eventsJSON));
  assert.equal(run('D.events.filter(e => checkEvent(e).err).length'),0);
  assert.equal(run('okDate("2026-02-31")'),false);
  assert.equal(run('!!checkEvent({...events[0],lat:"12abc"}).err'),true);
  assert.equal(run('isDup({...events[0],id:"test",place:"Autre ville"})'),false);
  assert.equal(run('isDup({...events[0],id:"test"})'),true);
  assert.equal(element('deltaWrap').style.display,'none');
  assert.equal(element('method').hidden,false);
  run('slider.value=snaps.findIndex(s=>s.date==="2024-07-08"); draw()');
  assert(run('[...markers.keys()].every(id=>events.find(e=>e.id===id).date<="2024-07-08")'));
  const position = Number(element('spark').innerHTML.match(/x1="([^"]+)"/)[1]);
  assert(Math.abs(position-run('300*(Date.parse("2024-07-08")-Date.parse(series[0].date))/(Date.parse(series.at(-1).date)-Date.parse(series[0].date))'))<0.01);
  run('cmpSel.value=+slider.value+1; draw()');
  assert.equal(element('method').hidden,true);
  assert.equal(element('deltaWrap').style.display,'');
  element('aN').value = '10';
  element('aFocus').value = 'Diplomatie';
  const direct = run('buildPrompt()');
  assert(direct.includes('darmstadtiumcircular/Carte-du-conflit-Russo-Ukrainien'));
  assert(direct.includes('data/events.json') && direct.includes('Diplomatie'));
  assert(direct.includes(element('aFrom').value) && direct.includes(element('aTo').value));
  assert(!direct.includes('Réponds uniquement par un tableau JSON'));
  assert(run('buildPrompt(true)').includes('Réponds uniquement par un tableau JSON'));
  element('aN').value = '31';
  assert.equal(run('buildPrompt()'), '');
  element('aN').value = '10';
  element('aFrom').value = '2099-12-31';
  assert.equal(run('buildPrompt()'), '');
}
