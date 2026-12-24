import React,{useRef,useState,useEffect} from 'react'
import {Icon,Empty} from './visual.jsx'

const art=[
  ['restaur','hamburger','#ffead6'],['super','shopping_cart','#dff5e9'],
  ['drog','pill','#e6efff'],['panad','croissant','#fff0cf'],
  ['moda','running_shoe','#ffe4e8'],['tecno','headphone','#eee7ff'],
  ['belle','lipstick','#ffdfed'],['veter','dog_face','#f8eadc'],
  ['ferre','hammer_and_wrench','#e0eff8'],['repues','gear','#e7eeee'],
  ['servi','toolbox','#fce9d9'],['varie','wrapped_gift','#f5e3f7']
]
const index=name=>art.findIndex(([prefix])=>name?.toLowerCase().includes(prefix))
const category=name=>art[index(name)]||['','convenience_store','#fff0dc']
const icon=file=>'/icons/'+file+'.webp'

function Shop({shop:b,open}){
  const [,file,tone]=category(b.category_name)
  const [broken,setBroken]=useState('')
  const [logo,setLogo]=useState('')
  return <article className="shop" style={{'--tone':tone}}>
    <div className="shop-photo">
      {b.cover&&broken!==b.cover?<img loading="lazy" decoding="async" src={b.cover} alt="" onError={()=>setBroken(b.cover)}/>:<img className="shop-art" src={icon(file)} alt=""/>}
      {b.featured&&<span>Patrocinado</span>}
    </div>
    <div className="shop-info">
      <div className="shop-logo">{b.logo&&logo!==b.logo?<img loading="lazy" src={b.logo} alt="" onError={()=>setLogo(b.logo)}/>:b.name.slice(0,2).toUpperCase()}</div>
      <small>{b.category_name}</small>
      <h3>{b.name}</h3>
      {b.description&&<p>{b.description}</p>}
      <div className="shop-address"><Icon name="pin" size={16}/>{b.address}</div>
      <button onClick={()=>open(b)} aria-label={'Ver negocio '+b.name}>Ver negocio <Icon name="arrow-right" size={18}/></button>
    </div>
  </article>
}

export default function Discover({cats,cat,setCat,q,setQ,businesses,loading,open}){
  const rail=useRef(null)
  const results=useRef(null)
  const [edges,setEdges]=useState([true,false])
  const [sort,setSort]=useState('default')
  const sortedCats=[...cats].sort((a,b)=>(index(a.name)<0?100:index(a.name))-(index(b.name)<0?100:index(b.name)))
  const list=sort==='name'?[...businesses].sort((a,b)=>Number(!!b.featured)-Number(!!a.featured)||a.name.localeCompare(b.name,'es')):businesses
  const jump=()=>results.current.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})
  function sync(){
    const el=rail.current
    if(!el)return
    setEdges([el.scrollLeft<2,el.scrollLeft+el.clientWidth>=el.scrollWidth-2])
  }
  useEffect(()=>{
    const observer=new ResizeObserver(sync)
    observer.observe(rail.current)
    const active=rail.current.querySelector('[aria-pressed=true]')
    if(active)rail.current.scrollLeft=active.offsetLeft-rail.current.offsetLeft
    sync()
    return ()=>observer.disconnect()
  },[cats])
  function reset(){setQ('');setCat('');rail.current.scrollLeft=0}
  return <>
    <section className="welcome">
      <div className="welcome-copy">
        <span className="local"><Icon name="pin" size={16}/> Sahagún, Córdoba</span>
        <h1>Todo Sahagún,<br/><em>en un solo lugar.</em></h1>
        <p>Compra <span className="wide-copy">en tus negocios favoritos</span><span className="short-copy">local</span> y recibe tu pedido en casa.</p>
        <form role="search" onSubmit={e=>{e.preventDefault();jump()}}>
          <Icon name="search"/>
          <input aria-label="Buscar productos o negocios" placeholder="Busca un producto o negocio" value={q} onChange={e=>setQ(e.target.value)} enterKeyHint="search"/>
          {q&&<button className="clear-q" type="button" aria-label="Limpiar búsqueda" onClick={()=>setQ('')}><Icon name="x" size={18}/></button>}
          <button aria-label="Buscar"><span>Buscar</span><Icon name="arrow-right"/></button>
        </form>
      </div>
      <div className="market-art" aria-hidden="true">
        <svg viewBox="0 0 590 360" fill="none"><path d="M4 285C120 270 58 167 17 220S100 345 155 238M428 140Q581 184 541 92Q514 52 504 100Q503 141 610 75" stroke="#e88c48" strokeWidth="2.3" strokeDasharray="7 7" strokeLinecap="round"/><path d="M80 80l-19-14m38 1L92 44M68 104l-25-2M506 238l20-18m-11 37l28-6m-31 25l19 6" stroke="#ff772b" strokeWidth="6" strokeLinecap="round"/></svg>
        <img alt="" width="1050" height="700" src="/mercado.webp" srcSet="/mercado-sm.webp 540w, /mercado.webp 1050w" sizes="(max-width:650px) 205px, 540px" fetchPriority="high"/>
      </div>
    </section>
    <section className="browse">
      <div className="browse-title"><h2>Categorías</h2>
        <div className="rail-controls">{[-1,1].map((dir,i)=><button key={dir} disabled={edges[i]} aria-label={i?'Siguientes categorías':'Categorías anteriores'} onClick={()=>rail.current.scrollBy({left:dir*rail.current.clientWidth*.86,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})}><Icon name={i?'arrow-right':'arrow-left'} size={18}/></button>)}</div>
      </div>
      <div className="rail" ref={rail} onScroll={sync}>
        {[{id:'',name:'Todas'},...sortedCats].map(c=>{
          const [,file,tone]=category(c.name)
          const value=String(c.id)
          return <button key={value} aria-pressed={cat===value} onClick={()=>{setCat(cat===value?'':value);jump()}}>
            <span style={{background:tone}}>{value?<img src={icon(file)} width="66" height="66" alt=""/>:<Icon name="grid" size={34}/>}</span>{c.name}
          </button>
        })}
      </div>
    </section>
    <section className="shops" ref={results} aria-label="Negocios">
      <div className="browse-title"><h2>{q?'Resultados':cat?cats.find(c=>String(c.id)===cat)?.name:'Negocios de Sahagún'}</h2>
        <select aria-label="Ordenar negocios" value={sort} onChange={e=>setSort(e.target.value)}><option value="default">Sugeridos</option><option value="name">Nombre A–Z</option></select>
      </div>
      {(cat||q)&&<div className="filters"><span role="status">{loading?'Buscando…':list.length+' resultado'+(list.length===1?'':'s')}{q&&' para “'+q+'”'}</span><button onClick={reset}>Limpiar filtros <Icon name="x" size={16}/></button></div>}
      {loading?<div className="shops-grid" role="status" aria-label="Cargando negocios">{[1,2,3,4].map(i=><div key={i} className="skeleton-card"><div/><span/><span/></div>)}</div>:list.length?<div className="shops-grid">{list.map(b=><Shop key={b.id} shop={b} open={open}/>)}</div>:<Empty icon="search" title="No encontramos negocios" text="Prueba con otro nombre o cambia la categoría."/>}
    </section>
  </>
}
