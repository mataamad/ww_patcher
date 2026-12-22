/* Runs the real patched code (dialogue-skip, spell-keep, refocus, trait and skill scrolling) from a built exe, with the engine around it
   replaced by small stand-ins. usage: run.bat <patched exe>   Loader trick as in teleport/test/cave_test.c */
#include <windows.h>
#include <stdio.h>
#include <string.h>
#define D(a) (*(volatile int*)(a))
#define W(a) (*(volatile short*)(a))
#define B(a) (*(volatile unsigned char*)(a))
static int fails;
#define CHECK(c,m) do{ if(!(c)){fails++;printf("FAIL %s\n",m);} else printf("ok   %s\n",m);}while(0)
enum{COUNT=0x5F0C5C,TIMER=0x5F0C60,TYPE=0xB074B0,SK=0x90A2A0,MODE=0x6B50C0,CURX=0x61D910,CURY=0x61D914,DIRTY=0x617974,TYPED=0x909094,JOURNAL=0x5ED42C,WAIT=0x989680,HIST=0x6B3DC8,QUICK=0x6B4448};
static int click,space,active=1;static DWORD now=1000;static char txt[512];static int opened,voices,msgtime=900;
static SHORT __stdcall gaks(int vk){return (vk==1&&click)||(vk==32&&space)?(SHORT)0x8001:0;}
static HWND __stdcall gaw(void){return (HWND)active;}
static DWORD __stdcall tgt_(void){return now;}
static void __cdecl r_text(int f,char*s,int x,int y){sprintf(txt+strlen(txt),"%s@%d,%d;",s,x,y);}
__declspec(naked) static void s_text(void){__asm{pushad
 push ecx
 push ebx
 push edx
 push eax
 call r_text
 add esp,16
 popad
 mov eax,0xDEAD
 ret 4}}
__declspec(naked) static void s_open(void){__asm{inc opened
 ret}}
__declspec(naked) static void s_voice(void){__asm{inc voices
 ret}}
__declspec(naked) static void s_time(void){__asm{mov eax,msgtime
 ret}}
static void jmpto(unsigned a,void*f){B(a)=0xE9;D(a+1)=(int)f-(int)(a+5);}
static int tgt(unsigned s){return s+5+D(s+1);}
static int in_[8],r_[8],espd,g_t;
static void call(unsigned t){g_t=t;__asm{pushad
 mov eax,in_
 mov ebx,in_+4
 mov ecx,in_+8
 mov edx,in_+12
 mov esi,in_+16
 mov edi,in_+20
 mov ebp,in_+24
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
 popad}}
static void fill(void){int i;for(i=0;i<7;i++)in_[i]=0x11111111*(i+1);}
static int same(void){return !memcmp(in_,r_,28)&&!espd;}
/* leave a hooked function early: pop what its prologue pushed */
__declspec(naked) static void pop5(void){__asm{pop edi
 pop esi
 pop edx
 pop ecx
 pop ebx
 ret}}
__declspec(naked) static void pop5p(void){__asm{pop ebp
 pop edi
 pop edx
 pop ecx
 pop ebx
 ret}}
static unsigned voiceD;
/* ---- a tiny game: a queue of script lines, one queued at a time, one empty tick between lines ---- */
static int lines,at,printed,answer_at,mtype,voiced,playing,gap;
static void script(int n,int t,int ans,int v){lines=n;at=0;printed=0;answer_at=ans;mtype=t;voiced=v;playing=0;gap=0;D(COUNT)=0;}
static void frame(void){
 if(D(COUNT)==0&&at<lines&&gap--<=0){D(COUNT)=1;D(TIMER)=0;D(TYPE)=mtype;}
 fill();txt[0]=0;call(0x589A84);if(!same()){fails++;printf("FAIL tick regs/stack\n");}
 if(D(COUNT)>0){int t=D(TIMER);
  if(t==0){printed++;at++;if(voiced){int v=voices;call(0x54AB6A);if(voices>v)playing=1;}D(TIMER)=(at==answer_at)?WAIT:1000;}
  else if(t<0){D(COUNT)=0;D(TIMER)=0;gap=1;}
  else if(t!=WAIT&&!playing){D(TIMER)=t-1;if(!D(TIMER))D(TIMER)=-1;}}
 if(playing){fill();in_[0]=5;in_[6]=2;W(0x92A120+2)=mtype==3?0x43:0x4B;call(voiceD);if(r_[0]<0)playing=0;}
 call(0x58E3CC);call(0x4857DC);}
