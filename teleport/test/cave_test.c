/* loads the patched exe image at 0x400000 and runs the real cave bytes with engine calls stubbed */
#include <windows.h>
#include <stdio.h>
#include <string.h>
#define D(a) (*(volatile int*)(a))
#define F(a) (*(volatile float*)(a))
#define W(a) (*(volatile short*)(a))
#define B(a) (*(volatile unsigned char*)(a))
static int fails; static char lg[8192];
static void L(const char*f,...){va_list v;va_start(v,f);vsprintf(lg+strlen(lg),f,v);va_end(v);}
#define CHECK(c,m) do{ if(!(c)){fails++;printf("FAIL %s\n",m);} else printf("ok   %s\n",m);}while(0)
static int keyF7,keyF11,keyF12;
static SHORT __stdcall gaks(int vk){return (vk==0x76&&keyF7)||(vk==0x7A&&keyF11)||(vk==0x7B&&keyF12)?(SHORT)0x8001:0;}
static void __cdecl r_poll(void){L("NSS;");}
static void __cdecl r_load(void){L("LOAD;"); D(0x5D27DC)=D(0x5D27E0);}
static void __cdecl r_entry(int eax){L("ENTRY(p%d,gate%d);",eax,D(0x5D792C));}
static void __cdecl r_move(int eax,float*edx){L("MOVE(%d:%.0f,%.0f,%.0f);",eax,edx[0],edx[1],edx[2]);}
static int __cdecl r_width(int eax,char*edx){L("W(%d,%s);",eax,edx);return 100;}
static void __cdecl r_text(int eax,char*edx,int ebx,int ecx,int col){L("TXT(%d,%s,%d,%d,%d);",eax,edx,ebx,ecx,col);}
/* stubs clobber ecx/edx-free regs like Watcom would not: Watcom callees preserve all but eax */
#define STUB0(n,r) __declspec(naked) static void n(void){__asm{pushad} __asm{call r} __asm{popad} __asm{ret}}
STUB0(s_poll,r_poll) STUB0(s_load,r_load)
__declspec(naked) static void s_entry(void){__asm{pushad
 push eax
 call r_entry
 add esp,4
 popad
 mov eax,0xDEAD
 ret}}
__declspec(naked) static void s_move(void){__asm{pushad
 push edx
 push eax
 call r_move
 add esp,8
 popad
 mov eax,0xDEAD
 ret}}
__declspec(naked) static void s_width(void){__asm{push ecx
 push edx
 push edx
 push eax
 call r_width
 add esp,8
 pop edx
 pop ecx
 ret}}
__declspec(naked) static void s_text(void){__asm{pushad
 mov esi,[esp+36]
 push esi
 push ecx
 push ebx
 push edx
 push eax
 call r_text
 add esp,20
 popad
 ret 4}}
static char dbg[8192];
static void __cdecl s_log(const char*f,...){va_list v;va_start(v,f);vsprintf(dbg+strlen(dbg),f,v);va_end(v);strcat(dbg,"\n");}
static void __cdecl r_face(int eax){L("FACE(%d,%.0f);",(eax-0x628370)/0x2A8,F(eax+0x20));}
static void __cdecl r_remove(int eax){L("REMOVE(%d);",eax);W(0x628378+eax*0x2A8)=0;}
__declspec(naked) static void s_face(void){__asm{pushad
 push eax
 call r_face
 add esp,4
 popad
 ret}}
__declspec(naked) static void s_remove(void){__asm{pushad
 push eax
 call r_remove
 add esp,4
 popad
 ret}}
/* stands in for the rest of the movement routine: records the height it sees, lands on `got` */
static float got[3],seen;static int hitcode,ent;
static void __cdecl r_coll(int*p){seen=F(0x6283CC+ent*0x2A8);memcpy((void*)(0x628380+ent*0x2A8),got,12);p[10]=hitcode;}
__declspec(naked) static void s_coll(void){__asm{push ebp
 push eax
 call r_coll
 add esp,4
 mov eax,0xBEEF
 pop ebp
 pop edi
 pop esi
 pop edx
 pop ecx
 pop ebx
 ret}}
