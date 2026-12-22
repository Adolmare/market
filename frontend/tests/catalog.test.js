import test from 'node:test'
import assert from 'node:assert/strict'
import {profileFor,sectionFor,groupCatalog,packCatalog,contactOnly,requestText} from '../src/catalog.js'
import profiles from '../src/catalog.json' with {type:'json'}
import {filterCatalog} from '../src/shopping.js'

test('12 profiles and 49 distinct sections',()=>{
  assert.equal(Object.keys(profiles).length,12)
  const keys=Object.values(profiles).flatMap(x=>x.sections.map(s=>s.key))
  assert.equal(new Set(keys).size,49)
  for(const key of keys)assert.equal(sectionFor({catalog:{section:key}}).key,key)
})
test('Legacy items keep their own group and are never auto-classified',()=>{
  const p={name:'Consulta',family:'Mascotas',variant:'M'}
  assert.equal(contactOnly(p),false)
  assert.equal(groupCatalog([p],profileFor('Veterinarias'))[0].key,'other')
  assert.deepEqual(profileFor('Otra').sections,[])
})
test('Merchant form keeps family, variant and section distinct',()=>{
  const d=new FormData()
  d.set('sectionKey','veterinarias.1');d.set('detail:Mascota',' Gato ');d.set('family','Collares');d.set('variant','Azul')
  const p=Object.fromEntries(packCatalog(d))
  assert.equal(p.family,'Collares');assert.equal(p.variant,'Azul')
  assert.deepEqual(JSON.parse(p.catalog),{section:'veterinarias.1',details:{Mascota:'Gato'}})
})
test('Search finds specific attributes and categories',()=>{
  const p={name:'Collar',catalog:{section:'veterinarias.1',details:{Mascota:'Gato'}}}
  for(const term of ['accesorios','gato'])assert.equal(filterCatalog([p],term).length,1)
})
test('Requests identify the offering and the requested time',()=>{
  const p={name:'Consulta general',catalog:{section:'veterinarias.4'}}
  assert.equal(contactOnly(p),true)
  assert.equal(requestText(p,{subject:'Gato',date:'2027-01-18',time:'12:30'}),'Solicitar cita · Consulta general\nGato\nFecha preferida: 2027-01-18\nHora preferida: 12:30')
})
import {facetsFor} from '../src/catalog.js'
test('Only varying attributes appear as filters and sizes use numeric order',()=>{
  const list=['10','8','10'].map(size=>({catalog:{details:{Talla:size,Color:'Azul'}}}))
  assert.deepEqual(facetsFor(list),[['Talla',['8','10']]])
})
