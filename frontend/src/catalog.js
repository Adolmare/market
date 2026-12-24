import profiles from './catalog.json' with { type:'json' }

const sections = new Map(Object.values(profiles).flatMap(profile=>profile.sections.map(s=>[s.key,s])))
export const profileFor = name => Object.hasOwn(profiles,name) ? profiles[name] : {
  title:'Productos y servicios',layout:'compact',color:'#165b4c',search:'Productos o servicios',sections:[]
}
export const sectionFor = p => sections.get(p?.catalog?.section)
export const contactOnly = p => !!p?.catalog?.section && sectionFor(p)?.kind!=='product'
export const actions = {estimate:'Solicitar cotización',appointment:'Solicitar cita',consult:'Consultar disponibilidad'}
export const actionFor = p => actions[sectionFor(p)?.kind] || 'Consultar'
export const detailsFor = p => Object.entries(p?.catalog?.details||{}).filter(([,v])=>v)
export function groupCatalog(products,profile){
  const groups = new Map(profile.sections.map(s=>[s.key,{...s,count:0}]))
  for(const p of products){
    const key = sectionFor(p)?.key||'other'
    if(!groups.has(key))groups.set(key,{key,label:sectionFor(p)?.label||'Otros',count:0})
    groups.get(key).count++
  }
  return [...groups.values()].filter(g=>g.count)
}
export function packCatalog(data){
  const section=data.get('sectionKey')
  if(section===null)return data
  data.delete('sectionKey')
  const details={}
  for(const [key,value] of [...data.entries()]){
    if(key.startsWith('detail:')){
      if(value.trim())details[key.slice(7)]=value.trim()
      data.delete(key)
    }
  }
  data.set('catalog',JSON.stringify(section?{section,details}:{}))
  return data
}
export function requestText(p,{date,time,note,subject}){
  return [actionFor(p)+' · '+p.name,subject?.trim(),date&&('Fecha preferida: '+date),time&&('Hora preferida: '+time),note?.trim()].filter(Boolean).join('\n')
}

// Offer only attributes that actually distinguish items in this selection.
export function facetsFor(items){
  const facets=new Map()
  for(const item of items){
    for(const [name,value] of detailsFor(item)){
      if(!facets.has(name))facets.set(name,new Set())
      facets.get(name).add(value)
    }
  }
  return [...facets].filter(([,values])=>values.size>1&&values.size<=30)
    .map(([name,values])=>[name,[...values].sort((a,b)=>a.localeCompare(b,'es',{numeric:true}))])
}