static int mv[11];static unsigned char gobj[0x100];static unsigned coll=0x52B014;
static int mregs[7],mesp;
static void step(float dx,float gx){ /* want +dx, actually move +gx */
 float o[3]={96000,-20000,214000};memcpy(mv,o,12);mv[3]=(int)gobj;D(gobj+0x70)=0x20000000|ent;mv[10]=0;
 F(0x628380+ent*0x2A8)=o[0]+dx;F(0x628384+ent*0x2A8)=o[1];F(0x628388+ent*0x2A8)=o[2];got[0]=o[0]+gx;got[1]=o[1];got[2]=o[2];dbg[0]=0;
 __asm{ pushad
 mov eax,offset mv
 mov ebx,0x22222222
 mov ecx,0x33333333
 mov edx,0x44444444
 mov esi,0x55555555
 mov edi,0x66666666
 mov mesp,esp
 call dword ptr [coll]
 mov mregs,eax
 mov mregs+4,ebx
 mov mregs+8,ecx
 mov mregs+12,edx
 mov mregs+16,esi
 mov mregs+20,edi
 sub mesp,esp
 popad }
 if(!(mregs[0]==0xBEEF&&mregs[1]==0x22222222&&mregs[2]==0x33333333&&mregs[3]==0x44444444&&mregs[4]==0x55555555&&mregs[5]==0x66666666&&mesp==0)){fails++;printf("FAIL regs/stack after movement\n");}
 {unsigned short sw;__asm{fnstsw sw} if(sw&0x3800){fails++;printf("FAIL fpu stack\n");}}}
static void jmpto(unsigned a,void*f){B(a)=0xE9;D(a+1)=(int)f-(int)(a+5);}
static int tgt(unsigned site){return site+5+D(site+1);}
static int r_[8],espd;
static int g_t;
static void run(unsigned t){ g_t=t; __asm{ pushad
 mov eax,0x11111111
 mov ebx,0x22222222
 mov ecx,0x33333333
 mov edx,0x44444444
 mov esi,0x55555555
 mov edi,0x66666666
 mov ebp,0x77777777
 mov espd,esp
 call dword ptr ds:[g_t]
 mov r_,eax
 mov r_+4,ebx
 mov r_+8,ecx
 mov r_+12,edx
 mov r_+16,esi
 mov r_+20,edi
 mov r_+24,ebp
 sub espd,esp
 popad }}
