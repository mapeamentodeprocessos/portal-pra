import {extract} from './export.js';
const STOP=new Set('de da do das dos e o a os as em no na com para por um uma que se ao aos ou lei termo referencia contratacao documento estudo tecnico preliminar minuta modelo'.split(' '));
export const normalize=s=>String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
export const tokens=s=>[...new Set(normalize(s).match(/[a-z0-9]{3,}/g)||[])].filter(w=>!STOP.has(w));
export function rank(text,query){const n=normalize(text);return tokens(query).reduce((a,w)=>a+(n.includes(w)?1:0),0)}
const timeout=()=>AbortSignal.timeout(25000);
export async function getJSON(url){const r=await fetch(url,{signal:timeout()});if(r.status===204)return {};if(!r.ok)throw Error('HTTP '+r.status);return r.json()}
export async function loadIndex(){return getJSON(new URL('./knowledge/',import.meta.url).href+'index.json')}
const cache=new Map();
export async function loadModel(record){if(record.status!=='text')throw Error('Arquivo ainda não extraído. Abra o original.');if(!cache.has(record.id))cache.set(record.id,await getJSON(new URL('./knowledge/',import.meta.url).href+''+record.file));return cache.get(record.id)}
export function blocks(text){const rows=String(text).split(/\n+/).map(v=>v.trim()).filter(Boolean);const result=[];let buf='',start=1;rows.forEach((r,i)=>{if(buf.length+r.length>1900&&buf){result.push({page:'Parágrafos '+start+'–'+i,text:buf});start=i+1;buf=''}buf+=(buf?'\n':'')+r});if(buf)result.push({page:'Parágrafos '+start+'–'+rows.length,text:buf});return result}
export function matchModels(records,type,subject,values={}){
 const q=subject+' '+Object.values(values).join(' '),exclude=/calamidade|mp-no-1-221/i, nature=normalize(values.nature||'');
 const procurement=['DFD','ETP','TR','ARP'].includes(type);const tic=/\btic\b|tecnologia da informacao|software|notebook|computador|informatica/.test(normalize(subject+' '+nature));
 const relevant=r=>{
   if(r.status!=='text'||exclude.test(r.scope+' '+r.url))return false;
   const title=normalize(r.title);
   if(!procurement)return r.type===type&&type!=='MANUAL';
   if(r.type==='MANUAL')return true;
   if(r.type===type){
    if(type==='TR'&&/\btic\b/.test(title)&&!tic)return false;
    if(type==='TR'&&/compra|aquisicao|bens/.test(nature)&&!/servico|obra|engenharia/.test(nature)&&/servico|obra|engenharia/.test(title))return false;
    if(type==='TR'&&/servico|obra|engenharia/.test(nature)&&!/compra|aquisicao|bens/.test(nature)&&/referencia compras/.test(title))return false;
    return true;
   }
   if(r.type!=='CHECK'||!['TR','ARP'].includes(type))return false;
   if(type==='ARP')return /ata de registro de precos/.test(title);
   if(/tic|adesao|aditivo|contratacoes diretas/.test(title)&&!rank(title,q))return false;
   return /compra|servico|obra|engenharia|tic/.test(title)&&rank(title,q)>0;
 };
 return records.filter(relevant).map(r=>({...r,score:(r.type===type?12:r.type==='MANUAL'?4:1)+(tic&&/\btic\b/i.test(r.title)?5:0)+rank(r.title,q)})).sort((a,b)=>b.score-a.score).slice(0,3)
}
export async function retrieveModels(records,type,subject,values){const query=subject+' '+Object.values(values).join(' ');const top=matchModels(records,type,subject,values);const out=[];for(const r of top){try{const m=await loadModel(r);const found=blocks(m.text).map(x=>({...x,score:rank(x.text,query)})).sort((a,b)=>b.score-a.score).slice(0,2);for(const b of found)out.push({title:r.title,url:r.url,page:b.page,text:b.text,kind:'Modelo oficial — adaptar e validar',auto:true})}catch{}}return out}
export const PNCP='https://pncp.gov.br';
const compact=s=>String(s).replace(/-/g,'');
export async function searchPurchases({start,end,cnpj,modality,page=1}){
 if(!/^\d{8}$/.test(compact(start))||!/^\d{8}$/.test(compact(end))||start>end)throw Error('Informe um período válido.');
 if((new Date(end)-new Date(start))/86400000>31)throw Error('Use intervalos de até 31 dias para consulta interativa.');
 const p=new URLSearchParams({dataInicial:compact(start),dataFinal:compact(end),codigoModalidadeContratacao:String(modality),pagina:String(page),tamanhoPagina:'20'});
 if(cnpj){const c=cnpj.replace(/\D/g,'');if(c.length!==14)throw Error('CNPJ precisa ter 14 dígitos.');p.set('cnpj',c)}
 return getJSON(PNCP+'/api/consulta/v1/contratacoes/publicacao?'+p)
}
export async function purchaseFiles(cnpj,year,seq){
 if(!/^\d{14}$/.test(cnpj)||!/^\d{4}$/.test(String(year))||!/^\d+$/.test(String(seq)))throw Error('Identificador inválido.');
 const j=await getJSON(PNCP+'/pncp-api/v1/orgaos/'+cnpj+'/compras/'+year+'/'+seq+'/arquivos');
 return (Array.isArray(j)?j:[]).filter(r=>r.statusAtivo!==false&&r.url?.startsWith(PNCP+'/'))
}
export async function readPublicFile(url,title){
 if(!url.startsWith(PNCP+'/'))throw Error('Somente URLs PNCP.');
 const r=await fetch(url,{signal:timeout()});if(!r.ok)throw Error('HTTP '+r.status);
 if(+r.headers.get('content-length')>25*1024*1024)throw Error('Arquivo acima de 25 MB. Baixe o original.');
 const blob=await r.blob();if(blob.size>25*1024*1024)throw Error('Arquivo acima de 25 MB.');
 const arr=new Uint8Array(await blob.arrayBuffer()),signature=String.fromCharCode(...arr.slice(0,4));
 if(signature==='%PDF')return extract(new File([arr],title+'.pdf'));
 if(signature.slice(0,2)==='PK'){
  // Distinguish single DOCX from generic zipped package. No recursive extraction.
  const v=new DataView(arr.buffer);let e=arr.length-22;while(e>=0&&v.getUint32(e,true)!==0x06054b50)e--;if(e<0)throw Error('ZIP inválido.');
  let p=v.getUint32(e+16,true),n=v.getUint16(e+10,true),entries=[];
  for(let i=0;i<n;i++){if(p+46>arr.length)break;const nl=v.getUint16(p+28,true),el=v.getUint16(p+30,true),cl=v.getUint16(p+32,true);const name=new TextDecoder().decode(arr.slice(p+46,p+46+nl));entries.push({name,method:v.getUint16(p+10,true),size:v.getUint32(p+20,true),expanded:v.getUint32(p+24,true),off:v.getUint32(p+42,true)});p+=46+nl+el+cl}
  if(entries.some(x=>x.name==='word/document.xml'))return extract(new File([arr],title+'.docx'));
  const selected=entries.filter(x=>/\.(pdf|docx|txt)$/i.test(x.name)&&x.expanded<12*1024*1024).slice(0,8);let out=[],expanded=0;
  for(const x of selected){expanded+=x.expanded;if(expanded>30*1024*1024)break;try{const start=x.off+30+v.getUint16(x.off+26,true)+v.getUint16(x.off+28,true);let bytes=arr.slice(start,start+x.size);if(x.method===8){bytes=new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer())}else if(x.method!==0)continue;if(bytes.length!==x.expanded)continue;const txt=await extract(new File([bytes],x.name.split('/').pop()));out.push('ARQUIVO: '+x.name+'\n'+txt.slice(0,200000))}catch{}}
  if(!out.length)throw Error('Pacote sem arquivos textuais legíveis. Baixe o original e importe manualmente.');
  return out.join('\n\n');
 }
 if(/text\/plain/.test(r.headers.get('content-type')||''))return blob.text();throw Error('Formato não suportado. Baixe e importe o original.');
}
export async function searchCompras({start,end,cnpj,modality,page=1,subject='',backend='',anon='',token=''}){
 if(!/^\d{4}-\d{2}-\d{2}$/.test(start)||!/^\d{4}-\d{2}-\d{2}$/.test(end)||start>end)throw Error('Período inválido.');
 if((new Date(end)-new Date(start))/86400000>31)throw Error('Use intervalos de até 31 dias.');
 const map={'6':5,'8':6,'9':7};if(!map[modality])throw Error('Modalidade não mapeada para Compras.gov.br. Selecione a fonte PNCP.');
 const p=new URLSearchParams({pagina:String(page),tamanhoPagina:'20',dataPublicacaoPncpInicial:start,dataPublicacaoPncpFinal:end,codigoModalidade:String(map[modality]),contratacaoExcluida:'false'});
 if(cnpj){const c=cnpj.replace(/\D/g,'');if(c.length!==14)throw Error('CNPJ inválido.');p.set('orgaoEntidadeCnpj',c)}
 if(subject.trim())p.set('objetoCompra',subject.trim());
 if(backend&&anon&&token){const r=await fetch(backend+'/functions/v1/compras-query',{method:'POST',signal:timeout(),headers:{'Content-Type':'application/json',apikey:anon,Authorization:'Bearer '+token},body:JSON.stringify({start,end,cnpj,modality,page,subject})});if(!r.ok)throw Error('Consulta servidor: HTTP '+r.status);return r.json()}
 // Public Compras API does not send permissive CORS headers; serve a verified sample instead of pretending a live search.
 const j=await getJSON(new URL('./knowledge/',import.meta.url).href+'compras-snapshot.json');const a=j.parameters;if(start===a.start&&end===a.end&&cnpj.replace(/\D/g,'')===a.cnpj&&modality===a.modality&&page===1){const result=j.resultado.filter(r=>!subject||normalize(r.objetoCompra).includes(normalize(subject)));return {...j,resultado:result,totalRegistros:result.length}}throw Error('Consulta ao vivo Compras.gov.br requer backend autenticado. Use PNCP ou os filtros da amostra: UFPB, 01–30/06/2026, dispensa.')
}
export async function retrievePortalPrecedents(catalog,type,subject,values={}){
 const q=subject+' '+(values.need||'')+' '+(values.nature||'');
 if(tokens(subject).length===0||!['DFD','ETP','TR','ARP'].includes(type))return [];
 const keywords={DFD:/formaliza|\bdfd\b/,ETP:/estudo tecnico|\betp\b|edital/,TR:/termo de referencia|\btr\b|edital/,ARP:/ata|registro de precos/}[type];
 const top=catalog.map(r=>({...r,score:rank(r.object+' '+r.title,subject)})).filter(r=>r.score>=1&&keywords.test(normalize(r.title))).sort((a,b)=>b.score-a.score).slice(0,2);
 const found=await Promise.all(top.map(async r=>{try{const data=await getJSON('https://mapeamentodeprocessos.github.io/portal-pra/data/textos/'+encodeURIComponent(r.file));const hits=data.b.filter(b=>b[0]===r.docIndex).map(b=>({text:b[2],page:'Página '+b[1],score:rank(b[2],q)})).filter(b=>b.score>=1).sort((a,b)=>b.score-a.score).slice(0,1);return hits.map(b=>({title:r.title,url:r.url,page:b.page,text:b.text.slice(0,1800),kind:'Precedente público encontrado · confirmar órgão, regime e dados; não reutilizar fatos',auto:true,precedent:true}));}catch{return []}}));
 return found.flat()
}