static void idle(int n){click=space=0;while(n--)frame();}
static void at_(int x,int y){D(CURX)=x;D(CURY)=y;}
static void hit(int x,int y){at_(x,y);click=1;frame();click=0;frame();}
static void reset(void){lines=at=0;D(COUNT)=0;D(SK)=0;D(MODE)=0;B(TYPED)=0;idle(15);voices=0;}
static int ring(int pc,int a,int b,int c,int d,int e){volatile int*r=(int*)(HIST+pc*20);return r[0]==a&&r[1]==b&&r[2]==c&&r[3]==d&&r[4]==e;}
static void setring(int pc,int a,int b,int c,int d,int e){volatile int*r=(int*)(HIST+pc*20);r[0]=a;r[1]=b;r[2]=c;r[3]=d;r[4]=e;}
static void learn(int pc,int slot,int spell){W(0x6500F0+pc*0x27F8+0x296+slot*0x56+2)=(short)(D(spell*0x30+0x5D7D9E)>>16);}
__declspec(naked) static void s_wdone(void){__asm{ret}}
static void unload(void){int pc;for(pc=0;pc<6;pc++){fill();in_[5]=pc;call(0x4840E5);if(r_[1]!=in_[1]||r_[4]!=in_[4]||r_[5]!=in_[5]||r_[6]!=in_[6]||espd){fails++;printf("FAIL wipe regs/stack\n");}D(QUICK+pc*4)=-1;}}
static int cast(int pc){fill();in_[4]=pc;in_[5]=pc*4;call(0x48DE9D);if(r_[0]!=in_[0]||r_[1]!=in_[1]||r_[2]!=in_[2]||r_[3]!=in_[3]||r_[4]!=in_[4]||r_[5]!=in_[5]||espd){fails++;printf("FAIL cast regs/stack\n");}return r_[6];}
static void pump(void){in_[0]=0;__asm{pushad
 mov ecx,0x44cb5b
 call go
 jmp back
go: push 1
 push 2
 push 3
 sub esp,0x1c
 jmp ecx
back: popad}}
static int cmpeq,cmpb;
__declspec(naked) static void s_wnd(void){__asm{setz byte ptr cmpeq
 setb byte ptr cmpb
 ret}}
static void msg(int m){fill();in_[0]=m;call(0x4391F5);if(!same()||(char)cmpeq!=(m==0x100)||(char)cmpb!=(m<0x100)){fails++;printf("FAIL wndproc regs/flags %x\n",m);}}
__declspec(naked) static void s_ret8(void){__asm{ret 8}}
__declspec(naked) static void s_ret16(void){__asm{ret 16}}
__declspec(naked) static void s_one(void){__asm{mov eax,1
 ret}}
/* traits: the i-th trait of the test character has id ids[i]; the ten shown rows must be ids[scroll..] */
static int pcrec[0x200],ids[66],nids;
static void traits(int n,int step){int i;memset(pcrec,0,sizeof pcrec);nids=0;for(i=0;i<66&&nids<n;i+=step){pcrec[0x190/4+i/32]|=1u<<(i%32);ids[nids++]=i;}
 for(i=0;i<0x98/4;i++)D(0xACBEA8+i*4)=0x5A5A0000+i;}
static int rows(int scroll){int i,ok=1,shown=nids<10?nids:10;D(D(tgt(0x581074)+1))=scroll;for(i=0;i<12;i++)D(0x6B60C8+i*4)=-1;D(0x6B745C)=shown;
 fill();in_[3]=0;in_[1]=0;call(0x580FFC);if(espd)ok=0;for(i=0;i<shown;i++)if(D(0x6B60C8+i*4)!=ids[scroll+i])ok=0;return ok;}
/* skills on the character sheet: the setup hook reads the character at [esp+0x18]; `skip` = skills passed over = where the list starts */
static int skthunk=0x58125B;
__declspec(naked) static void sk_setup(void){__asm{push offset pcrec
 sub esp,0x14
 call dword ptr [skthunk]
 add esp,0x18
 ret}}
static int sk_start(int n){int i,ok;memset(pcrec,0,sizeof pcrec);for(i=0;i<n;i++)((short*)pcrec)[0xA0+32-i]=1;
 fill();call((unsigned)sk_setup);ok=r_[6]==1&&!memcmp(in_,r_,24)&&!espd;return ok?D(D(tgt(0x5812C4)+2)):-999;}
