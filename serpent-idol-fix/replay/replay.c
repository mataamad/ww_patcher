/* Replays a walk/swim over a real .bsp with the exe's own movement code (32-bit cl). World objects, creatures and
   rotating objects are stubbed out. replay.exe <exe> <templeb.bsp> <x> <y> <z> <dx> <dy> <dz> <height> <steps>  (local units,
   d* = wanted move per step). Environment: MAP (default 2), IDX = entity slot (default 0). */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define D(a) (*(volatile int*)(a))
#define F(a) (*(volatile float*)(a))
#define B(a) (*(volatile unsigned char*)(a))
static int IDX;
#define E (0x628370+IDX*0x2A8)
static void jmpto(unsigned a,void*f){B(a)=0xE9;D(a+1)=(int)f-(int)(a+5);}
__declspec(naked) static void zero(void){__asm{xor eax,eax
 ret}}
__declspec(naked) static void nop_(void){__asm{ret}}
static int mv[11],fl[2],g_t,a_,d_,b_;
static void call3(unsigned t,int a,int d,int b){g_t=t;a_=a;d_=d;b_=b;__asm{pushad
 mov eax,a_
 mov edx,d_
 mov ebx,b_
 call dword ptr ds:[g_t]
 popad}}
static unsigned char file[16<<20],bsp[0x12000],gobj[0x100],model[0x800];static float planes[8000][5];
static LONG CALLBACK veh(EXCEPTION_POINTERS*e){printf("crash %x at %x access %x\n",e->ExceptionRecord->ExceptionCode,e->ContextRecord->Eip,e->ExceptionRecord->ExceptionInformation[1]);ExitProcess(7);return 0;}
int main(int c,char**v){
 static unsigned char b[16<<20];FILE*f=fopen(v[1],"rb");int n=(int)fread(b,1,sizeof b,f),i,pe=D(b+0x3c),ns=*(short*)(b+pe+6);unsigned char*s=b+pe+24+*(short*)(b+pe+20);unsigned hi=0;fclose(f);setvbuf(stdout,0,_IONBF,0);
 for(i=0;i<ns;i++){unsigned e=D(s+i*40+12)+max(D(s+i*40+8),D(s+i*40+16));if(e>hi)hi=e;}
 if(strcmp(v[c-1],"child")){char cl[2048]={0};STARTUPINFOA si={sizeof si};PROCESS_INFORMATION pi;DWORD rc=9;for(i=0;i<c;i++){strcat(cl,"\"");strcat(cl,v[i]);strcat(cl,"\" ");}strcat(cl,"child");
  if(!CreateProcessA(0,cl,0,0,1,CREATE_SUSPENDED,0,0,&si,&pi))return 3;
  if(!VirtualAllocEx(pi.hProcess,(void*)0x400000,(0x3000000),MEM_RESERVE|MEM_COMMIT,PAGE_EXECUTE_READWRITE)){printf("alloc fail\n");TerminateProcess(pi.hProcess,1);return 2;}
  ResumeThread(pi.hThread);if(WaitForSingleObject(pi.hProcess,20000)){TerminateProcess(pi.hProcess,1);printf("timeout\n");}GetExitCodeProcess(pi.hProcess,&rc);return rc;}
 AddVectoredExceptionHandler(1,veh);
 for(i=0;i<ns;i++)if(D(s+i*40+20))memcpy((void*)(0x400000+D(s+i*40+12)),b+D(s+i*40+20),D(s+i*40+16));
 f=fopen(v[2],"rb");fread(file,1,sizeof file,f);fclose(f);
#define LO(k) (file+D(file+4+(k)*8))
#define LS(k) D(file+8+(k)*8)
 for(i=0;i<LS(1)/20;i++)memcpy(planes[i],LO(1)+i*20,20);
 D(bsp)=LS(14)/0x44;D(bsp+4)=(int)LO(14);D(bsp+0x24)=(int)LO(10);D(bsp+0x2c)=(int)planes;D(bsp+0x3c)=(int)LO(5);D(bsp+0x6c)=(int)LO(9);
 F(bsp+0x118EC)=100000;F(bsp+0x118F0)=-500;F(bsp+0x118F4)=200000;D(0x605170)=(int)bsp;
 jmpto(0x45E250,zero);jmpto(0x569BE0,zero);jmpto(0x4E7130,nop_);jmpto(0x4E7024,nop_);jmpto(0x44D6D0,nop_);jmpto(0x51CEA8,zero);jmpto(0x520690,nop_);jmpto(0x5296B4,zero);jmpto(0x5A9A30,zero);
 B(0x5E8F01)=1;B(0x5E8F02)=0;D(0x5EC3E0)=-1;F(0x5D5480)=0.02f;D(0x5D27DC)=getenv("MAP")?atoi(getenv("MAP")):2;IDX=getenv("IDX")?atoi(getenv("IDX")):0;
 D(gobj+0x70)=0x20000000|IDX;D(gobj+0x68)=(int)model;B(gobj+0x7c)=1;
 {float x=atof(v[3]),y=atof(v[4]),z=atof(v[5]),d[3];int k,steps=atoi(v[10]),dive=(c>12&&!strcmp(v[11],"dive")),stuck=0;for(k=0;k<3;k++)d[k]=(float)atof(v[6+k])*16;
  D(E+4)=(int)gobj;*(short*)(E+8)=1;F(E+0x5c)=atof(v[9])*16;F(E+0x10)=x*16+100000;F(E+0x14)=y*16-500;F(E+0x18)=z*16+200000;
  for(k=0;k<steps;k++){float o[3];memcpy(o,(void*)(E+0x10),12);
   call3(0x495E50,E,(int)&fl[0],(int)&fl[1]);if(k==0&&!fl[0])printf("note: not in water at start\n");
   if(dive)B(E+0x270)|=0x80;
   memcpy(mv,o,12);mv[3]=(int)gobj;F(mv+4)=768;mv[5]=3;mv[10]=0;memcpy(gobj+0x50,o,12);
   F(E+0x10)=o[0]+d[0];F(E+0x14)=o[1]+d[1];F(E+0x18)=o[2]+d[2];
   call3(0x52B014,(int)mv,0,0);
   if(F(E+0x5c)!=(float)(atof(v[9])*16)){printf("HEIGHT NOT RESTORED %f\n",F(E+0x5c));return 5;}
   {float p[3]={(F(E+0x10)-100000)/16,(F(E+0x14)+500)/16,(F(E+0x18)-200000)/16};
    if(k%8==0||k==steps-1)printf("%3d x %.3f y %.3f z %.3f head %.1f water %.1f flags %x\n",k,p[0],p[1],p[2],p[1]+F(E+0x5c)/16,(F(E+0x4c)+500)/16,B(E+0x270));
    if(fabs(F(E+0x10)-o[0])+fabs(F(E+0x18)-o[2])<.25f*(fabs(d[0])+fabs(d[2])))stuck++;else stuck=0;
    if(stuck==25){printf("STUCK at x %.2f y %.2f z %.2f (step %d)\n",p[0],p[1],p[2],k);return 0;}}}
  printf("NOT STUCK, ended x %.1f y %.1f z %.1f\n",(F(E+0x10)-100000)/16,(F(E+0x14)+500)/16,(F(E+0x18)-200000)/16);}
 return 0;}
