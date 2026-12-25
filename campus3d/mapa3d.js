/* Campus em 3D (WebGL2, sem bibliotecas).
   Cena: data/campus1-3d.json (prédios, relevo e árvores), chao.webp e telhados.webp.
   Unidades em metros. X = leste, Y = altura, Z = sul. */
const V3={sub:(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],cr:(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],dot:(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],n:a=>{const l=Math.hypot(...a)||1;return a.map(v=>v/l)}};
const mul=(a,b)=>{const o=new Float32Array(16);for(let c=0;c<4;c++)for(let r=0;r<4;r++){let s=0;for(let k=0;k<4;k++)s+=a[k*4+r]*b[c*4+k];o[c*4+r]=s}return o};
const olha=(e,t,up)=>{const z=V3.n(V3.sub(e,t)),x=V3.n(V3.cr(up,z)),y=V3.cr(z,x);return new Float32Array([x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-V3.dot(x,e),-V3.dot(y,e),-V3.dot(z,e),1])};
const persp=(f,a,n,r)=>{const t=1/Math.tan(f/2);return new Float32Array([t/a,0,0,0,0,t,0,0,0,0,(r+n)/(n-r),-1,0,0,2*r*n/(n-r),0])};
const orto=(l,r,b,t,n,f)=>new Float32Array([2/(r-l),0,0,0,0,2/(t-b),0,0,0,0,-2/(f-n),0,-(r+l)/(r-l),-(t+b)/(t-b),-(f+n)/(f-n),1]);
const bin=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
const SOL=V3.n([.42,.80,-.36]);