/* click the skill list's up (0) or down (1) button: the first two `cmp ebx,[area]` of the click hook */
static void sk_click(int down){unsigned p=tgt(0x5818EC);p+=B(p+2)==0x7E?4:8;if(down)p+=B(p+6)==0x74?8:12;D(D(p+2))=77;fill();in_[1]=77;call(0x5818EC);D(D(p+2))=0;}
int main(int c,char**v){
 FILE*f=fopen(v[1],"rb");static unsigned char b[16<<20];int n,i,pe,ns;unsigned char*s;unsigned hi=0;if(!f)return 4;n=(int)fread(b,1,sizeof b,f);pe=D(b+0x3c);ns=W(b+pe+6);s=b+pe+24+W(b+pe+20);
 setvbuf(stdout,0,_IONBF,0);
 for(i=0;i<ns;i++){unsigned e=D(s+i*40+12)+max(D(s+i*40+8),D(s+i*40+16));if(e>hi)hi=e;}
 if(c<3){STARTUPINFOA si={sizeof si};PROCESS_INFORMATION pi;char cl[1024];DWORD rc=9;sprintf(cl,"\"%s\" \"%s\" child",v[0],v[1]);
  if(!CreateProcessA(0,cl,0,0,1,CREATE_SUSPENDED,0,0,&si,&pi))return 3;
  if(!VirtualAllocEx(pi.hProcess,(void*)0x400000,(hi+0xffff)&~0xffff,MEM_RESERVE|MEM_COMMIT,PAGE_EXECUTE_READWRITE)){TerminateProcess(pi.hProcess,1);return 2;}
  ResumeThread(pi.hThread);if(WaitForSingleObject(pi.hProcess,20000)){TerminateProcess(pi.hProcess,1);printf("child timeout\n");}GetExitCodeProcess(pi.hProcess,&rc);if(rc)printf("child rc %x\n",rc);return rc;}
 for(i=0;i<ns;i++)memcpy((void*)(0x400000+D(s+i*40+12)),b+D(s+i*40+20),D(s+i*40+16));
 D(0xD8032C)=(int)gaks;D(0xD8038C)=(int)gaw;D(0xD804C0)=(int)tgt_;
 jmpto(0x425114,s_text);jmpto(0x423A48,s_open);jmpto(0x4D9474,s_voice);jmpto(0x54AB28,s_time);jmpto(0x589A89,pop5);jmpto(0x58E3D1,pop5p);
 voiceD=tgt(0x4D9A0D);jmpto(0x4DA698,s_wdone);                     /* clip status: whatever eax holds */
 B(0x54AB6F)=0xC3;B(0x589DB6)=0xC3;
 /* 0x4857E1: SetModeButtons_ pushed ebx ecx esi and zeroed ebx */
 {unsigned char q[]={0x5E,0x59,0x5B,0xC3};memcpy((void*)0x4857E1,q,4);}
 B(0x424DCC)=0xC3;D(0x6B72AC)=0;at_(0,0);

 puts("-- shop"); reset();script(5,5,0,0);idle(3);CHECK(printed==1&&strstr(txt,"SKIP LINE@444,387;SKIP ALL@444,407;")&&!strstr(txt,"SKIP@"),"both buttons drawn");
 at_(450,390);click=1;for(i=0;i<20;i++)frame();CHECK(printed==2,"held click skips exactly one line");click=0;idle(5);CHECK(printed==2,"release does nothing");
 hit(100,100);idle(5);CHECK(printed==2,"click elsewhere does nothing");
 space=1;for(i=0;i<20;i++)frame();space=0;idle(3);CHECK(printed==3,"held SPACE skips exactly one line");
 B(TYPED)='h';space=1;frame();space=0;idle(5);CHECK(printed==3,"SPACE while typing does not skip");B(TYPED)=0;
 hit(450,410);idle(30);CHECK(printed==5&&at==5,"SKIP ALL: every line still printed");
 idle(15);script(3,5,0,0);idle(10);CHECK(printed==1,"SKIP ALL does not carry into the next conversation");
 reset();script(6,5,3,0);idle(3);hit(450,410);idle(40);CHECK(printed==3&&D(TIMER)==WAIT,"SKIP ALL stops at a question");
 hit(450,390);space=1;frame();space=0;idle(3);CHECK(D(TIMER)==WAIT&&printed==3,"a question cannot be skipped");
 D(COUNT)=0;D(TIMER)=0;idle(12);CHECK(printed==4&&at==4,"after the answer, normal speed again");
 reset();space=click=1;at_(450,410);script(3,5,0,0);for(i=0;i<8;i++)frame();CHECK(printed==1,"keys already held when dialogue opens do nothing");
 reset();script(3,5,0,0);idle(3);active=0;at_(450,410);click=space=1;for(i=0;i<5;i++)frame();CHECK(printed==1,"ignored while the game is not in front");active=1;for(i=0;i<5;i++)frame();CHECK(printed==1,"nor by the click that brings it back");
 reset();script(1,5,0,0);idle(3);D(COUNT)=0;at=lines;txt[0]=0;idle(6);CHECK(!txt[0],"buttons gone when the talk ends");
 {int k,t=0;reset();script(1,5,0,0);idle(3);for(k=0;k<12;k++){txt[0]=0;call(0x58E3CC);if(txt[0])t++;}CHECK(t<=4,"not drawn over a screen that has no dialogue tick");}

 puts("-- speed"); D(SK)=0;D(JOURNAL)=0;fill();call(0x589DB1);CHECK(r_[0]==300&&r_[2]==in_[2]&&r_[3]==in_[3]&&!espd,"chatter 3x");
 D(JOURNAL)=1;call(0x589DB1);CHECK(r_[0]==900&&!espd,"journal text normal speed");D(JOURNAL)=0;D(SK)=0x18;call(0x589DB1);CHECK(r_[0]==900,"Gareth normal speed");D(SK)=0;msgtime=WAIT;call(0x589DB1);CHECK(r_[0]==WAIT,"question marker untouched");msgtime=900;

 puts("-- wild"); reset();D(MODE)=0x21;script(4,3,0,1);idle(3);CHECK(playing&&strstr(txt,"SKIP@469,426;")&&!strstr(txt,"LINE"),"button drawn");
 hit(470,430);CHECK(!playing||printed==2,"clip cut");idle(4);CHECK(printed==2&&playing,"next line printed and its clip left alone");
 space=1;frame();space=0;idle(4);CHECK(printed==3&&playing,"SPACE works too");voiced=0;playing=0;idle(2);hit(470,430);idle(3);CHECK(printed==4,"works on a line without a clip");
 reset();D(MODE)=0;script(2,3,0,1);idle(3);hit(470,430);idle(3);CHECK(printed==1&&!strstr(txt,"SKIP"),"not in talk mode: no button, no skip");
 reset();D(MODE)=0x21;script(2,4,0,1);idle(3);hit(470,430);idle(3);CHECK(printed==1&&!strstr(txt,"SKIP"),"narrator lines untouched");
 reset();D(MODE)=0x21;script(1,3,1,1);idle(3);hit(470,430);idle(2);CHECK(!playing&&D(TIMER)==WAIT&&printed==1,"at a question: cuts the clip, keeps the question");

 puts("-- Gareth"); reset();D(SK)=0x18;script(9,5,0,1);idle(3);CHECK(strstr(txt,"SKIP ALL@433,428;")&&!strstr(txt,"LINE"),"one button");
 space=1;frame();space=0;idle(3);CHECK(printed==1,"SPACE does nothing here");
 i=voices;hit(440,430);idle(60);CHECK(printed==9&&at==9,"SKIP ALL: all nine lines printed (journal entries kept)");CHECK(voices==i&&!playing,"silent: no further clips started");
 CHECK(D(0x5D21CC)!=2,"scene end left to the script");D(SK)=0;idle(15);script(2,5,0,1);idle(10);CHECK(printed==1&&playing,"next conversation is normal");

 puts("-- typed space"); /* returns land on ret stubs */ B(0x485FE9)=0xC3;B(0x486092)=0xC2;W(0x486093)=0;
 {int len,ch,ok=1;static const int want[2][3]={{0,0,1},{0,1,1}};for(len=0;len<2;len++)for(ch=0;ch<3;ch++){fill();in_[1]=len*3;in_[3]=ch==0?0:ch==1?32:'a';B(0x485FE9)=0x40;B(0x485FEA)=0xC3;call(0x48608A);if((r_[0]==in_[0])!=want[len][ch]||espd)ok=0;}CHECK(ok,"leading space dropped, later spaces and letters kept");}

 puts("-- spells"); memset((void*)0x6500F0,0,6*0x27F8);jmpto(0x4840F9,s_wdone);jmpto(0x48DEA3,s_wdone);
 for(i=0;i<6;i++)setring(i,0,0,0,0,0);unload();CHECK(ring(0,-1,-1,-1,-1,-1)&&ring(5,-1,-1,-1,-1,-1),"first unload clears everything");CHECK(cast(0)==-1,"empty history: spell list opens");
 for(i=0;i<3;i++){learn(1,i,10+i);}learn(5,55,20);
 setring(1,11,99,12,-1,10);setring(5,20,-1,-1,-1,-1);D(QUICK+4)=11;unload();CHECK(ring(1,11,12,10,-1,-1),"known spells kept in order, unknown dropped");CHECK(ring(5,20,-1,-1,-1,-1),"last character, last spellbook entry");
 CHECK(cast(1)==11&&D(QUICK+4)==11&&ring(1,11,12,10,-1,-1),"magic button: last spell back, history untouched");CHECK(cast(2)==-1&&D(QUICK+8)==-1,"other character: spell list opens");
 setring(1,12,10,-1,-1,-1);D(QUICK+4)=-1;CHECK(cast(1)==12,"after loading: the save's own spell");
 D(QUICK+4)=10;CHECK(cast(1)==10,"quick slot in use: unchanged");setring(3,12,-1,-1,-1,-1);D(QUICK+12)=-1;CHECK(cast(3)==-1,"spell this character never learned: list opens");setring(3,0x7fffffff,-1,-1,-1,-1);CHECK(cast(3)==-1,"garbage value rejected");

 puts("-- alt-tab"); jmpto(0x4391FA,s_wnd);B(0x44CB60)=0x5B;B(0x44CB61)=0xC3;
 D(0x5F0C88)=1;D(0x5D23F0)=1;opened=0;D(DIRTY)=0;pump();pump();CHECK(!opened&&!D(DIRTY),"idle: nothing repainted");
 msg(0x100);msg(0x200);msg(0x0F);pump();CHECK(!opened,"ordinary messages: nothing");msg(0x1C);pump();CHECK(opened==1&&D(DIRTY)==1,"focus change: full repaint");
 D(DIRTY)=0;fill();call(0x589A84);CHECK(D(DIRTY)==1&&same(),"dialogue tick sets the flag again after the screen cleared it");
 now+=2900;pump();CHECK(opened==2,"still repainting after 2.9 s");now+=200;pump();D(DIRTY)=0;pump();call(0x589A84);CHECK(opened==2&&!D(DIRTY),"stops after 3 s");
 now=0xFFFFFF00;msg(6);pump();now=100;pump();CHECK(opened==4,"timer wrap-around");now+=4000;pump();pump();CHECK(opened==4,"and expiry after it");
 D(0xB2AD30)=0x1234;B(0x58BD45)=0xC3;B(0x58BEF7)=0xC3;fill();call(0x58BD40);CHECK(r_[0]==0x1234&&!espd,"restore path returns the surface");pump();CHECK(opened==5,"lost surfaces: repaint");
 now+=4000;pump();call(0x58BEF2);CHECK(r_[0]==0x1234,"second restore path");D(0x5F0C88)=0;pump();CHECK(opened==5,"skipped before the display is ready");D(0x5F0C88)=1;pump();CHECK(opened==6,"then done");
 puts("-- traits"); jmpto(0x43A830,s_wdone);jmpto(0x5AB715,s_one);jmpto(0x447DD0,s_ret8);jmpto(0x58DEF4,s_ret16);
 {static const int n[]={0,1,10,11,14,15,33,66};int k,j,clean=1,cnt=1,top=1,all=1;for(k=0;k<8;k++){traits(n[k],n[k]<=33?2:1);fill();in_[0]=(int)pcrec;call(0x580FB8);
   if(D(0x5EFD40)!=n[k]||espd)cnt=0;for(j=0;j<0x98/4;j++)if(D(0xACBEA8+j*4)!=0x5A5A0000+j)clean=0;
   if(!rows(0))top=0;for(j=0;j<=n[k]-10;j++)if(!rows(j))all=0;}
  CHECK(cnt,"every trait counted (0 to all 66)");CHECK(clean,"button counters and skill meters after the list untouched");CHECK(top,"first ten rows right");CHECK(all,"right trait on every row at every scroll position");}
 puts("-- skills"); B(0x581260)=0xC3;B(0x582054)=0xC3;
 {int i;CHECK(sk_start(25)==0,"starts at the top");for(i=0;i<3;i++){sk_click(0);sk_start(25);}CHECK(sk_start(25)==0,"up at the top stays at the top");
  sk_click(1);CHECK(sk_start(25)==1,"one down moves one");for(i=0;i<9;i++){sk_click(1);sk_start(25);}CHECK(sk_start(25)==5,"stops at the end");
  sk_click(0);CHECK(sk_start(25)==4,"one up moves one");CHECK(sk_start(22)==2,"shorter list: moves back to its end");
  sk_click(0);sk_click(0);sk_click(0);sk_click(0);CHECK(sk_start(22)==0,"clicks between two draws");
  CHECK(sk_start(20)==0&&sk_start(3)==0&&sk_start(0)==0&&sk_start(33)==0,"short lists don't scroll");}
 printf("%s (%d failures)\n",fails?"FAILED":"ALL PASSED",fails);return fails;}
