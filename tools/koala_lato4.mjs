// Optional build tool, run from the root of the add-on. Node.js, no packages.
// Fit a real C64 Koala bitmap to the same static PAL preview used on Desktop.
// One shared black, three local inks per 4 x 8 block, with mild error diffusion.
import {readFileSync,writeFileSync} from 'node:fs'
import {renderMuc, WIDTH, HEIGHT} from '../../omegaterm/desktop/ui/mucsufli.mjs'
const colors='000000 ffffff 753d3d 7bb4b4 7d4488 5c985c 343383 cbcc7c 7c552f 523e00 a76f6f 4e4e4e 767676 9fdb9f 6d6cbc a3a3a3'.split(' ')
  .map(c=>[0,2,4].map(j=>parseInt(c.slice(j,j+2),16)))
function distance(p,q) {
  const r=p[0]-q[0],g=p[1]-q[1],b=p[2]-q[2],y=.299*r+.587*g+.114*b
  return r*r+g*g+b*b+3*y*y
}
function convert(src) {
  const pix=Array.from({length:32000},()=>[0,0,0])
  for(let y=0;y<HEIGHT;y++) for(let x=0;x<WIDTH;x+=2) {
    const i=4*(y*WIDTH+x)
    pix[(8+y)*160+10+x/2]=[0,1,2].map(j=>(src[i+j]+src[i+j+4])/2)
  }
  const out=Buffer.alloc(10003)
  out[1]=0x60
  const cells=[]
  const dist=new Float32Array(16*32)
  for(let cell=0;cell<1000;cell++){
    const start=Math.floor(cell/40)*1280+cell%40*4
    for(let i=0;i<32;i++) {
      const px=pix[start+Math.floor(i/4)*160+i%4]
      for(let j=0;j<16;j++)dist[j*32+i]=distance(px,colors[j])
    }
    let best=Infinity, inks
    for(let a=1;a<14;a++)for(let b=a+1;b<15;b++)for(let c=b+1;c<16;c++){
      let loss=0
      for(let j=0;j<32 && loss<best;j++)
        loss+=Math.min(dist[j],dist[32*a+j],dist[32*b+j],dist[32*c+j])
      if(loss<best){ best=loss; inks=[0,a,b,c] }
    }
    out[8002+cell]=(inks[1]<<4)|inks[2]
    out[9002+cell]=inks[3]
    cells.push(inks)
  }
  for(let y=8;y<192;y++)for(let k=0;k<140;k++){
    const dir=(y&1)?-1:1, x=dir>0 ? 10+k : 149-k, i=y*160+x
    const cell=(y>>3)*40+(x>>2), px=pix[i], inks=cells[cell]
    let err=Infinity, pen=0
    for(let n=0;n<4;n++){
      const d=distance(px,colors[inks[n]])
      if(d<err) {err=d;pen=n}
    }
    out[2+cell*8+(y&7)] |= pen<<(6-2*(x&3))
    for(let j=0;j<3;j++){
      const delta=Math.min(48,Math.max(-48,px[j]-colors[inks[pen]][j]))*.78/16
      pix[i+dir][j]+=7*delta
      pix[i+160-dir][j]+=3*delta
      pix[i+160][j]+=5*delta
      pix[i+160+dir][j]+=delta
    }
  }
  return out
}
for(let n=1;n<=4;n++){
  const base=new URL('../plugins/muc4_data/'+n,import.meta.url)
  writeFileSync(new URL(base.href+'.koa'),convert(renderMuc(readFileSync(new URL(base.href+'.muc')))))
}