const LUZ=`uniform mediump sampler2DShadow uSom;uniform vec3 uSol;uniform float uNoite,uTx;in vec4 vS;
float sombra(float nl){vec3 p=vS.xyz/vS.w*.5+.5;if(p.x<.002||p.y<.002||p.x>.998||p.y>.998)return 1.;p.z-=.0009+.0016*(1.-nl);float s=0.;
 for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++)s+=texture(uSom,vec3(p.xy+vec2(i,j)*uTx,p.z));return s/9.;}
vec3 ilumina(vec3 c,vec3 n,float ao){float d=dot(n,uSol),nl=max(d,0.);float s=nl>0.?sombra(nl):0.;vec3 ceu=mix(vec3(.42,.48,.57),vec3(.50,.47,.42),clamp(.5-.5*n.y,0.,1.));
 vec3 l=ceu*(.86+.14*n.y)*ao+vec3(1.0,.95,.86)*nl*s*.80;c=c*l;c=mix(c,.66+.27*(1.-exp(-(c-.66)/.42)),step(.66,c));return mix(c,c*vec3(.50,.60,.84),uNoite);}
float rnd(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
float ruido(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(rnd(i),rnd(i+vec2(1,0)),f.x),mix(rnd(i+vec2(0,1)),rnd(i+vec2(1,1)),f.x),f.y);}`;
const CAB='#version 300 es\nprecision highp float;precision highp int;\n';
const VP={
 pred:CAB+`layout(location=0)in vec4 aP;layout(location=1)in vec4 aN;layout(location=2)in vec4 aU;layout(location=3)in float aI;
 uniform mat4 uVP,uSP;uniform highp sampler2D uEst;out vec3 vN,vW;out vec4 vU;out vec4 vS;flat out int vI;flat out float vH;flat out vec4 vE;
 void main(){int i=int(aI+.5);vec4 e=texelFetch(uEst,ivec2(i,0),0),g=texelFetch(uEst,ivec2(i,1),0);vH=e.w;vE=vec4(e.rgb,g.x);
 vec3 p=vec3(aP.x,g.y+aP.z*e.w+aP.w,aP.y);if(aP.z<.5)p.y=g.y-6.;vW=vec3(p.x,p.y-g.y,p.z);vN=aN.xyz;vU=vec4(aU.xyz,aN.w);vI=i;vS=uSP*vec4(p,1.);gl_Position=uVP*vec4(p,1.);}`,
 chao:CAB+`layout(location=0)in vec3 aP;layout(location=1)in vec3 aN;layout(location=2)in vec2 aU;uniform mat4 uVP,uSP;out vec3 vN;out vec2 vU;out vec4 vS;out vec3 vW;
 void main(){vN=aN;vU=aU;vW=aP;vS=uSP*vec4(aP,1.);gl_Position=uVP*vec4(aP,1.);}`,
 arv:CAB+`layout(location=0)in vec4 aP;layout(location=1)in vec4 aT;layout(location=2)in vec3 aC;uniform mat4 uVP,uSP;out vec3 vN,vC,vW;out vec4 vS;out float vA;
 void main(){float r=aT.w,h=aT.z&&0.>0.?0.:aT.z;float a=fract(aT.x*.137+aT.y*.071)*6.283;float c=cos(a),s=sin(a);vec3 q=vec3(c*aP.x-s*aP.z,aP.y,s*aP.x+c*aP.z);
 vec3 w;if(aP.w<.5){float ry=min(r*.92,h*.46);float d=1.+.16*sin(aT.x*1.7+q.x*4.+q.z*3.)*step(-.2,q.y);w=vec3(aT.x+q.x*r*d,0.,aT.y+q.z*r*d);w.y=h-ry+q.y*ry*d;vA=.62+.38*smoothstep(-.7,.75,q.y);vC=aC;vN=normalize(vec3(q.x,q.y*1.15+.25,q.z));}
 else{w=vec3(aT.x+q.x*.32,q.y*h*.55,aT.y+q.z*.32);vA=.8;vC=vec3(.33,.27,.21);vN=normalize(vec3(q.x,0.,q.z)+1e-4);}
 vec3 p=vec3(w.x,w.y+aC_y,w.z);vW=p;vS=uSP*vec4(p,1.);gl_Position=uVP*vec4(p,1.);}`.replace('h=aT.z&&0.>0.?0.:aT.z','h=aT.z').replace('layout(location=2)in vec3 aC;','layout(location=2)in vec3 aC;layout(location=3)in float aC_y;')
};
const FP={
 pred:CAB+`in vec3 vN,vW;in vec4 vU;flat in int vI;flat in float vH;flat in vec4 vE;uniform sampler2D uTel;uniform float uMix;uniform vec3 uOlho;uniform float uAlvo;out vec4 o;${LUZ}
 void main(){int tipo=int(vU.w+.5);vec3 n=normalize(vN);vec3 c;float ao=1.;float re=0.;float al=vE.w;
 if(tipo>=10){c=vU.x>=0.?texture(uTel,vU.xy).rgb:vec3(floor(vU.z/65536.),floor(mod(vU.z,65536.)/256.),mod(vU.z,256.))/255.;if(vU.x<0.)c*=.95+.09*ruido(vW.xz*.35);c=pow(c,vec3(1.12));}
 else{c=vec3(floor(vU.z/65536.),floor(mod(vU.z,65536.)/256.),mod(vU.z,256.))/255.;float L=vU.y,y=vW.y;ao=.72+.28*smoothstep(-.5,4.,y);
  float nf=max(1.,floor(vH/3.4+.35)),fh=vH/nf,fy=y/fh,fl=fract(fy);float px=fwidth(fy);
  vec3 r=reflect(normalize(vW-uOlho),n);float cz=clamp(.5+.5*r.y,0.,1.);vec3 vid=mix(vec3(.12,.17,.22),vec3(.42,.55,.68),cz);
  if(y>0.&&y<vH-.25&&L>3.){
   if(tipo==2){float a=smoothstep(.30-px,.30+px,fl)*(1.-smoothstep(.93-px,.93+px,fl));vec3 per=c*(.78+.25*step(.12,fl));float m=vU.x/1.6;float mw=fwidth(m);float mo=(1.-smoothstep(.04,.04+mw,abs(fract(m)-.5)*2.-.0))*clamp(1.-mw*2.,0.,1.);
    vec3 g=mix(vec3(.46,.62,.64),vec3(.78,.90,.92),cz*.8);g=mix(g,vec3(.88),mo*.5);c=mix(per,g,mix(a,.63,clamp(px*2.2-.6,0.,1.)));re=.15*a;}
   else if(tipo==0){float nw=max(1.,floor(L/3.1)),wx=vU.x/L*nw,fx=fract(wx),qx=fwidth(wx);float j=smoothstep(.17-qx,.17+qx,fx)*(1.-smoothstep(.83-qx,.83+qx,fx))*smoothstep(.33-px,.33+px,fl)*(1.-smoothstep(.80-px,.80+px,fl));
    j=mix(j,.31,clamp(max(qx,px)*2.4-.7,0.,1.));vid*=.75+.5*rnd(floor(vec2(wx,fy))+float(vI));float cor=smoothstep(.93-px,.93+px,fl)*.12;c*=1.-cor;c=mix(c,vid,j*.92);re=.1*j;}
   else if(tipo==3){float a=step(.45,fract(vU.x/6.));c*=.85+.2*a;}
  }}
 vec3 e=vE.rgb;float lum=dot(c,vec3(.3,.59,.11));vec3 ce=e*(tipo>=10?.86+.22*lum:.72+.42*lum);c=mix(c,ce,uMix*.86);
 c=ilumina(c,n,ao)+re*(1.-uNoite*.6);if(uAlvo>-.5&&al>.5)c=min(mix(c,c*1.04+vec3(.05,.10,.17),.8),vec3(.97));else if(uAlvo>.5)c=mix(c,vec3(dot(c,vec3(.33))),.35)*.93;o=vec4(c,1.);}`,
 chao:CAB+`in vec3 vN,vW;in vec2 vU;uniform sampler2D uTel;uniform float uMix,uAlvo;out vec4 o;${LUZ}
 void main(){vec4 t=texture(uTel,vU);if(t.a<.01)discard;vec3 c=t.rgb;float g=max(0.,c.g-max(c.r,c.b));c*=.93+.14*ruido(vW.xz*.8)*(.4+g*4.)+.05*ruido(vW.xz*.09);c=mix(c,vec3(dot(c,vec3(.33)))*.9+.08,uMix*.45);c=ilumina(c,normalize(vN),1.);o=vec4(c*t.a,t.a);}`,
 arv:CAB+`in vec3 vN,vC,vW;in float vA;uniform float uMix;out vec4 o;${LUZ}
 void main(){vec3 n=normalize(vN);vec3 w=abs(n)+.05;w/=w.x+w.y+w.z;float k=ruido(vW.zy*1.5)*w.x+ruido(vW.xz*1.5)*w.y+ruido(vW.xy*1.5)*w.z;float k2=ruido(vW.zy*4.1+3.)*w.x+ruido(vW.xz*4.1+3.)*w.y+ruido(vW.xy*4.1+3.)*w.z;float pe=clamp(1.4-fwidth(vW.x+vW.z)*1.6,0.,1.);n=normalize(n+vec3(k-.5,(k2-.5)*.6,.5-k)*.9*pe);vec3 c=vC*(1.+((k-.5)*.62+(k2-.5)*.5)*pe);c=mix(c,vec3(dot(c,vec3(.33)))*vec3(.92,1.,.94)+.06,uMix*.5);o=vec4(ilumina(c,n,vA),1.);}`,
 som:CAB+'out vec4 o;void main(){o=vec4(1);}',
 id:CAB+`flat in int vI;out vec4 o;void main(){int i=vI+1;o=vec4(float(i&255),float(i>>8),0.,255.)/255.;}`
};
function ico(){const t=(1+Math.sqrt(5))/2;let v=[[-1,t,0],[1,t,0],[-1,-t,0],[1,-t,0],[0,-1,t],[0,1,t],[0,-1,-t],[0,1,-t],[t,0,-1],[t,0,1],[-t,0,-1],[-t,0,1]].map(V3.n);let f=[[0,11,5],[0,5,1],[0,1,7],[0,7,10],[0,10,11],[1,5,9],[5,11,4],[11,10,2],[10,7,6],[7,1,8],[3,9,4],[3,4,2],[3,2,6],[3,6,8],[3,8,9],[4,9,5],[2,4,11],[6,2,10],[8,6,7],[9,8,1]];return{v,f}}
function copa(det){let {v,f}=ico();if(det){const m={},mid=(a,b)=>{const k=a<b?a+'_'+b:b+'_'+a;if(m[k]==null){m[k]=v.length;v.push(V3.n([(v[a][0]+v[b][0])/2,(v[a][1]+v[b][1])/2,(v[a][2]+v[b][2])/2]))}return m[k]};const g=[];for(const [a,b,c] of f){const x=mid(a,b),y=mid(b,c),z=mid(c,a);g.push([a,x,z],[x,b,y],[z,y,c],[x,y,z])}f=g}
 v=v.map((p,i)=>{const j=1+(((i*7919)%13)/13-.5)*.24;return [p[0]*j,p[1]*j,p[2]*j]});f=f.filter(t=>t.some(i=>v[i][1]>-.55));const P=[],I=[];for(const p of v)P.push(...p,0);for(const t of f)I.push(...t);
 const n=P.length/4;for(let k=0;k<4;k++){const a=k*Math.PI/2;P.push(Math.cos(a),0,Math.sin(a),1,Math.cos(a),1,Math.sin(a),1)}for(let k=0;k<4;k++){const a=n+k*2,b=n+(k+1)%4*2;I.push(a,a+1,b,b,a+1,b+1)}return{P:new Float32Array(P),I:new Uint16Array(I)}}
