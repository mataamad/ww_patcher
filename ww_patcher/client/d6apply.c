/* d6apply.c -- apply a ww_patcher manifest to a pristine deep6.exe (no assembler, byte edits only).
 *
 * This is the native counterpart of ww_patcher/apply_manifest.py -- KEEP THE TWO IN LOCK STEP.
 * Deliberately plain C89 with only <stdio/stdlib/string.h> so it builds on MSVC (dev/test, Win11)
 * AND on OpenWatcom / old MinGW for the shipping Win98/XP binary.
 *
 * NOTE ON THE NAME: must NOT contain "patch"/"setup"/"install"/"update" -- Windows "installer
 * detection" auto-elevates un-manifested 32-bit exes with those keywords (breaks the nsExec launch).
 * We also embed an asInvoker manifest at link time (see build.ps1) as belt-and-suspenders.
 *
 *   d6apply <manifest.bin> <src.exe> <dst.exe> <feature-mask>
 *
 * src must be a pristine GOG 1.0b hotfix2 deep6.exe (length + sha256 + per-edit old-byte checks all
 * gate it). feature-mask is an integer bitmask (bit i = i-th feature, order per the manifest); 0x7f =
 * the first seven. Exit 0 on success, non-zero with a message on any failure. Writes dst only on success.
 *
 * Manifest format (little-endian) -- see ww_patcher/emit_manifest.py for the writer:
 *   "WWPM"; u16 ver; u32 out_len; u32 base_len; u8 base_sha[32];
 *   u16 n_always; u16 n_features; u16 n_dispatchers
 *   always: edit[n_always]
 *   feature[n_features]:  u8 name_len; char name[]; u8 bit; u16 n_edits; edit[]
 *   dispatcher[n_disp]:   u8 name_len; char name[]; u8 contrib_mask; u16 n_hooks; edit[];
 *                         u8 n_contrib; u8 contrib_bit[]; u16 n_variants;
 *                         variant[]: u8 submask; u32 off; u16 len; u8 blob[len]
 *   edit := u32 off; u16 len; u8 flags(bit0=assert old); [old[len] if assert]; new[len]
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef unsigned char u8;
typedef unsigned int  u32;   /* 32-bit on every target we care about */

