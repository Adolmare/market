import {profileFor,sectionFor,contactOnly,packCatalog} from './catalog.js'
import './catalog.css'
import React, {useEffect, useRef, useState} from 'react';
import {Icon, categoryIcon, Empty} from './visual.jsx';
import './business-manager.css';

const money = value => value == null ? 'Precio por consultar' : new Intl.NumberFormat('es-CO', {style:'currency', currency:'COP', maximumFractionDigits:0}).format(value);
const availabilityLabels = {ask:'Por consultar', available:'Disponible', unavailable:'Agotado'};
const initials = name => (name || 'SG').trim().split(/\s+/).slice(0,2).map(w=>w[0]).join('').toUpperCase();
const sorted = list => [...list].sort((a,b)=>a.name.localeCompare(b.name,'es'));
function Image({src, name, cover=false, className=''}) {
  const [broken,setBroken]=useState(false);
  useEffect(()=>setBroken(false),[src]);
  return <div className={`bm-image ${cover?'bm-cover-image':''} ${className}`}>
    {src&&!broken?<img src={src} alt={name} onError={()=>setBroken(true)} loading="lazy"/>:cover?<><span className="bm-cover-orbit"/><Icon name="store" size={42}/></>:<span aria-hidden="true">{initials(name)}</span>}
  </div>;
}
function Status({approved}) {return <span className={`bm-status ${approved?'is-approved':'is-review'}`}><Icon name={approved?'check':'clock'} size={15}/>{approved?'Aprobado':'En revisión'}</span>}
function Input({label,name, ...props}) {return <label className="bm-field"><span>{label}</span><input name={name} {...props}/></label>}
function ImageInput({label,name,src,cover=false}) {
  const [preview,setPreview]=useState('');
  const [file,setFile]=useState(null);
  useEffect(()=>{if(!file){setPreview('');return} const url=URL.createObjectURL(file);setPreview(url);return()=>URL.revokeObjectURL(url)},[file]);
  return <label className={`bm-upload ${cover?'bm-upload-cover':''}`}>
    <Image src={preview||src} name={label} cover={cover}/><span className="bm-upload-text"><strong>{label}</strong><small>JPG, PNG o WebP · hasta 5 MB</small><input type="file" name={name} accept="image/jpeg,image/png,image/webp" onChange={e=>setFile(e.target.files?.[0]||null)}/></span>
  </label>;
}
function BusinessFields({business:b={},categories}) {return <>
  <div className="bm-form-section"><h3>Identidad visual</h3><p>Haz que tus clientes reconozcan tu negocio.</p><div className="bm-upload-grid"><ImageInput name="logo" label="Logo del negocio" src={b.logo}/><ImageInput name="cover" label="Foto de portada" src={b.cover} cover/></div></div>
  <div className="bm-form-section"><h3>Información comercial</h3><div className="bm-fields">
    <Input label="Nombre del negocio" name="name" defaultValue={b.name||''} required maxLength={150}/>
    <label className="bm-field"><span>Categoría</span><select name="category" defaultValue={b.category||''} required><option value="">Selecciona una categoría</option>{categories.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
    <label className="bm-field bm-wide"><span>Descripción</span><textarea name="description" rows={4} maxLength={2000} defaultValue={b.description||''} placeholder="Cuéntales a tus clientes qué ofreces…"/></label>
    <Input label="Dirección" name="address" defaultValue={b.address||''} required maxLength={250}/>
    <Input label="Teléfono comercial" name="phone" type="tel" defaultValue={b.phone||''} maxLength={30}/>
    <Input label="Horario de atención" name="hours" defaultValue={b.hours||''} maxLength={250} placeholder="Lun. a sáb. · 8 a. m. – 6 p. m." className="bm-hours"/>
  </div></div>
</>}
function ProductFields({product:p={},creating=false,category}) {
  const profile=profileFor(category)
  const [key,setKey]=useState(p.catalog?.section||'')
  const section=sectionFor({catalog:{section:key}})
  const contact=section&&section.kind!=='product'
  const options=profile.sections
  return <>
  {(options.length>0||p.catalog?.section)&&<div className="section-editor">
    <label className="bm-field"><span>Sección · {category}</span>
      <select value={key} name="sectionKey" onChange={e=>setKey(e.target.value)}>
        <option value="">Sin sección · Catálogo general</option>
        {p.catalog?.section&&!options.some(x=>x.key===p.catalog.section)&&<option value={p.catalog.section}>Sección anterior</option>}
        {options.map(x=><option key={x.key} value={x.key}>{x.label}</option>)}
      </select>
    </label>
    {section&&<><p>{contact?'Se gestiona por mensaje. No se agrega al carrito.':'La venta depende del precio, la disponibilidad y las existencias.'}</p>
    <div className="bm-fields" key={key}>{section.fields.map(field=><Input key={field} label={field} name={'detail:'+field} maxLength={80} defaultValue={p.catalog?.details?.[field]||''}/>)}</div></>}
  </div>}
  <div className="bm-fields">
    <Input label="Nombre del producto o servicio" name="name" defaultValue={p.name||''} maxLength={150} required/>
    {!contact&&<><Input label="SKU (opcional)" name="sku" defaultValue={p.sku||''} maxLength={80}/><Input label="Familia de variantes" name="family" defaultValue={p.family||''} maxLength={150}/><Input label="Variante (talla, color, etc.)" name="variant" defaultValue={p.variant||''} maxLength={100}/><Input label="Alerta de stock bajo" name="low_stock" type="number" min="0" defaultValue={p.low_stock??5} required/></>}<Input label="Precio COP (opcional)" name="price" type="number" min="0" max="2147483647" step="1" defaultValue={p.price??''} placeholder="Ej. 25000"/>
    <label className="bm-field bm-wide"><span>Descripción</span><textarea name="description" defaultValue={p.description||''} rows={3} maxLength={1000} placeholder="Detalles, características o condiciones del servicio"/></label>
    <label className="bm-field"><span>Disponibilidad</span><select name="availability" key={key} defaultValue={contact&&p.availability!=='unavailable'?'ask':p.availability||'ask'}>{Object.entries(availabilityLabels).filter(([id])=>!contact||id!=='available').map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
    {creating&&<label className="bm-field"><span>Visibilidad</span><select name="active" defaultValue="true"><option value="true">Publicado</option><option value="false">Oculto</option></select></label>}
  </div><ImageInput name="image" label="Fotografía del artículo" src={p.image}/>
</>}
function multipart(form) {
  const data=new FormData(form);
  for(const [key,value] of Array.from(data.entries())){
    if(value instanceof File){if(!value.size){data.delete(key);continue}if(value.size>5*1024*1024)throw new Error('La imagen supera el límite de 5 MB.');if(!['image/jpeg','image/png','image/webp'].includes(value.type))throw new Error('Selecciona una imagen JPG, PNG o WebP.');}
  }
  return packCatalog(data);
}
function Modal({business, categories, api, onClose, onSaved}) {
  const isNew=!business;
  const [tab,setTab]=useState('profile'),[products,setProducts]=useState([]),[loading,setLoading]=useState(false),[loadError,setLoadError]=useState(''),[reload,setReload]=useState(0),[catalogSearch,setCatalogSearch]=useState(''),[filter,setFilter]=useState('all'),[editor,setEditor]=useState(null),[busy,setBusy]=useState(false),[message,setMessage]=useState(null),[formVersion,setFormVersion]=useState(0);
  const dialog=useRef(null), lock=useRef(false), alive=useRef(true), apiRef=useRef(api), tabs=useRef({});
  apiRef.current=api;
  useEffect(()=>{const el=dialog.current, previous=document.activeElement;const overflow=document.body.style.overflow;alive.current=true;el.showModal();document.body.style.overflow='hidden';return()=>{alive.current=false;el.close();document.body.style.overflow=overflow;if(previous?.isConnected)previous.focus()}},[]);
  useEffect(()=>{if(isNew||tab!=='catalog')return;let valid=true;setLoading(true);setLoadError('');apiRef.current(`my-businesses/${business.id}/products/`).then(data=>{if(valid)setProducts(sorted(data))}).catch(e=>{if(valid)setLoadError(e.message)}).finally(()=>{if(valid)setLoading(false)});return()=>{valid=false}},[business?.id,isNew,tab,reload]);
  function close(){if(!lock.current)onClose()}
  function chooseTab(next){if(lock.current)return;setMessage(null);setEditor(null);setTab(next)}
  function tabKeys(e){if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;e.preventDefault();const next=e.key==='Home'?'profile':e.key==='End'?'catalog':tab==='profile'?'catalog':'profile';chooseTab(next);tabs.current[next]?.focus()}
  async function act(work,success){if(lock.current)return;lock.current=true;setBusy(true);setMessage(null);try{await work();if(alive.current)setMessage({ok:true,text:success})}catch(e){if(alive.current)setMessage({ok:false,text:e.message})}finally{lock.current=false;if(alive.current)setBusy(false)}}
  function saveBusiness(e){e.preventDefault();const form=e.currentTarget;return act(async()=>{const b=await api(isNew?'my-businesses/':`my-businesses/${business.id}/`,isNew?'POST':'PATCH',multipart(form));onSaved(b);if(isNew)onClose();else setFormVersion(v=>v+1)},'Perfil actualizado correctamente.')}
  function updateProduct(p){setProducts(old=>sorted([...old.filter(x=>x.id!==p.id),p]))}
  function saveProduct(e){e.preventDefault();const form=e.currentTarget;return act(async()=>{const creating=editor==='new';const p=await api(creating?`my-businesses/${business.id}/products/`:`my-products/${editor}/`,creating?'POST':'PATCH',multipart(form));updateProduct(p);setEditor(null);setCatalogSearch('');setFilter('all')},editor==='new'?'Artículo agregado al catálogo.':'Artículo actualizado.')}
  function patchProduct(p,data){return act(async()=>updateProduct(await api(`my-products/${p.id}/`,'PATCH',data)),'Catálogo actualizado.')}
  const shown=products.filter(p=>(filter==='all'||(filter==='active'&&p.active)||(filter==='hidden'&&!p.active))&&`${p.name} ${sectionFor(p)?.label||''} ${p.description||''}`.toLowerCase().includes(catalogSearch.trim().toLowerCase()));
  const current=products.find(p=>p.id===editor);
  return <dialog ref={dialog} className="bm-dialog" aria-labelledby="bm-title" onCancel={e=>{e.preventDefault();close()}} onClick={e=>{if(e.target===e.currentTarget)close()}}>
    <div className="bm-dialog-inner">
      <header className="bm-dialog-header"><div className="bm-dialog-id"><Image src={business?.logo} name={business?.name||'Nuevo negocio'}/><div><small>SAHAGO · GESTIÓN COMERCIAL</small><h2 id="bm-title">{isNew?'Registrar negocio':business.name}</h2>{!isNew&&<p>{business.category_name} · <span>{business.approved?'Aprobado':'En revisión'}</span></p>}</div></div><button type="button" className="bm-close outline" onClick={close} disabled={busy} aria-label="Cerrar ventana"><Icon name="x"/></button></header>
      {!isNew&&<div className="bm-tabs" role="tablist" aria-label="Gestionar negocio" onKeyDown={tabKeys}>{[['profile','Editar perfil','store'],['catalog','Productos y servicios','box']].map(([id,label,icon])=><button key={id} ref={el=>tabs.current[id]=el} type="button" id={`bm-tab-${id}`} role="tab" aria-selected={tab===id} aria-controls={`bm-panel-${id}`} tabIndex={tab===id?0:-1} disabled={busy} onClick={()=>chooseTab(id)}><Icon name={icon} size={20}/>{label}</button>)}</div>}
      <div className="bm-dialog-scroll" aria-busy={busy}>
        {message&&<div className={`bm-message ${message.ok?'good':'bad'}`} role={message.ok?'status':'alert'}><Icon name={message.ok?'check':'alert'} size={19}/><span>{message.text}</span><button type="button" className="icon-button" aria-label="Cerrar mensaje" onClick={()=>setMessage(null)}><Icon name="x" size={16}/></button></div>}
        {tab==='profile'&&<section id="bm-panel-profile" role={isNew?undefined:'tabpanel'} aria-labelledby={isNew?undefined:'bm-tab-profile'} className="bm-panel">
          <form key={formVersion} onSubmit={saveBusiness}><fieldset disabled={busy}><BusinessFields business={business||{}} categories={categories}/>{!isNew&&<p className="bm-info"><Icon name="alert" size={18}/> Cambiar el nombre, la categoría o la dirección requiere una nueva aprobación del administrador.</p>}</fieldset><div className="bm-form-actions"><button type="button" className="outline" onClick={close} disabled={busy}>Cerrar</button><button disabled={busy} type="submit"><Icon name="check" size={18}/>{busy?'Guardando…':isNew?'Registrar negocio':'Guardar cambios'}</button></div></form>
        </section>}
        {tab==='catalog'&&<section id="bm-panel-catalog" role="tabpanel" aria-labelledby="bm-tab-catalog" className="bm-panel">
          <div className="bm-catalog-head"><div><h3>Tu catálogo</h3><p>{loading?'Cargando artículos…':`${products.length} artículos · ${products.filter(p=>p.active).length} publicados`}</p></div><button type="button" disabled={busy||loading||!!loadError} onClick={()=>{setEditor('new');setMessage(null)}}><span aria-hidden="true">+</span> Nuevo artículo</button></div>
          {editor!==null&&<div className="bm-editor" key={editor}><div className="bm-editor-head"><h3>{editor==='new'?'Agregar producto o servicio':`Editar ${current?.name||'artículo'}`}</h3><button type="button" className="icon-button" aria-label="Cerrar formulario de artículo" disabled={busy} onClick={()=>setEditor(null)}><Icon name="x"/></button></div><p className="bm-info"><Icon name="message" size={18}/> Elige una sección para mostrar los campos y las acciones de tu categoría.</p><form onSubmit={saveProduct}><fieldset disabled={busy}><ProductFields category={business.category_name} product={current||{}} creating={editor==='new'}/></fieldset><div className="bm-form-actions"><button type="button" className="outline" disabled={busy} onClick={()=>setEditor(null)}>Cancelar</button><button disabled={busy}>{busy?'Guardando…':'Guardar artículo'}</button></div></form></div>}
          <div className="bm-catalog-tools"><label className="bm-search"><Icon name="search" size={19}/><input aria-label="Buscar en catálogo" value={catalogSearch} onChange={e=>setCatalogSearch(e.target.value)} placeholder="Buscar artículos…"/></label><select aria-label="Filtrar catálogo por visibilidad" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">Todos</option><option value="active">Publicados</option><option value="hidden">Ocultos</option></select></div>
          {loading?<div className="bm-loading" role="status">Cargando catálogo…</div>:loadError?<div className="bm-message bad" role="alert"><span>{loadError}</span><button type="button" onClick={()=>setReload(n=>n+1)}>Reintentar</button></div>:shown.length===0?<Empty icon="box" title={products.length?'No hay coincidencias':'Tu catálogo está vacío'} text={products.length?'Prueba otro filtro o búsqueda.':'Agrega tu primer producto o servicio para comenzar.'}/>:<div className="bm-product-grid">{shown.map(p=><article className="bm-product" key={p.id}><Image src={p.image} name={p.name} className="bm-product-image"/><div className="bm-product-body"><span className={`bm-visibility ${p.active?'visible':'hidden'}`}>{p.active?'Publicado':'Oculto'}</span><h3>{p.name}</h3><small>{sectionFor(p)?.label||"General"}</small><strong>{money(p.price)}</strong><label className="bm-field"><span>Disponibilidad</span><select disabled={busy} value={p.availability} onChange={e=>patchProduct(p,{availability:e.target.value})}>{Object.entries(availabilityLabels).filter(([id])=>!contactOnly(p)||id!=="available").map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label><div className="bm-product-actions"><button type="button" className="outline" disabled={busy} onClick={()=>{setEditor(p.id);setMessage(null);requestAnimationFrame(()=>dialog.current?.querySelector('.bm-editor')?.scrollIntoView({block:'nearest'}))}}>Editar</button><button type="button" className="outline" disabled={busy} onClick={()=>patchProduct(p,{active:!p.active})}>{p.active?'Ocultar':'Publicar'}</button></div></div></article>)}</div>}
        </section>}
      </div>
    </div>
  </dialog>
}
export default function BusinessManager({businesses,categories,api,onSaved,onOpen}) {
  const [selection,setSelection]=useState(null),[search,setSearch]=useState(''),[filter,setFilter]=useState('all');
  const chosen=businesses.find(b=>b.id===selection);
  const visible=businesses.filter(b=>(filter==='all'||(filter==='approved'&&b.approved)||(filter==='review'&&!b.approved))&&`${b.name} ${b.category_name} ${b.address}`.toLowerCase().includes(search.trim().toLowerCase()));
  return <section className="bm-section" aria-labelledby="bm-heading">
    <div className="bm-intro"><div><small>MI ESPACIO COMERCIAL</small><h2 id="bm-heading">Mis negocios</h2><p>Administra tu identidad comercial y tus catálogos desde un solo lugar.</p></div><button type="button" onClick={()=>setSelection('new')}><span aria-hidden="true">+</span> Registrar negocio</button></div>
    <div className="bm-toolbar"><label className="bm-search"><Icon name="search" size={20}/><input aria-label="Buscar mis negocios" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Buscar por nombre o categoría…"/></label><select aria-label="Filtrar mis negocios" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">Todos los estados</option><option value="approved">Aprobados</option><option value="review">En revisión</option></select></div>
    {!visible.length?<Empty icon="store" title={businesses.length?'No encontramos negocios':'Crea tu primer negocio'} text={businesses.length?'Cambia la búsqueda o el filtro.':'Registra tu perfil comercial y empieza a construir tu catálogo.'} action={()=>businesses.length?(setSearch(''),setFilter('all')):setSelection('new')} label={businesses.length?'Limpiar filtros':'Registrar negocio'}/>:<div className="bm-business-grid">{visible.map((b,i)=><article className="bm-card" key={b.id} style={{'--bm-delay':`${Math.min(i,8)*55}ms`}}><div className="bm-card-cover"><Image src={b.cover} name={`Portada de ${b.name}`} cover/><Status approved={b.approved}/></div><div className="bm-card-content"><div className="bm-card-brand"><Image src={b.logo} name={b.name} className="bm-card-logo"/><span className="bm-category"><Icon name={categoryIcon(b.category_name)} size={15}/>{b.category_name}</span></div><h3>{b.name}</h3><p className="bm-card-description">{b.description||'Agrega una descripción para presentar tu negocio.'}</p><div className="bm-card-meta"><span><Icon name="pin" size={17}/>{b.address}</span>{b.hours&&<span><Icon name="clock" size={17}/>{b.hours}</span>}</div><button type="button" className="bm-open-panel" onClick={()=>onOpen(b)}>Abrir panel comercial <Icon name="arrow-right" size={19}/></button><button type="button" className="bm-manage" onClick={()=>setSelection(b.id)} aria-label={`Gestionar ${b.name}`}>Gestionar negocio <Icon name="arrow-right" size={19}/></button></div></article>)}</div>}
    {(selection==='new'||chosen)&&<Modal key={selection} business={chosen} categories={categories} api={api} onClose={()=>setSelection(null)} onSaved={onSaved}/>}
  </section>
}