const img=u=>new Promise((ok,no)=>{const i=new Image();i.onload=()=>ok(i);i.onerror=()=>no(Error('imagem '+u));i.src=u});

export async function cria(cv,cena,base,op={}){
 const g=cv.getContext('webgl2',{antialias:true,alpha:true,premultipliedAlpha:true,powerPreference:'high-performance',preserveDrawingBuffer:!!op.teste});if(!g)throw Error('sem WebGL2');
 const leve=op.leve;const [iC,iT]=await Promise.all([img(base+'chao.webp'),cena.atlas?img(base+'telhados.webp'):new ImageData(1,1)]);
 const prog=(v,f)=>{const p=g.createProgram();for(const [t,s] of[[g.VERTEX_SHADER,v],[g.FRAGMENT_SHADER,f]]){const h=g.createShader(t);g.shaderSource(h,s);g.compileShader(h);if(!g.getShaderParameter(h,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(h));g.attachShader(p,h)}g.linkProgram(p);if(!g.getProgramParameter(p,g.LINK_STATUS))throw Error(g.getProgramInfoLog(p));const u={};const n=g.getProgramParameter(p,g.ACTIVE_UNIFORMS);for(let i=0;i<n;i++){const a=g.getActiveUniform(p,i);u[a.name]=g.getUniformLocation(p,a.name)}return{p,u}};
 const PR={pred:prog(VP.pred,FP.pred),chao:prog(VP.chao,FP.chao),arv:prog(VP.arv,FP.arv),sP:prog(VP.pred,FP.som),sA:prog(VP.arv,FP.som),id:prog(VP.pred,FP.id)};
 /* relevo */
 const N=cena.n,[X0,Z0]=cena.orig,[TW,TH]=cena.tam,rb=new Uint16Array(bin(cena.rel).buffer),rel=Float32Array.from(rb,v=>v/400-40);
 const alt=(x,z)=>{const u=Math.min(N-1.001,Math.max(0,(x-X0)/TW*(N-1))),v=Math.min(N-1.001,Math.max(0,(z-Z0)/TH*(N-1))),i=u|0,j=v|0,a=u-i,b=v-j;return (rel[j*N+i]*(1-a)+rel[j*N+i+1]*a)*(1-b)+(rel[j*N+N+i]*(1-a)+rel[j*N+N+i+1]*a)*b};
 const buf=(t,d,m)=>{const b=g.createBuffer();g.bindBuffer(t,b);g.bufferData(t,d,m||g.STATIC_DRAW);return b};
 const vao=(L,idx)=>{const a=g.createVertexArray();g.bindVertexArray(a);for(const [d,n,loc,st,of,div] of L){g.bindBuffer(g.ARRAY_BUFFER,d);g.enableVertexAttribArray(loc);g.vertexAttribPointer(loc,n,g.FLOAT,false,st*4,of*4);if(div)g.vertexAttribDivisor(loc,1)}if(idx)g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,idx);g.bindVertexArray(null);return a};
 const gv=[],gi=[];for(let j=0;j<N;j++)for(let i=0;i<N;i++){const x=X0+i/(N-1)*TW,z=Z0+j/(N-1)*TH,h=rel[j*N+i],e=8;const n=V3.n([alt(x-e,z)-alt(x+e,z),2*e,alt(x,z-e)-alt(x,z+e)]);gv.push(x,h,z,...n,i/(N-1),j/(N-1));if(i<N-1&&j<N-1){const a=j*N+i;gi.push(a,a+N,a+1,a+1,a+N,a+N+1)}}
 const bg=buf(g.ARRAY_BUFFER,new Float32Array(gv));const vC=vao([[bg,3,0,8,0],[bg,3,1,8,3],[bg,2,2,8,6]],buf(g.ELEMENT_ARRAY_BUFFER,new Uint16Array(gi)));
 /* prédios */
 const B=cena.b,[AW,AH]=cena.atlas||[1,1],pv=[],pi=[];const cor=c=>c[0]*65536+c[1]*256+c[2];let nv=0;
 const vt=(x,z,f,ad,n,tp,u,v,w,i)=>{pv.push(x,z,f,ad,n[0],n[1],n[2],tp,u,v,w,0,i);return nv++};
 B.forEach((b,bi)=>{const [ox,oz,ux,uz,L0,L1]=b.a,vx=-uz*0+0;b.pol=b.p.map(a=>{const r=[];for(let k=0;k<a.length;k+=2)r.push([a[k]/10,a[k+1]/10]);return r});
  let ar=0,cx=0,cz=0;const p0=b.pol[0];for(let k=0,j=p0.length-1;k<p0.length;j=k++){const c=p0[j][0]*p0[k][1]-p0[k][0]*p0[j][1];ar+=c;cx+=(p0[j][0]+p0[k][0])*c;cz+=(p0[j][1]+p0[k][1])*c}b.cx=cx/(3*ar);b.cz=cz/(3*ar);b.area=Math.abs(ar/2);
  /* eixo curto do telhado: perpendicular ao longo, com o sentido do atlas */
  let wx=-uz,wz=ux;{const q=p0[0];let mn=1e9,mx=-1e9;for(const r of p0){const d=(r[0]-ox)*wx+(r[1]-oz)*wz;mn=Math.min(mn,d);mx=Math.max(mx,d)}if(mx+mn<0){wx=-wx;wz=-wz}}
  const at=b.x,uv=(x,z)=>{const s=((x-ox)*ux+(z-oz)*uz)/L0,t=((x-ox)*wx+(z-oz)*wz)/L1;return at?[(at[0]+Math.min(1,Math.max(0,s))*at[2])/AW,(at[1]+Math.min(1,Math.max(0,t))*at[3])/AH]:[-1,0]};
  const cw=cor(b.w),cr=cor(b.c);
  const parede=(p,q,y1,y2,tp)=>{const L=Math.hypot(q[0]-p[0],q[1]-p[1]);if(L<.05)return;return L};
  b.pol.forEach((r,ri)=>{let a=0;for(let k=0,j=r.length-1;k<r.length;j=k++)a+=r[j][0]*r[k][1]-r[k][0]*r[j][1];const s=(a>0?1:-1)*(ri?-1:1);if(b.t)return;for(let k=0;k<r.length;k++){const p=r[k],q=r[(k+1)%r.length],L=Math.hypot(q[0]-p[0],q[1]-p[1]);if(L<.05)continue;const n=[(q[1]-p[1])/L*s,0,-(q[0]-p[0])/L*s],tp=b.k;const i0=vt(...p,0,0,n,tp,0,L,cw,bi),i1=vt(...q,0,0,n,tp,L,L,cw,bi),i2=vt(...q,1,0,n,tp,L,L,cw,bi),i3=vt(...p,1,0,n,tp,0,L,cw,bi);pi.push(i0,i1,i2,i0,i2,i3)}});
  const up=[0,1,0];
  if(!b.t){const all=b.pol.flat(),i0=nv;for(const [x,z] of all){const [u,v]=uv(x,z);vt(x,z,1,0,up,10,u,v,cr,bi)}for(const t of b.f)pi.push(i0+t)}
  else{/* duas águas ou abóbada sobre retângulo */
   const seg=b.t===1?[[0,0],[.5,1],[1,0]]:Array.from({length:11},(_,k)=>{const t=k/10;return [t,Math.sqrt(Math.max(0,1-(2*t-1)**2))]});
   const P=(s,t)=>[ox+ux*L0*s+wx*L1*t,oz+uz*L0*s+wz*L1*t];
   for(let k=0;k<seg.length-1;k++){const [t0,h0]=seg[k],[t1,h1]=seg[k+1],dt=(t1-t0)*L1,dh=(h1-h0)*b.r,l=Math.hypot(dt,dh);const n=[-wx*dh/l,dt/l,-wz*dh/l];const c=[[0,t0,h0],[1,t0,h0],[1,t1,h1],[0,t1,h1]].map(([s,t,h])=>{const q=P(s,t),[u,v]=uv(...q);return vt(...q,1,h*b.r,n,10,u,v,cr,bi)});pi.push(c[0],c[1],c[2],c[0],c[2],c[3]);
    for(const s of[0,1]){const n2=[ux*(s?1:-1),0,uz*(s?1:-1)],a=P(s,t0),e=P(s,t1);const c2=[vt(...a,1,0,n2,9,0,1,cw,bi),vt(...e,1,0,n2,9,1,1,cw,bi),vt(...e,1,h1*b.r,n2,9,1,1,cw,bi),vt(...a,1,h0*b.r,n2,9,0,1,cw,bi)];pi.push(c2[0],c2[1],c2[2],c2[0],c2[2],c2[3])}}
   const r=[P(0,0),P(1,0),P(1,1),P(0,1)],nn=[[-wx,0,-wz],[ux,0,uz],[wx,0,wz],[-ux,0,-uz]];for(let k=0;k<4;k++){const p=r[k],q=r[(k+1)%4],L=Math.hypot(q[0]-p[0],q[1]-p[1]),n=nn[k];const a=vt(...p,0,0,n,b.k,0,L,cw,bi),e=vt(...q,0,0,n,b.k,L,L,cw,bi),f=vt(...q,1,0,n,b.k,L,L,cw,bi),h=vt(...p,1,0,n,b.k,0,L,cw,bi);pi.push(a,e,f,a,f,h)}}
 });
 const bp=buf(g.ARRAY_BUFFER,new Float32Array(pv));const vP=vao([[bp,4,0,13,0],[bp,4,1,13,4],[bp,4,2,13,8],[bp,1,3,13,12]],buf(g.ELEMENT_ARRAY_BUFFER,new Uint32Array(pi)));
 /* árvores */
 const a1=new Uint16Array(bin(cena.arv).buffer),a2=bin(cena.arv2);let nA=a1.length/2;const ta=[],pulo=leve?2:1;for(let k=0;k<nA;k++){const h=a2[k*5]/10;if(leve&&k%2&&h>9)continue;const x=X0+a1[k*2]/4,z=Z0+a1[k*2+1]/4;const e=leve&&h>9?1.32:1;const cr=a2[k*5+2]/255,cg=a2[k*5+3]/255,cb=a2[k*5+4]/255,lm=(cr+cg+cb)/3,am=Math.max(-.12,Math.min(.16,(cr-cb)*.8)),rr=((k*7919)%101)/101-.5,q=Math.min(.36,.17+lm*.34)*(1+rr*.22);const c=[q*(.70+am*2.2+rr*.10),q*(1.06+am*.5),q*(.44-am*.6)];ta.push(x,z,h,a2[k*5+1]/20*e,...c,alt(x,z))}nA=ta.length/8;
 const ct=copa(!leve),bt=buf(g.ARRAY_BUFFER,ct.P),bi2=buf(g.ARRAY_BUFFER,new Float32Array(ta));const vA=vao([[bt,4,0,4,0],[bi2,4,1,8,0,1],[bi2,3,2,8,4,1],[bi2,1,3,8,7,1]],buf(g.ELEMENT_ARRAY_BUFFER,ct.I));
 /* texturas */
 const an=g.getExtension('EXT_texture_filter_anisotropic');const tex=(i,wrapA)=>{const t=g.createTexture();g.bindTexture(g.TEXTURE_2D,t);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,i);g.generateMipmap(g.TEXTURE_2D);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.LINEAR_MIPMAP_LINEAR);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_S,g.CLAMP_TO_EDGE);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_T,g.CLAMP_TO_EDGE);if(wrapA)g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MAX_LOD,2);if(an)g.texParameterf(g.TEXTURE_2D,an.TEXTURE_MAX_ANISOTROPY_EXT,4);return t};
 const tC=tex(iC),tT=tex(iT,1);const est=new Float32Array(B.length*8),tE=g.createTexture();g.bindTexture(g.TEXTURE_2D,tE);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.NEAREST);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MAG_FILTER,g.NEAREST);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_S,g.CLAMP_TO_EDGE);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_T,g.CLAMP_TO_EDGE);
 /* sombra */
 const SM=leve?1536:3072,tS=g.createTexture();g.bindTexture(g.TEXTURE_2D,tS);g.texImage2D(g.TEXTURE_2D,0,g.DEPTH_COMPONENT24,SM,SM,0,g.DEPTH_COMPONENT,g.UNSIGNED_INT,null);for(const [k,v] of[[g.TEXTURE_MIN_FILTER,g.LINEAR],[g.TEXTURE_MAG_FILTER,g.LINEAR],[g.TEXTURE_COMPARE_MODE,g.COMPARE_REF_TO_TEXTURE],[g.TEXTURE_COMPARE_FUNC,g.LEQUAL],[g.TEXTURE_WRAP_S,g.CLAMP_TO_EDGE],[g.TEXTURE_WRAP_T,g.CLAMP_TO_EDGE]])g.texParameteri(g.TEXTURE_2D,k,v);
 const fS=g.createFramebuffer();g.bindFramebuffer(g.FRAMEBUFFER,fS);g.framebufferTexture2D(g.FRAMEBUFFER,g.DEPTH_ATTACHMENT,g.TEXTURE_2D,tS,0);g.drawBuffers([g.NONE]);g.readBuffer(g.NONE);
 const fI=g.createFramebuffer(),tI=g.createTexture(),rI=g.createRenderbuffer();g.bindTexture(g.TEXTURE_2D,tI);g.texImage2D(g.TEXTURE_2D,0,g.RGBA8,1,1,0,g.RGBA,g.UNSIGNED_BYTE,null);g.bindRenderbuffer(g.RENDERBUFFER,rI);g.renderbufferStorage(g.RENDERBUFFER,g.DEPTH_COMPONENT16,1,1);g.bindFramebuffer(g.FRAMEBUFFER,fI);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,tI,0);g.framebufferRenderbuffer(g.FRAMEBUFFER,g.DEPTH_ATTACHMENT,g.RENDERBUFFER,rI);g.bindFramebuffer(g.FRAMEBUFFER,null);
 const som=cena.som||[40,-40,960,820],meio=[som[0],0,som[1]],hs=Math.hypot(som[2],som[3]);const SV=olha([meio[0]+SOL[0]*1500,SOL[1]*1500,meio[2]+SOL[2]*1500],meio,[0,0,-1]),SP=mul(cena.som?orto(-hs,hs,-hs,hs,200,2900):orto(-960,960,-820,820,600,2400),SV);
 const S={W:1,H:1,mix:0,noite:0,sujo:true,VP:null,olho:[0,0,0],alvo:false,cam:{x:90,z:-40,d:1500,yaw:1.05,pit:.62}};
 const liga=(P)=>{g.useProgram(P.p);const u=P.u;u.uSP&&g.uniformMatrix4fv(u.uSP,false,SP);if(u.uEst){g.activeTexture(g.TEXTURE2);g.bindTexture(g.TEXTURE_2D,tE);g.uniform1i(u.uEst,2)}if(u.uSom){g.activeTexture(g.TEXTURE1);g.bindTexture(g.TEXTURE_2D,tS);g.uniform1i(u.uSom,1);g.uniform3fv(u.uSol,SOL);g.uniform1f(u.uTx,1/SM);g.uniform1f(u.uNoite,S.noite)}u.uMix&&g.uniform1f(u.uMix,S.mix);u.uOlho&&g.uniform3fv(u.uOlho,S.olho);u.uAlvo&&g.uniform1f(u.uAlvo,S.alvo?1:0);return u};
 const tT0=(t,u)=>{g.activeTexture(g.TEXTURE0);g.bindTexture(g.TEXTURE_2D,t);g.uniform1i(u.uTel,0)};
 const pinta={ch(P,V){const u=liga(P);g.uniformMatrix4fv(u.uVP,false,V);u.uTel&&tT0(tC,u);g.bindVertexArray(vC);g.drawElements(g.TRIANGLES,gi.length,g.UNSIGNED_SHORT,0)},pr(P,V){const u=liga(P);g.uniformMatrix4fv(u.uVP,false,V);u.uTel&&tT0(tT,u);g.bindVertexArray(vP);g.drawElements(g.TRIANGLES,pi.length,g.UNSIGNED_INT,0)},ar(P,V){const u=liga(P);g.uniformMatrix4fv(u.uVP,false,V);g.bindVertexArray(vA);g.drawElementsInstanced(g.TRIANGLES,ct.I.length,g.UNSIGNED_SHORT,0,nA)}};
 function sombras(){g.activeTexture(g.TEXTURE1);g.bindTexture(g.TEXTURE_2D,null);g.bindFramebuffer(g.FRAMEBUFFER,fS);g.viewport(0,0,SM,SM);g.clear(g.DEPTH_BUFFER_BIT);g.enable(g.POLYGON_OFFSET_FILL);g.polygonOffset(1.5,3);pinta.pr(PR.sP,SP);pinta.ar(PR.sA,SP);g.disable(g.POLYGON_OFFSET_FILL);g.bindFramebuffer(g.FRAMEBUFFER,null)}
 g.enable(g.DEPTH_TEST);g.clearColor(0,0,0,0);
 const camera=()=>{const c=S.cam,t=[c.x,alt(c.x,c.z)+6,c.z];const e=[t[0]+Math.sin(c.yaw)*Math.cos(c.pit)*c.d,t[1]+Math.sin(c.pit)*c.d,t[2]+Math.cos(c.yaw)*Math.cos(c.pit)*c.d];e[1]=Math.max(e[1],alt(e[0],e[2])+8);S.olho=e;const a=S.W/S.H;const f=a<1?.86:.60;S.VP=mul(persp(f,a,Math.max(4,c.d*.03),c.d+3200),olha(e,t,[0,1,0]))};
 const api={S,B,alt,nTri:()=>gi.length/3+pi.length/3+nA*ct.I.length/3,
  estilo(f){B.forEach((b,i)=>{const e=f(b,i);est.set([e.c[0]/255,e.c[1]/255,e.c[2]/255,e.h],i*4);est.set([e.on?1:0,b.z,0,0],(B.length+i)*4);b.H=e.h});g.activeTexture(g.TEXTURE0);g.bindTexture(g.TEXTURE_2D,tE);g.texImage2D(g.TEXTURE_2D,0,g.RGBA32F,B.length,2,0,g.RGBA,g.FLOAT,est)},
  tam(w,h,d){S.W=w;S.H=h;cv.width=Math.round(w*d);cv.height=Math.round(h*d);cv.style.height=h+'px'},
  desenha(){if(g.isContextLost())return;if(S.sujo){sombras();S.sujo=false}camera();g.viewport(0,0,cv.width,cv.height);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);g.enable(g.BLEND);g.blendFunc(g.ONE,g.ONE_MINUS_SRC_ALPHA);pinta.ch(PR.chao,S.VP);g.disable(g.BLEND);pinta.pr(PR.pred,S.VP);pinta.ar(PR.arv,S.VP)},
  tela(x,y,z){const m=S.VP;if(!m)return null;const w=m[3]*x+m[7]*y+m[11]*z+m[15];if(w<=0)return null;return [(m[0]*x+m[4]*y+m[8]*z+m[12])/w*S.W/2+S.W/2,S.H/2-(m[1]*x+m[5]*y+m[9]*z+m[13])/w*S.H/2,w]},
  acha(x,y){if(!S.VP)return -1;/* desenha só o pixel apontado, com o código do prédio */const sx=S.W,sy=S.H,cx=x/S.W*2-1,cy=1-y/S.H*2;const z=new Float32Array([sx,0,0,0,0,sy,0,0,0,0,1,0,-cx*sx,-cy*sy,0,1]);const V=mul(z,S.VP);g.bindFramebuffer(g.FRAMEBUFFER,fI);g.viewport(0,0,1,1);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);pinta.pr(PR.id,V);const o=new Uint8Array(4);g.readPixels(0,0,1,1,g.RGBA,g.UNSIGNED_BYTE,o);g.bindFramebuffer(g.FRAMEBUFFER,null);return o[3]?o[0]+o[1]*256-1:-1},
  fim(){g.getExtension('WEBGL_lose_context')?.loseContext()}};
 return api}
