const {test}=require('node:test'), assert=require('node:assert/strict'),fs=require('node:fs');
const read=p=>fs.readFileSync(p,'utf8');
test('boutique replaces the old hearth after the hero and on product pages',()=>{
 for(const t of ['index','productos']){
 const s=read('backend/ventas/templates/ventas/'+t+'.html');
 assert.match(s,/data-boutique/);assert.doesNotMatch(s,/<body[^>]+data-store-hearth/);
 }
 for(let i=1;i<=5;i++)for(const size of [768,1440])assert.ok(fs.statSync('src/boutique/'+i+'-'+size+'.webp').size<270000);
});
test('search discovery survives React mount and points to the full catalogue',()=>{
 assert.match(read('backend/ventas/templates/ventas/parciales/_buscar.html'),/search-discovery/);
 assert.match(read('src/components/Lupa/montar-tienda.tsx'),/search-discovery/);
});
