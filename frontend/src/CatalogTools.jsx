import React,{useState} from 'react'
import {sectionFor,actionFor,detailsFor,requestText} from './catalog.js'
import {Icon} from './visual.jsx'
import './catalog.css'

export function Specs({p}){
  const pairs=detailsFor(p)
  if(!pairs.length)return null
  return <dl className="specs">{pairs.map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
}

export function CatalogRequest({product:p,api,auth,login,onClose,openChat}){
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [sent,setSent]=useState(null)
  const section=sectionFor(p)
  const appointment=section?.kind==='appointment'
  const consult=section?.kind==='consult'
  const vet=section?.key.startsWith('veterinarias.')
  const custom=section?.label==='Tortas por encargo'||section?.label==='Personalizados'
  const demo=!!p.demo
  const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Bogota'}).format(new Date())
  async function send(e){
    e.preventDefault()
    if(busy||sent)return
    const fields=Object.fromEntries(new FormData(e.currentTarget))
    const text=requestText(p,fields)
    if(demo){setSent({text});return}
    setBusy(true);setError('')
    try{
      const c=await api('conversations/start/','POST',{business:p.business})
      await api('conversations/'+c.id+'/messages/','POST',{text})
      setSent({id:c.id,text})
    }catch(err){setError(err.message)}finally{setBusy(false)}
  }
  if(p.availability==='unavailable')return <p>No disponible en este momento.</p>
  if(sent)return <div className="request-done" role="status"><strong>{demo?'Vista del mensaje de ejemplo':'Solicitud enviada al negocio'}</strong>
    <p>{sent.text}</p><small>{demo?'Simulación local. No se envió ningún mensaje.':'Espera la respuesta del negocio en Mensajes.'}</small>
    {!demo&&<button onClick={()=>openChat(sent.id)}>Abrir conversación</button>}</div>
  return <div className="request">
    <h3>{actionFor(p)}</h3>
    <p>{appointment?'El negocio debe confirmar la fecha y la hora. Esta solicitud no reserva un turno.':consult?'Pregunta al establecimiento por disponibilidad y requisitos. No adjuntes datos clínicos ni fórmulas.':'Describe tu encargo. El negocio te responderá con el precio y el plazo por chat.'}</p>
    {auth||demo?<form onSubmit={send}>
      {vet&&<label>Mascota<select name="subject" required defaultValue=""><option value="" disabled>Elige una especie</option>{['Perro','Gato','Otra especie'].map(x=><option key={x}>{x}</option>)}</select></label>}
      {(appointment||custom)&&<label>{custom?'Fecha del encargo':'Fecha preferida'}<input type="date" name="date" min={today} required/></label>}
      {appointment&&<label>Hora preferida en Colombia<input type="time" name="time" required/></label>}
      <label>{appointment?'Comentario opcional':consult?'Producto y presentación':'Detalles de la solicitud'}
        <textarea required={!appointment} rows="3" name="note" maxLength={700} placeholder={custom?'Cantidad, diseño y ocasión':section?.label==='Instalación'?'Marca, modelo y año del vehículo':appointment?'Indica otra franja si tienes flexibilidad':consult?'Escribe el nombre del producto':'Medidas, cantidades o requisitos'}/>
      </label>
      {error&&<p role="alert">{error}</p>}
      <button disabled={busy}>{busy?'Enviando…':demo?'Simular solicitud':'Enviar por chat'} <Icon name="arrow-right" size={17}/></button>
    </form>:<button onClick={()=>{onClose();login()}}>Inicia sesión para consultar</button>}
  </div>
}
