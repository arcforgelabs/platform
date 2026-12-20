import {toast as base} from 'sonner'
import type {ExternalToast} from 'sonner'
type Kind='success'|'warning'|'info'|'error'|'loading'
function send(kind:Kind,message:string,options:ExternalToast={}){
  const text=typeof message==='string'?message.replace(/(Bearer\s+|(?:token|password|secret|api[_-]?key)\s*[:=]\s*)[^\s,]+/gi,'$1[redacted]').slice(0,240):message
  return base[kind](<span role={kind==='error'?'alert':'status'}>{text}</span>,{
    position:options.id==='new-version'?'top-right':'top-center',
    duration:kind==='error'?10000:kind==='warning'?8000:kind==='loading'?Infinity:6000,
    id:typeof text==='string'?kind+'-'+text:undefined,...options
  })
}
export const toast=Object.assign(send.bind(null,'info'),{
  info:send.bind(null,'info'),success:send.bind(null,'success'),warning:send.bind(null,'warning'),
  error:send.bind(null,'error'),loading:send.bind(null,'loading'),dismiss:base.dismiss
})