/* ------------------------------------------------------------------ SHA-256 (public domain) */
typedef struct { u32 s[8]; unsigned long long n; u8 buf[64]; unsigned len; } Sha;
static u32 ror(u32 x, int r){ return (x>>r)|(x<<(32-r)); }
static void sha_blk(Sha*c, const u8*p){
    static const u32 K[64]={
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
    u32 w[64], a,b,cc,d,e,f,g,h,t1,t2; int i;
    for(i=0;i<16;i++) w[i]=(p[i*4]<<24)|(p[i*4+1]<<16)|(p[i*4+2]<<8)|p[i*4+3];
    for(i=16;i<64;i++){ u32 s0=ror(w[i-15],7)^ror(w[i-15],18)^(w[i-15]>>3);
        u32 s1=ror(w[i-2],17)^ror(w[i-2],19)^(w[i-2]>>10); w[i]=w[i-16]+s0+w[i-7]+s1; }
    a=c->s[0];b=c->s[1];cc=c->s[2];d=c->s[3];e=c->s[4];f=c->s[5];g=c->s[6];h=c->s[7];
    for(i=0;i<64;i++){ u32 S1=ror(e,6)^ror(e,11)^ror(e,25), ch=(e&f)^((~e)&g);
        t1=h+S1+ch+K[i]+w[i]; { u32 S0=ror(a,2)^ror(a,13)^ror(a,22), mj=(a&b)^(a&cc)^(b&cc);
        t2=S0+mj; } h=g;g=f;f=e;e=d+t1;d=cc;cc=b;b=a;a=t1+t2; }
    c->s[0]+=a;c->s[1]+=b;c->s[2]+=cc;c->s[3]+=d;c->s[4]+=e;c->s[5]+=f;c->s[6]+=g;c->s[7]+=h;
}
static void sha_init(Sha*c){ c->s[0]=0x6a09e667;c->s[1]=0xbb67ae85;c->s[2]=0x3c6ef372;
    c->s[3]=0xa54ff53a;c->s[4]=0x510e527f;c->s[5]=0x9b05688c;c->s[6]=0x1f83d9ab;c->s[7]=0x5be0cd19;
    c->n=0;c->len=0; }
static void sha_upd(Sha*c, const u8*p, unsigned n){ unsigned i;
    for(i=0;i<n;i++){ c->buf[c->len++]=p[i]; c->n++; if(c->len==64){ sha_blk(c,c->buf); c->len=0; } } }
static void sha_fin(Sha*c, u8*out){ unsigned long long bits=c->n*8ULL; u8 pad=0x80; int i;
    sha_upd(c,&pad,1); pad=0; while(c->len!=56) sha_upd(c,&pad,1);
    for(i=7;i>=0;i--){ u8 b=(u8)(bits>>(i*8)); sha_upd(c,&b,1); }
    for(i=0;i<8;i++){ out[i*4]=(u8)(c->s[i]>>24);out[i*4+1]=(u8)(c->s[i]>>16);
        out[i*4+2]=(u8)(c->s[i]>>8);out[i*4+3]=(u8)c->s[i]; } }

/* ------------------------------------------------------------------ manifest cursor */
static const u8 *g_end;
static int g_err;
static u32  cur_u8 (const u8**p){ if(*p+1> g_end){g_err=1;return 0;} return *(*p)++; }
static u32  cur_u16(const u8**p){ u32 v; if(*p+2> g_end){g_err=1;return 0;} v=(*p)[0]|((*p)[1]<<8); *p+=2; return v; }
static u32  cur_u32(const u8**p){ u32 v; if(*p+4> g_end){g_err=1;return 0;} v=(*p)[0]|((*p)[1]<<8)|((*p)[2]<<16)|((u32)(*p)[3]<<24); *p+=4; return v; }
static const u8* cur_bytes(const u8**p, u32 n){ const u8*r; if(*p+n> g_end){g_err=1;return 0;} r=*p; *p+=n; return r; }

/* apply-or-skip one edit; returns 0 on success (or when not applying), non-zero on assert failure */
static int edit(const u8**p, u8*out, u32 out_len, int apply){
    u32 off=cur_u32(p), len=cur_u16(p), flags=cur_u8(p); const u8 *old=0, *neu;
    if(flags&1) old=cur_bytes(p,len);
    neu=cur_bytes(p,len);
    if(g_err) return 2;
    if(!apply) return 0;
    if((unsigned long)off+len > out_len){ fprintf(stderr,"edit out of range @0x%lx\n",(unsigned long)off); return 3; }
    if(old && memcmp(out+off, old, len)!=0){
        fprintf(stderr,"base mismatch @0x%lx (not a pristine GOG 1.0b hotfix2 deep6.exe?)\n",(unsigned long)off);
        return 4;
    }
    memcpy(out+off, neu, len);
    return 0;
}

static u8* read_file(const char*path, long*n){
    FILE*f=fopen(path,"rb"); u8*b; long sz;
    if(!f){ fprintf(stderr,"cannot open %s\n",path); return 0; }
    fseek(f,0,SEEK_END); sz=ftell(f); fseek(f,0,SEEK_SET);
    b=(u8*)malloc(sz); if(!b){ fclose(f); fprintf(stderr,"oom\n"); return 0; }
    if(fread(b,1,sz,f)!=(size_t)sz){ fclose(f); free(b); fprintf(stderr,"short read %s\n",path); return 0; }
    fclose(f); *n=sz; return b;
}

int main(int argc, char**argv){
    long mlen, blen; u8 *man, *base, *out, digest[32];
    const u8 *p; u32 ver, out_len, base_len, sel, i, na, nf, nd;
    const u8 *base_sha; Sha sh;
    if(argc!=5){ fprintf(stderr,"usage: d6apply <manifest> <src.exe> <dst.exe> <mask>\n"); return 1; }
    sel=(u32)strtoul(argv[4],0,0);

    man=read_file(argv[1],&mlen); if(!man) return 2;
    g_end=man+mlen; p=man; g_err=0;
    if(mlen<14 || memcmp(p,"WWPM",4)!=0){ fprintf(stderr,"bad manifest\n"); return 2; }
    p+=4; ver=cur_u16(&p); out_len=cur_u32(&p); base_len=cur_u32(&p); base_sha=cur_bytes(&p,32);
    (void)ver;

    base=read_file(argv[2],&blen); if(!base){ return 3; }
    if((u32)blen!=base_len){ fprintf(stderr,"src length %ld != expected %lu\n",blen,(unsigned long)base_len); return 3; }
    sha_init(&sh); sha_upd(&sh,base,(unsigned)blen); sha_fin(&sh,digest);
    if(memcmp(digest,base_sha,32)!=0){ fprintf(stderr,"src is not GOG 1.0b hotfix2 (sha mismatch)\n"); return 3; }

    out=(u8*)calloc(out_len,1); if(!out){ fprintf(stderr,"oom\n"); return 4; }
    memcpy(out, base, base_len);

    na=cur_u16(&p); nf=cur_u16(&p); nd=cur_u16(&p);
    for(i=0;i<na;i++){ if(edit(&p,out,out_len,1)) return 5; }
    for(i=0;i<nf;i++){
        u32 nl=cur_u8(&p), bit, ne, j; const u8*name=cur_bytes(&p,nl); int on;
        bit=cur_u8(&p); ne=cur_u16(&p); (void)name;
        on=(sel>>bit)&1;
        for(j=0;j<ne;j++){ if(edit(&p,out,out_len,on)) return 5; }
    }
    for(i=0;i<nd;i++){
        u32 nl=cur_u8(&p), cmask, nh, nc, nv, j, submask=0; const u8*name=cur_bytes(&p,nl);
        const u8 *contrib; int active;
        cmask=cur_u8(&p); (void)name;
        active=(sel & cmask)!=0;
        nh=cur_u16(&p);
        for(j=0;j<nh;j++){ if(edit(&p,out,out_len,active)) return 5; }
        nc=cur_u8(&p); contrib=cur_bytes(&p,nc);
        for(j=0;j<nc;j++){ if((sel>>contrib[j])&1) submask|=(1u<<j); }
        nv=cur_u16(&p);
        for(j=0;j<nv;j++){
            u32 sm=cur_u8(&p), off=cur_u32(&p), len=cur_u16(&p); const u8*blob=cur_bytes(&p,len);
            if(g_err){ fprintf(stderr,"manifest truncated\n"); return 2; }
            if(active && sm==submask){
                if((unsigned long)off+len>out_len){ fprintf(stderr,"variant oob\n"); return 5; }
                memcpy(out+off, blob, len);
            }
        }
    }
    if(g_err){ fprintf(stderr,"manifest truncated\n"); return 2; }

    { FILE*f=fopen(argv[3],"wb");
      if(!f){ fprintf(stderr,"cannot write %s\n",argv[3]); return 6; }
      if(fwrite(out,1,out_len,f)!=(size_t)out_len){ fclose(f); fprintf(stderr,"short write\n"); return 6; }
      fclose(f); }
    printf("patched %s -> %s  (mask 0x%02lx, %lu bytes)\n", argv[2], argv[3],
           (unsigned long)sel, (unsigned long)out_len);
    free(man); free(base); free(out);
    return 0;
}
