// Losse versie (GitHub Pages): gegevens worden in deze browser bewaard (localStorage).
// Biedt dezelfde claude.use('db'|'user'|'downloads') als binnen Claude, zodat de app ongewijzigd werkt.
(() => {
  if (window.claude && window.claude.use) return;
  const SLEUTEL = 'materieelbeheer-gegevens';
  const kopie = d => d === undefined ? undefined : JSON.parse(JSON.stringify(d));
  let store;
  const laad = () => { try { store = new Map(Object.entries(JSON.parse(localStorage.getItem(SLEUTEL) || '{}'))); } catch { store = new Map(); } };
  const bewaar = () => { try { localStorage.setItem(SLEUTEL, JSON.stringify(Object.fromEntries(store))); } catch (e) { alert('Opslaan in deze browser is niet gelukt (opslag vol of geblokkeerd).'); } };
  laad();
  if (!store.size) {
    const cat = [['handgereedschap', 'Handgereedschap', false], ['motorisch', 'Motorisch handgereedschap', false, 0, 12], ['accugereedschap', 'Accugereedschap', false, 0, 12], ['machines', 'Machines', true, 12, 6], ['aanhangers', 'Aanhangers', true, 12, 12], ['hijsmiddelen', 'Hijs- en hefmiddelen', true, 12], ['pbm', 'Persoonlijke beschermingsmiddelen', true, 12], ['verkeer', 'Verkeersmaatregelen', false]];
    cat.forEach(([id, naam, keuringPlicht, keuringInterval, onderhoudInterval]) => store.set('categorieen/' + id, {naam, keuringPlicht, ...(keuringInterval ? {keuringInterval} : {}), ...(onderhoudInterval ? {onderhoudInterval} : {})}));
    store.set('locaties/hoofdwerf', {naam: 'Hoofdwerf', type: 'werf'});
    store.set('instellingen/algemeen', {organisatie: 'Materieelbeheer', prefix: 'MB', dagen: 30});
    bewaar();
  }
  const subs = new Set();
  const melden = () => subs.forEach(f => f());
  window.addEventListener('storage', e => { if (e.key === SLEUTEL) { laad(); melden(); } });
  const snapDoc = (id, data) => ({id, exists: data !== undefined, data: () => kopie(data), metadata: {fromCache: false, hasPendingWrites: false}});
  const docRef = path => ({
    id: path.split('/').pop(), path,
    get: async () => snapDoc(path.split('/').pop(), store.get(path)),
    set: async d => { store.set(path, kopie(d)); bewaar(); setTimeout(melden); },
    update: async d => { if (!store.has(path)) throw {code: 'not_found', message: 'Document bestaat niet'}; store.set(path, {...store.get(path), ...kopie(d)}); bewaar(); setTimeout(melden); },
    delete: async () => { store.delete(path); bewaar(); setTimeout(melden); },
    onSnapshot: next => { const f = () => next(snapDoc(path.split('/').pop(), store.get(path))); subs.add(f); setTimeout(f); return () => subs.delete(f); },
  });
  const nieuwId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  const coll = path => ({
    path, doc: id => docRef(path + '/' + (id || nieuwId())),
    onSnapshot: next => {
      const diepte = path.split('/').length + 1;
      const f = () => { const docs = [...store].filter(([k]) => k.startsWith(path + '/') && k.split('/').length === diepte).map(([k, v]) => snapDoc(k.split('/').pop(), v)); next({docs, size: docs.length, empty: !docs.length, docChanges: () => [], metadata: {fromCache: false}}); };
      subs.add(f); setTimeout(f); return () => subs.delete(f);
    },
  });
  const db = {doc: docRef, collection: coll};
  const naam = () => localStorage.getItem('materieelbeheer-naam') || 'Beheerder';
  const user = {
    id: async () => 'lokaal', canEdit: async () => true, can: async () => true, isOwner: async () => true,
    profiles: async ids => Object.fromEntries(ids.map(i => [i, {name: i === 'lokaal' ? naam() : 'Gebruiker'}])),
    search: async () => [{id: 'lokaal', name: naam()}],
  };
  const downloads = {save: async ({filename, data}) => {
    const blob = data instanceof Blob ? data : new Blob([data], {type: /\.csv$/i.test(filename) ? 'text/csv;charset=utf-8' : /\.html?$/i.test(filename) ? 'text/html;charset=utf-8' : 'application/octet-stream'});
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = filename; document.body.append(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }};
  window.MB_LOKAAL = true;
  window.claude = {use: async n => ({db, user, downloads})[n] ?? null};
})();
