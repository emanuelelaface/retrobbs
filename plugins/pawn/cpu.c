/* Compact 6510 instruction engine for the supplied The Pawn C64 program.
 * Calls into the KERNAL and I/O services are handled by the host. No ROMs.
 * Instruction based, not a cycle-accurate emulator. No shared mutable state.
 */
#include <stdint.h>
#if defined(_WIN32)
#define API __declspec(dllexport)
#else
#define API
#endif
typedef uint8_t u8;
typedef uint16_t u16;
enum { C=1, Z=2, I=4, D=8, B=16, F=32, V=64, N=128 };
typedef struct {
    u8 ram[65536], io[4096], stop[65536];
    uint32_t ticks;
    u16 pc;
    u8 a,x,y,p,s;
} CPU;
static inline u8 read8(CPU *m, u16 t) {
    if ((t & 0xf000)==0xd000 && (m->ram[1]&4) && (m->ram[1]&3)) {
        uint32_t line=(m->ticks/16)%312;
        switch(t){
            case 0xd011: return (m->io[17]&127) | ((line>>1)&128);
            case 0xd012: return line;
            case 0xdc01: return 255;
            case 0xd41b: return m->ticks;
            default: return m->io[t&4095];
        }
    }
    return m->ram[t];
}
static inline void write8(CPU *m, u16 t, u8 d) {
    if ((t & 0xf000)==0xd000 && (m->ram[1]&4) && (m->ram[1]&3))
        m->io[t&4095]=d;
    else m->ram[t]=d;
}
#define RD(t) read8(m,(t))
#define ST(t,d) write8(m,(t),(d))
#define W(t) ((u16)(RD(t)|(RD((t)+1)<<8)))
#define PTR(t) ((u16)(RD(t)|(RD(((t)&0xff00)|((u8)((t)+1)))<<8)))
#define PUSH(r) do { m->ram[0x100+s]=(r); s--; } while(0)
#define POP(r) do { s++; (r)=m->ram[0x100+s]; } while(0)
#define FLAG(f,test) do { if(test) p|=(f); else p&=~(f); } while(0)
#define NZ(r) do { p=(p&~(N|Z))|((r)&N)|((r)?0:Z); } while(0)
#define CMP(r) do { FLAG(C,(r)>=b); NZ((u8)((r)-b)); } while(0)
#define DONE(v) do {m->pc=pc; m->a=a; m->x=x; m->y=y; m->s=s; m->p=p; return v;} while(0)
/* 0 = budget exhausted, 1 = host service, 2 = ROM, 3 = unsupported. */
API int execute(CPU *m, uint32_t budget){
    u16 pc=m->pc,t;
    u8 a=m->a,x=m->x,y=m->y,p=m->p,s=m->s,b,h;
    int v;
    while(budget--){
        if(m->stop[pc]) DONE(1);
        if(pc>=0xe000 && (m->ram[1]&2)) DONE(2);
        m->ticks++;
        u8 opcode=RD(pc);
        pc++;
        switch(opcode) {
            case 0x01: t=PTR((u8)(RD(pc)+x)); pc++; b=RD(t); a|=b; NZ(a); break; /* ORAi */
            case 0x05: t=RD(pc); pc++; b=RD(t); a|=b; NZ(a); break; /* ORAz */
            case 0x06: t=RD(pc); pc++; b=RD(t); FLAG(C,b&128); b<<=1; NZ(b); ST(t,b); break; /* ASLz */
            case 0x08:  PUSH(p|B|F); break; /* PHP */
            case 0x09: t=pc; pc++; b=RD(t); a|=b; NZ(a); break; /* ORA# */
            case 0x0a: b=a; FLAG(C,b&128); b<<=1; NZ(b); a=b; break; /* ASLa */
            case 0x0d: t=W(pc); pc+=2; b=RD(t); a|=b; NZ(a); break; /* ORAw */
            case 0x0e: t=W(pc); pc+=2; b=RD(t); FLAG(C,b&128); b<<=1; NZ(b); ST(t,b); break; /* ASLw */
            case 0x10: b=RD(pc); pc++; if(!(p&N)) pc+=(int8_t)b; break; /* BPLr */
            case 0x11: t=PTR(RD(pc))+y; pc++; b=RD(t); a|=b; NZ(a); break; /* ORAj */
            case 0x15: t=(u8)(RD(pc)+x); pc++; b=RD(t); a|=b; NZ(a); break; /* ORAx */
            case 0x16: t=(u8)(RD(pc)+x); pc++; b=RD(t); FLAG(C,b&128); b<<=1; NZ(b); ST(t,b); break; /* ASLx */
            case 0x18:  p&=~C; break; /* CLC */
            case 0x19: t=W(pc)+y; pc+=2; b=RD(t); a|=b; NZ(a); break; /* ORAY */
            case 0x1d: t=W(pc)+x; pc+=2; b=RD(t); a|=b; NZ(a); break; /* ORAX */
            case 0x1e: t=W(pc)+x; pc+=2; b=RD(t); FLAG(C,b&128); b<<=1; NZ(b); ST(t,b); break; /* ASLX */
            case 0x20: t=W(pc); pc+=2; pc--; PUSH(pc>>8); PUSH(pc); pc=t; break; /* JSRw */
            case 0x21: t=PTR((u8)(RD(pc)+x)); pc++; b=RD(t); a&=b; NZ(a); break; /* ANDi */
            case 0x24: t=RD(pc); pc++; b=RD(t); p=(p&~(V|N))|(b&(V|N)); FLAG(Z,!(a&b)); break; /* BITz */
            case 0x25: t=RD(pc); pc++; b=RD(t); a&=b; NZ(a); break; /* ANDz */
            case 0x26: t=RD(pc); pc++; b=RD(t); h=p&C; FLAG(C,b&128); b=(b<<1)|h; NZ(b); ST(t,b); break; /* ROLz */
            case 0x28:  POP(p); p=(p|F)&~B; break; /* PLP */
            case 0x29: t=pc; pc++; b=RD(t); a&=b; NZ(a); break; /* AND# */
            case 0x2a: b=a; h=p&C; FLAG(C,b&128); b=(b<<1)|h; NZ(b); a=b; break; /* ROLa */
            case 0x2c: t=W(pc); pc+=2; b=RD(t); p=(p&~(V|N))|(b&(V|N)); FLAG(Z,!(a&b)); break; /* BITw */
            case 0x2d: t=W(pc); pc+=2; b=RD(t); a&=b; NZ(a); break; /* ANDw */
            case 0x2e: t=W(pc); pc+=2; b=RD(t); h=p&C; FLAG(C,b&128); b=(b<<1)|h; NZ(b); ST(t,b); break; /* ROLw */
            case 0x30: b=RD(pc); pc++; if(p&N) pc+=(int8_t)b; break; /* BMIr */
            case 0x31: t=PTR(RD(pc))+y; pc++; b=RD(t); a&=b; NZ(a); break; /* ANDj */
            case 0x35: t=(u8)(RD(pc)+x); pc++; b=RD(t); a&=b; NZ(a); break; /* ANDx */
            case 0x36: t=(u8)(RD(pc)+x); pc++; b=RD(t); h=p&C; FLAG(C,b&128); b=(b<<1)|h; NZ(b); ST(t,b); break; /* ROLx */
            case 0x38:  p|=C; break; /* SEC */
            case 0x39: t=W(pc)+y; pc+=2; b=RD(t); a&=b; NZ(a); break; /* ANDY */
            case 0x3d: t=W(pc)+x; pc+=2; b=RD(t); a&=b; NZ(a); break; /* ANDX */
            case 0x3e: t=W(pc)+x; pc+=2; b=RD(t); h=p&C; FLAG(C,b&128); b=(b<<1)|h; NZ(b); ST(t,b); break; /* ROLX */
            case 0x40:  POP(p); POP(b); POP(h); pc=b|(h<<8); break; /* RTI */
            case 0x41: t=PTR((u8)(RD(pc)+x)); pc++; b=RD(t); a^=b; NZ(a); break; /* EORi */
            case 0x45: t=RD(pc); pc++; b=RD(t); a^=b; NZ(a); break; /* EORz */
            case 0x46: t=RD(pc); pc++; b=RD(t); FLAG(C,b&1); b>>=1; NZ(b); ST(t,b); break; /* LSRz */
            case 0x48:  PUSH(a); break; /* PHA */
            case 0x49: t=pc; pc++; b=RD(t); a^=b; NZ(a); break; /* EOR# */
            case 0x4a: b=a; FLAG(C,b&1); b>>=1; NZ(b); a=b; break; /* LSRa */
            case 0x4c: t=W(pc); pc+=2; pc=t; break; /* JMPw */
            case 0x4d: t=W(pc); pc+=2; b=RD(t); a^=b; NZ(a); break; /* EORw */
            case 0x4e: t=W(pc); pc+=2; b=RD(t); FLAG(C,b&1); b>>=1; NZ(b); ST(t,b); break; /* LSRw */
            case 0x50: b=RD(pc); pc++; if(!(p&V)) pc+=(int8_t)b; break; /* BVCr */
            case 0x51: t=PTR(RD(pc))+y; pc++; b=RD(t); a^=b; NZ(a); break; /* EORj */
            case 0x55: t=(u8)(RD(pc)+x); pc++; b=RD(t); a^=b; NZ(a); break; /* EORx */
            case 0x56: t=(u8)(RD(pc)+x); pc++; b=RD(t); FLAG(C,b&1); b>>=1; NZ(b); ST(t,b); break; /* LSRx */
            case 0x58:  p&=~I; break; /* CLI */
            case 0x59: t=W(pc)+y; pc+=2; b=RD(t); a^=b; NZ(a); break; /* EORY */
            case 0x5d: t=W(pc)+x; pc+=2; b=RD(t); a^=b; NZ(a); break; /* EORX */
            case 0x5e: t=W(pc)+x; pc+=2; b=RD(t); FLAG(C,b&1); b>>=1; NZ(b); ST(t,b); break; /* LSRX */
            case 0x60:  POP(b); POP(h); pc=(b|(h<<8))+1; break; /* RTS */
            case 0x61: t=PTR((u8)(RD(pc)+x)); pc++; b=RD(t); if (p&D) { v=(a&15)+(b&15)+(p&C); if(v>9)v+=6; v=(a&240)+(b&240)+v; if(v>=160)v+=96; } else v=a+b+(p&C); FLAG(V,~(a^b)&(a^v)&128); FLAG(C,v>255); a=v; NZ(a); break; /* ADCi */
            case 0x65: t=RD(pc); pc++; b=RD(t); if (p&D) { v=(a&15)+(b&15)+(p&C); if(v>9)v+=6; v=(a&240)+(b&240)+v; if(v>=160)v+=96; } else v=a+b+(p&C); FLAG(V,~(a^b)&(a^v)&128); FLAG(C,v>255); a=v; NZ(a); break; /* ADCz */
            case 0x66: t=RD(pc); pc++; b=RD(t); h=p&C; FLAG(C,b&1); b=(b>>1)|(h<<7); NZ(b); ST(t,b); break; /* RORz */
            case 0x68:  POP(a); NZ(a); break; /* PLA */
            case 0x69: t=pc; pc++; b=RD(t); if (p&D) { v=(a&15)+(b&15)+(p&C); if(v>9)v+=6; v=(a&240)+(b&240)+v; if(v>=160)v+=96; } else v=a+b+(p&C); FLAG(V,~(a^b)&(a^v)&128); FLAG(C,v>255); a=v; NZ(a); break; /* ADC# */
            case 0x6a: b=a; h=p&C; FLAG(C,b&1); b=(b>>1)|(h<<7); NZ(b); a=b; break; /* RORa */
            case 0x6c: t=PTR(W(pc)); pc+=2; pc=t; break; /* JMPp */
            case 0x6d: t=W(pc); pc+=2; b=RD(t); if (p&D) { v=(a&15)+(b&15)+(p&C); if(v>9)v+=6; v=(a&240)+(b&240)+v; if(v>=160)v+=96; } else v=a+b+(p&C); FLAG(V,~(a^b)&(a^v)&128); FLAG(C,v>255); a=v; NZ(a); break; /* ADCw */
            case 0x6e: t=W(pc); pc+=2; b=RD(t); h=p&C; FLAG(C,b&1); b=(b>>1)|(h<<7); NZ(b); ST(t,b); break; /* RORw */
            case 0x70: b=RD(pc); pc++; if(p&V) pc+=(int8_t)b; break; /* BVSr */
            case 0x71: t=PTR(RD(pc))+y; pc++; b=RD(t); if (p&D) { v=(a&15)+(b&15)+(p&C); if(v>9)v+=6; v=(a&240)+(b&240)+v; if(v>=160)v+=96; } else v=a+b+(p&C); FLAG(V,~(a^b)&(a^v)&128); FLAG(C,v>255); a=v; NZ(a); break; /* ADCj */
            case 0x75: t=(u8)(RD(pc)+x); pc++; b=RD(t); if (p&D) { v=(a&15)+(b&15)+(p&C); if(v>9)v+=6; v=(a&240)+(b&240)+v; if(v>=160)v+=96; } else v=a+b+(p&C); FLAG(V,~(a^b)&(a^v)&128); FLAG(C,v>255); a=v; NZ(a); break; /* ADCx */
            case 0x76: t=(u8)(RD(pc)+x); pc++; b=RD(t); h=p&C; FLAG(C,b&1); b=(b>>1)|(h<<7); NZ(b); ST(t,b); break; /* RORx */
            case 0x78:  p|=I; break; /* SEI */
            case 0x79: t=W(pc)+y; pc+=2; b=RD(t); if (p&D) { v=(a&15)+(b&15)+(p&C); if(v>9)v+=6; v=(a&240)+(b&240)+v; if(v>=160)v+=96; } else v=a+b+(p&C); FLAG(V,~(a^b)&(a^v)&128); FLAG(C,v>255); a=v; NZ(a); break; /* ADCY */
            case 0x7d: t=W(pc)+x; pc+=2; b=RD(t); if (p&D) { v=(a&15)+(b&15)+(p&C); if(v>9)v+=6; v=(a&240)+(b&240)+v; if(v>=160)v+=96; } else v=a+b+(p&C); FLAG(V,~(a^b)&(a^v)&128); FLAG(C,v>255); a=v; NZ(a); break; /* ADCX */
            case 0x7e: t=W(pc)+x; pc+=2; b=RD(t); h=p&C; FLAG(C,b&1); b=(b>>1)|(h<<7); NZ(b); ST(t,b); break; /* RORX */
            case 0x81: t=PTR((u8)(RD(pc)+x)); pc++; ST(t,a); break; /* STAi */
            case 0x84: t=RD(pc); pc++; ST(t,y); break; /* STYz */
            case 0x85: t=RD(pc); pc++; ST(t,a); break; /* STAz */
            case 0x86: t=RD(pc); pc++; ST(t,x); break; /* STXz */
            case 0x88:  y--; NZ(y); break; /* DEY */
            case 0x8a:  a=x; NZ(a); break; /* TXA */
            case 0x8c: t=W(pc); pc+=2; ST(t,y); break; /* STYw */
            case 0x8d: t=W(pc); pc+=2; ST(t,a); break; /* STAw */
            case 0x8e: t=W(pc); pc+=2; ST(t,x); break; /* STXw */
            case 0x90: b=RD(pc); pc++; if(!(p&C)) pc+=(int8_t)b; break; /* BCCr */
            case 0x91: t=PTR(RD(pc))+y; pc++; ST(t,a); break; /* STAj */
            case 0x94: t=(u8)(RD(pc)+x); pc++; ST(t,y); break; /* STYx */
            case 0x95: t=(u8)(RD(pc)+x); pc++; ST(t,a); break; /* STAx */
            case 0x96: t=(u8)(RD(pc)+y); pc++; ST(t,x); break; /* STXy */
            case 0x98:  a=y; NZ(a); break; /* TYA */
            case 0x99: t=W(pc)+y; pc+=2; ST(t,a); break; /* STAY */
            case 0x9a:  s=x; break; /* TXS */
            case 0x9d: t=W(pc)+x; pc+=2; ST(t,a); break; /* STAX */
            case 0xa0: t=pc; pc++; b=RD(t); y=b; NZ(y); break; /* LDY# */
            case 0xa1: t=PTR((u8)(RD(pc)+x)); pc++; b=RD(t); a=b; NZ(a); break; /* LDAi */
            case 0xa2: t=pc; pc++; b=RD(t); x=b; NZ(x); break; /* LDX# */
            case 0xa4: t=RD(pc); pc++; b=RD(t); y=b; NZ(y); break; /* LDYz */
            case 0xa5: t=RD(pc); pc++; b=RD(t); a=b; NZ(a); break; /* LDAz */
            case 0xa6: t=RD(pc); pc++; b=RD(t); x=b; NZ(x); break; /* LDXz */
            case 0xa8:  y=a; NZ(y); break; /* TAY */
            case 0xa9: t=pc; pc++; b=RD(t); a=b; NZ(a); break; /* LDA# */
            case 0xaa:  x=a; NZ(x); break; /* TAX */
            case 0xac: t=W(pc); pc+=2; b=RD(t); y=b; NZ(y); break; /* LDYw */
            case 0xad: t=W(pc); pc+=2; b=RD(t); a=b; NZ(a); break; /* LDAw */
            case 0xae: t=W(pc); pc+=2; b=RD(t); x=b; NZ(x); break; /* LDXw */
            case 0xb0: b=RD(pc); pc++; if(p&C) pc+=(int8_t)b; break; /* BCSr */
            case 0xb1: t=PTR(RD(pc))+y; pc++; b=RD(t); a=b; NZ(a); break; /* LDAj */
            case 0xb4: t=(u8)(RD(pc)+x); pc++; b=RD(t); y=b; NZ(y); break; /* LDYx */
            case 0xb5: t=(u8)(RD(pc)+x); pc++; b=RD(t); a=b; NZ(a); break; /* LDAx */
            case 0xb6: t=(u8)(RD(pc)+y); pc++; b=RD(t); x=b; NZ(x); break; /* LDXy */
            case 0xb8:  p&=~V; break; /* CLV */
            case 0xb9: t=W(pc)+y; pc+=2; b=RD(t); a=b; NZ(a); break; /* LDAY */
            case 0xba:  x=s; NZ(x); break; /* TSX */
            case 0xbc: t=W(pc)+x; pc+=2; b=RD(t); y=b; NZ(y); break; /* LDYX */
            case 0xbd: t=W(pc)+x; pc+=2; b=RD(t); a=b; NZ(a); break; /* LDAX */
            case 0xbe: t=W(pc)+y; pc+=2; b=RD(t); x=b; NZ(x); break; /* LDXY */
            case 0xc0: t=pc; pc++; b=RD(t); CMP(y); break; /* CPY# */
            case 0xc1: t=PTR((u8)(RD(pc)+x)); pc++; b=RD(t); CMP(a); break; /* CMPi */
            case 0xc4: t=RD(pc); pc++; b=RD(t); CMP(y); break; /* CPYz */
            case 0xc5: t=RD(pc); pc++; b=RD(t); CMP(a); break; /* CMPz */
            case 0xc6: t=RD(pc); pc++; b=RD(t); b--; NZ(b); ST(t,b); break; /* DECz */
            case 0xc8:  y++; NZ(y); break; /* INY */
            case 0xc9: t=pc; pc++; b=RD(t); CMP(a); break; /* CMP# */
            case 0xca:  x--; NZ(x); break; /* DEX */
            case 0xcc: t=W(pc); pc+=2; b=RD(t); CMP(y); break; /* CPYw */
            case 0xcd: t=W(pc); pc+=2; b=RD(t); CMP(a); break; /* CMPw */
            case 0xce: t=W(pc); pc+=2; b=RD(t); b--; NZ(b); ST(t,b); break; /* DECw */
            case 0xd0: b=RD(pc); pc++; if(!(p&Z)) pc+=(int8_t)b; break; /* BNEr */
            case 0xd1: t=PTR(RD(pc))+y; pc++; b=RD(t); CMP(a); break; /* CMPj */
            case 0xd5: t=(u8)(RD(pc)+x); pc++; b=RD(t); CMP(a); break; /* CMPx */
            case 0xd6: t=(u8)(RD(pc)+x); pc++; b=RD(t); b--; NZ(b); ST(t,b); break; /* DECx */
            case 0xd8:  p&=~D; break; /* CLD */
            case 0xd9: t=W(pc)+y; pc+=2; b=RD(t); CMP(a); break; /* CMPY */
            case 0xdd: t=W(pc)+x; pc+=2; b=RD(t); CMP(a); break; /* CMPX */
            case 0xde: t=W(pc)+x; pc+=2; b=RD(t); b--; NZ(b); ST(t,b); break; /* DECX */
            case 0xe0: t=pc; pc++; b=RD(t); CMP(x); break; /* CPX# */
            case 0xe1: t=PTR((u8)(RD(pc)+x)); pc++; b=RD(t); v=a-b-1+(p&C); FLAG(V,(a^b)&(a^v)&128); if(p&D){ int lo=(a&15)-(b&15)-1+(p&C); if(lo<0)v-=6; if(v<0)v-=96; } FLAG(C,v>=0); a=v; NZ(a); break; /* SBCi */
            case 0xe4: t=RD(pc); pc++; b=RD(t); CMP(x); break; /* CPXz */
            case 0xe5: t=RD(pc); pc++; b=RD(t); v=a-b-1+(p&C); FLAG(V,(a^b)&(a^v)&128); if(p&D){ int lo=(a&15)-(b&15)-1+(p&C); if(lo<0)v-=6; if(v<0)v-=96; } FLAG(C,v>=0); a=v; NZ(a); break; /* SBCz */
            case 0xe6: t=RD(pc); pc++; b=RD(t); b++; NZ(b); ST(t,b); break; /* INCz */
            case 0xe8:  x++; NZ(x); break; /* INX */
            case 0xe9: t=pc; pc++; b=RD(t); v=a-b-1+(p&C); FLAG(V,(a^b)&(a^v)&128); if(p&D){ int lo=(a&15)-(b&15)-1+(p&C); if(lo<0)v-=6; if(v<0)v-=96; } FLAG(C,v>=0); a=v; NZ(a); break; /* SBC# */
            case 0xea:   break; /* NOP */
            case 0xec: t=W(pc); pc+=2; b=RD(t); CMP(x); break; /* CPXw */
            case 0xed: t=W(pc); pc+=2; b=RD(t); v=a-b-1+(p&C); FLAG(V,(a^b)&(a^v)&128); if(p&D){ int lo=(a&15)-(b&15)-1+(p&C); if(lo<0)v-=6; if(v<0)v-=96; } FLAG(C,v>=0); a=v; NZ(a); break; /* SBCw */
            case 0xee: t=W(pc); pc+=2; b=RD(t); b++; NZ(b); ST(t,b); break; /* INCw */
            case 0xf0: b=RD(pc); pc++; if(p&Z) pc+=(int8_t)b; break; /* BEQr */
            case 0xf1: t=PTR(RD(pc))+y; pc++; b=RD(t); v=a-b-1+(p&C); FLAG(V,(a^b)&(a^v)&128); if(p&D){ int lo=(a&15)-(b&15)-1+(p&C); if(lo<0)v-=6; if(v<0)v-=96; } FLAG(C,v>=0); a=v; NZ(a); break; /* SBCj */
            case 0xf5: t=(u8)(RD(pc)+x); pc++; b=RD(t); v=a-b-1+(p&C); FLAG(V,(a^b)&(a^v)&128); if(p&D){ int lo=(a&15)-(b&15)-1+(p&C); if(lo<0)v-=6; if(v<0)v-=96; } FLAG(C,v>=0); a=v; NZ(a); break; /* SBCx */
            case 0xf6: t=(u8)(RD(pc)+x); pc++; b=RD(t); b++; NZ(b); ST(t,b); break; /* INCx */
            case 0xf8:  p|=D; break; /* SED */
            case 0xf9: t=W(pc)+y; pc+=2; b=RD(t); v=a-b-1+(p&C); FLAG(V,(a^b)&(a^v)&128); if(p&D){ int lo=(a&15)-(b&15)-1+(p&C); if(lo<0)v-=6; if(v<0)v-=96; } FLAG(C,v>=0); a=v; NZ(a); break; /* SBCY */
            case 0xfd: t=W(pc)+x; pc+=2; b=RD(t); v=a-b-1+(p&C); FLAG(V,(a^b)&(a^v)&128); if(p&D){ int lo=(a&15)-(b&15)-1+(p&C); if(lo<0)v-=6; if(v<0)v-=96; } FLAG(C,v>=0); a=v; NZ(a); break; /* SBCX */
            case 0xfe: t=W(pc)+x; pc+=2; b=RD(t); b++; NZ(b); ST(t,b); break; /* INCX */
            case 0xc3: t=PTR((u8)(RD(pc)+x)); pc++; b=RD(t)-1; ST(t,b); CMP(a); break; /* DCP */
            default: pc--; DONE(3);
        }
    }
    DONE(0);
}