static int regs(void){return r_[0]==0x11111111&&r_[1]==0x22222222&&r_[2]==0x33333333&&r_[3]==0x44444444&&r_[4]==0x55555555&&r_[5]==0x66666666&&r_[6]==0x77777777&&espd==0;}
static unsigned poll,arrive,render,table;
static void tick(int f7,int f11){keyF7=f7;keyF11=f11;lg[0]=0;run(poll);if(!regs()){fails++;printf("FAIL regs/stack after poll\n");}}
static void press(int go){tick(!go,go);char s[8192];strcpy(s,lg);tick(0,0);strcpy(lg,s);}
static void party(void){int i;for(i=0;i<6;i++){W(0x628378+i*0x2A8)=i<4;D(0x65F180+i*4)=i;D(0x6285E2+i*0x2A8)=0xFFFF0000;F(0x628380+i*0x2A8)=1;F(0x628384+i*0x2A8)=2;F(0x628388+i*0x2A8)=3;}D(0x6B729C)=4;}
static int clean; /* v3: height fix without logging */
int main(int c,char**v){
 FILE*f=fopen(v[1],"rb");static unsigned char b[16<<20];int n=(int)fread(b,1,sizeof b,f),i,pe=D(b+0x3c),ns=W(b+pe+6);unsigned char*s=b+pe+24+W(b+pe+20);
 unsigned hi=0;setvbuf(stdout,0,_IONBF,0);
 for(i=0;i<ns;i++){unsigned e=D(s+i*40+12)+max(D(s+i*40+8),D(s+i*40+16));if(e>hi)hi=e;}
 if(c<5){ /* parent: reserve the image range in a suspended child before anything else can take it */
  STARTUPINFOA si={sizeof si};PROCESS_INFORMATION pi;char cl[1024];DWORD rc=9;void*q;sprintf(cl,"\"%s\" \"%s\" %s %s child",v[0],v[1],v[2],v[3]);
  if(!CreateProcessA(0,cl,0,0,1,CREATE_SUSPENDED,0,0,&si,&pi)){printf("spawn fail\n");return 3;}
  q=VirtualAllocEx(pi.hProcess,(void*)0x400000,(hi+0xffff)&~0xffff,MEM_RESERVE|MEM_COMMIT,PAGE_EXECUTE_READWRITE);
  if(!q){printf("alloc fail %d\n",GetLastError());TerminateProcess(pi.hProcess,1);return 2;}
  ResumeThread(pi.hThread);if(WaitForSingleObject(pi.hProcess,15000)){TerminateProcess(pi.hProcess,1);printf("child timeout\n");}GetExitCodeProcess(pi.hProcess,&rc);printf("child rc %x\n",rc);return rc;}
 for(i=0;i<ns;i++)memcpy((void*)(0x400000+D(s+i*40+12)),b+D(s+i*40+20),D(s+i*40+16));
 poll=tgt(0x49492A);arrive=tgt(0x49416E);sscanf(v[2],"%x",&render);sscanf(v[3],"%x",&table);
 printf("poll %x arrive %x render %x\n",poll,arrive,render);
 jmpto(0x4943B0,s_poll);jmpto(0x483038,s_load);jmpto(0x489EF8,s_entry);jmpto(0x4DF578,s_move);jmpto(0x424DCC,s_width);jmpto(0x425114,s_text);jmpto(0x5A9A30,s_log);jmpto(0x49500C,s_face);jmpto(0x4A4138,s_remove);jmpto(0x52B019,s_coll);D(0xD8032C)=(int)gaks;
 party();D(0x5D21CC)=4;B(0x5D218F)=0;D(0x617980)=77;D(0x5D792C)=5;D(0x5D27DC)=D(0x5D27E0)=2;D(0x6B72AC)=0;
 static unsigned char bsp[0x11900];F(bsp+0x118EC)=100000;F(bsp+0x118F0)=-500;F(bsp+0x118F4)=200000;D(0x605170)=0;D(0x605174)=(int)bsp;
 tick(0,0);CHECK(!strcmp(lg,"NSS;"),"idle: only the original call runs");clean=!strcmp(dbg,"D6T teleport-v4 live\n");CHECK(clean||!strcmp(dbg,"D6T teleport-v2 live\n"),"version marker logged");tick(0,0);CHECK(strlen(dbg)==21,"marker only once");
 press(0);CHECK(!strcmp(lg,"NSS;"),"F7 picks only, no move");
 lg[0]=0;run(render);printf("     %s\n",lg);CHECK(regs()&&strstr(lg,"SERPENT TEMPLE - BEFORE THE TIGHT SPOT,409,425,15"),"name drawn, regs/stack ok");CHECK(D(0x617974)==1,"screen marked dirty");
 press(1);printf("     %s\n",lg);CHECK(!strcmp(lg,"FACE(0,512);MOVE(0:39520,-27252,213824);FACE(1,512);MOVE(1:39520,-27252,213824);FACE(2,512);MOVE(2:39520,-27252,213824);FACE(3,512);MOVE(3:39520,-27252,213824);NSS;")&&F(0x6281E4+36)==512,"same map spot: 4 party members, world coords, facing");
 tick(0,1);tick(0,1);CHECK(!strcmp(lg,"NSS;"),"held F11 fires once");tick(0,0);
 D(0x6285E2+2*0x2A8)=9<<16;press(1);CHECK(strstr(lg,"MOVE(9:")&&!strstr(lg,"MOVE(2:"),"mounted member: moves the mount");party();
 press(0);press(0);press(1);printf("     %s\n",lg);CHECK(!strcmp(lg,"ENTRY(p77,gate0);NSS;")&&D(0x5D792C)==5&&D(0x5D27C0)==1,"same map entrance; gate global restored");
 press(0);press(0);tick(0,1);CHECK(!strcmp(lg,"NSS;")&&D(0x5D27E0)==11&&D(0x5D27E4)==-1&&D(0x5D27E8)==-1,"other map: travel requested, nothing moved yet");
 lg[0]=0;run(arrive);CHECK(regs(),"arrive regs/stack");CHECK(!strcmp(lg,"LOAD;"),"map load runs first");
 printf("     arrival pos %.0f %.0f %.0f\n",F(0x628380),F(0x628384),F(0x628388));
 CHECK(F(0x628380)==0x5D800&&F(0x628384)==0x400&&F(0x628388)==0x6400&&F(0x628380+3*0x2A8)==0x5D800&&F(0x628380+4*0x2A8)==1,"party at map 11 entrance (real entrance table), empty slots untouched");
 tick(0,0);CHECK(!strcmp(lg,"ENTRY(p77,gate1);NSS;"),"first frame after: entrance placement");tick(0,0);CHECK(!strcmp(lg,"NSS;"),"then back to idle");
 for(i=0;i<14;i++)press(0);CHECK(D(table-0x30+4)==0,"list wraps to the first entry");
 tick(0,1);CHECK(D(0x5D27E0)==2,"cross-map dungeon spot requested");lg[0]=0;run(arrive);CHECK(F(0x628380)==39520&&F(0x628384)==-27252&&F(0x628388)==213824,"party placed in the dungeon before grid insert");
 tick(0,0);CHECK(strstr(lg,"MOVE(3:39520")!=0,"first frame after: portal mover");
 tick(0,0);party();D(0x5D27E0)=3;lg[0]=0;run(arrive);CHECK(!strcmp(lg,"LOAD;")&&F(0x628380)==1&&regs(),"normal map travel untouched");
 D(0x5D27DC)=2;D(0x6B50C0)=0x21;press(1);CHECK(!strcmp(lg,"NSS;"),"talk mode: refused");lg[0]=0;run(render);CHECK(strstr(lg,"LEAVE TALK MODE FIRST")!=0,"talk mode: message");D(0x6B50C0)=0;
 D(0x5D21CC)=9;press(1);CHECK(!strcmp(lg,"NSS;"),"not adventuring: ignored");D(0x5D21CC)=4;B(0x5D218F)=1;press(1);CHECK(!strcmp(lg,"NSS;"),"network: ignored");
 {int k;for(k=0;k<400;k++){lg[0]=0;run(render);}CHECK(lg[0]==0,"message goes away");}
 party();D(0x5D280C)=12;D(0x5D27DC)=2;B(0x5D218F)=0;D(0x5D21CC)=4;
 for(i=6;i<12;i++){W(0x628378+i*0x2A8)=1;D(0x628370+i*0x2A8)=D(0x628374+i*0x2A8)=1;D(0x628488+i*0x2A8)=0;F(0x628380+i*0x2A8)=500;F(0x628384+i*0x2A8)=0;F(0x628388+i*0x2A8)=-500;W(0x62857A+i*0x2A8)=0;}
 F(0x628380+7*0x2A8)=99999;D(0x628488+8*0x2A8)=5;W(0x628378+9*0x2A8)=0;W(0x62857A+10*0x2A8)=5;
 dbg[0]=0;keyF12=1;tick(0,0);printf("     %s\n",lg);CHECK(!strcmp(lg,"REMOVE(6);REMOVE(10);REMOVE(11);NSS;"),"F12: near creatures and corpses only; far, NPC and empty slots kept");CHECK(strstr(dbg,"removed 3 creatures")!=0,"F12 logged");
 tick(0,0);CHECK(!strcmp(lg,"NSS;"),"held F12 fires once");keyF12=0;tick(0,0);
 ent=1;F(0x6283CC+0x2A8)=2000;W(0x6500F0+0x27F8+0x130)=7;step(100,100);printf("     %s",dbg);
 CHECK(seen==1280&&F(0x6283CC+0x2A8)==2000,"temple: movement sees 1280, real height restored");
 if(clean)CHECK(dbg[0]==0,"clean fix: nothing logged");else{CHECK(strstr(dbg,"height pc1 = 2000 world, 125 local")&&strstr(dbg,"model 7"),"height logged");CHECK(strstr(dbg,"moved pc1 h2000")!=0,"move logged");
 step(100,100);CHECK(dbg[0]==0,"moves rate-limited, height once");
 hitcode=0x2000000A;step(-160,0);printf("     %s",dbg);CHECK(!strcmp(dbg,"D6T blocked pc1 h2000 from -250 -1219 875 want -260 -1219 875 got -250 -1219 875 hit 2000000a\n"),"blocked line: positions and body");
 {int k,m=0;for(k=0;k<60;k++){step(-160,0);if(dbg[0])m++;}CHECK(m==2,"blocked lines rate-limited");}
 step(0,0);CHECK(dbg[0]==0,"standing still not logged");}
 F(0x6283CC+0x2A8)=1100;step(100,100);CHECK(seen==1100,"short character unchanged");
 D(0x5D27DC)=3;F(0x6283CC+0x2A8)=2000;step(-160,0);CHECK(seen==2000&&!strstr(dbg,"blocked"),"other maps: real height, no move log");
 D(0x5D27DC)=2;ent=9;F(0x6283CC+9*0x2A8)=2000;step(-160,0);CHECK(seen==2000&&dbg[0]==0,"monsters unchanged");
 printf("%s (%d failures)\n",fails?"FAILED":"ALL PASSED",fails);return fails;}
