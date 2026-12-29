#!/usr/bin/env python3
# Hand-rolled ADL-S panel patch: diagnostics + non-fatal degradation.
import io, os, sys, pathlib

# Source tree location: defaults to <repo>/src/WhateverXe-0.9.0, override with WEX_SRC
root = pathlib.Path(os.environ.get(
    "WEX_SRC",
    str(pathlib.Path(__file__).resolve().parent.parent / "src" / "WhateverXe-0.9.0"))).resolve()
if not root.is_dir():
    sys.exit("WEX_SRC does not exist: %s\nFetch WhateverXe 0.9.0 source and place it at src/WhateverXe-0.9.0" % root)
cpp = root / "WhateverXe" / "kern_xe.cpp"
hpp = root / "WhateverXe" / "kern_xe.hpp"
src = cpp.read_text()

def rep(old, new, tag):
    global src
    n = src.count(old)
    if n != 1:
        print("MISMATCH %s count=%d" % (tag, n)); sys.exit(1)
    src = src.replace(old, new)

# ---- 1. tglApplyPanelTiming: per-gate rejection bitmask -------------------
old1 = """void XE::tglApplyPanelTiming(void *controller,bool apply) {
 auto s=callbackXE;
 if(s->display13FramebufferRequested){display13PanelTiming(controller,apply);return;}
 auto c=static_cast<uint8_t *>(controller);
 const auto &v=s->firmwarePorts;
 if(!c || c!=s->tglObservationController || !s->tglActive || !s->tglPanelTimingReady ||
    (XELP::displayAdapter(s->xeProfile.family)!=XELP::DisplayAdapter::TGL && !s->adlsDisplaySelected) ||
    !XELP::PanelPower::nativePPS0(v,s->xeProfile.family) || !s->tglTCNativeFunctions.complete() ||
    *s->tglTCNativeFunctions.controllerSlot!=controller || !s->orgTGLRegisterRead ||
    c[0x918] || *reinterpret_cast<void **>(c+0xD0) ||
    *reinterpret_cast<void **>(c+0xD40)!=s->tglPlatformCopy)return;
 const auto ddi=v.panel.ddi;
 auto port=static_cast<uint8_t *>(s->tglTCNativeFunctions.portByDDI(ddi));
 const auto cfg=reinterpret_cast<const uint32_t *>(reinterpret_cast<const uint8_t *>(s->tglPlatformCopy)+0x20+24*ddi);
 if(!port || port[0x117] || *reinterpret_cast<const uint32_t **>(port+0x548)!=cfg ||
    cfg[0]!=ddi || cfg[2]!=0 || cfg[3]!=0 || *reinterpret_cast<uint32_t *>(port+0x550)!=1 ||
    (s->adlsDisplaySelected && !s->adlsWiring.boundPanel(s->tglPlatformCopy,cfg)))return;
 auto access=*reinterpret_cast<uint8_t **>(c+0xC40);
 auto power=*reinterpret_cast<uint8_t **>(c+0xC8);
 if(!access || !power || *reinterpret_cast<void **>(power+0x10)!=controller || power[0x18] ||
    *reinterpret_cast<void **>(power+0x78)!=access || *reinterpret_cast<void **>(port+0x578)!=access ||
    !*reinterpret_cast<void **>(access+0x50) || *reinterpret_cast<uint32_t *>(access+0x60)<0xC7210)return;"""

new1 = """void XE::tglApplyPanelTiming(void *controller,bool apply) {
 auto s=callbackXE;
 if(s->display13FramebufferRequested){display13PanelTiming(controller,apply);return;}
 auto c=static_cast<uint8_t *>(controller);
 const auto &v=s->firmwarePorts;
 // Hand-rolled ADL-S diagnostics: publish which gate rejects the timing
 // injection. Bits: 1 ready 2 active 4 adapter 8 pps0 16 tc 32 null 64 observed
 // 128 slot 256 read 512 918 1024 d0 2048 d40 4096 port 8192 port117
 // 16384 port548 32768 cfg 65536 port550 131072 bound 262144 access
 // 524288 power 1048576 powerOwner 2097152 powerAccess 4194304 mmio
 // 8388608 mmioSize.
 uint64_t callRec[]{uint64_t(reinterpret_cast<uintptr_t>(c)),
  uint64_t(reinterpret_cast<uintptr_t>(s->tglObservationController)),uint64_t(apply),0};
 IORegistryEntry::getRegistryRoot()->setProperty("WEXPanelTimingCall",callRec,sizeof(callRec));
 const auto reject=[&](uint32_t bit){uint64_t r[]{uint64_t(bit),uint64_t(reinterpret_cast<uintptr_t>(c))};
  IORegistryEntry::getRegistryRoot()->setProperty("WEXPanelTimingReject",r,sizeof(r));};
 if(!s->tglPanelTimingReady){reject(1);return;}
 if(!s->tglActive){reject(2);return;}
 if(XELP::displayAdapter(s->xeProfile.family)!=XELP::DisplayAdapter::TGL && !s->adlsDisplaySelected){reject(4);return;}
 if(!XELP::PanelPower::nativePPS0(v,s->xeProfile.family)){reject(8);return;}
 if(!s->tglTCNativeFunctions.complete()){reject(16);return;}
 if(!c){reject(32);return;}
 if(c!=s->tglObservationController){reject(64);return;}
 if(*s->tglTCNativeFunctions.controllerSlot!=controller){reject(128);return;}
 if(!s->orgTGLRegisterRead){reject(256);return;}
 if(c[0x918]){reject(512);return;}
 if(*reinterpret_cast<void **>(c+0xD0)){reject(1024);return;}
 if(*reinterpret_cast<void **>(c+0xD40)!=s->tglPlatformCopy){reject(2048);return;}
 const auto ddi=v.panel.ddi;
 auto port=static_cast<uint8_t *>(s->tglTCNativeFunctions.portByDDI(ddi));
 const auto cfg=reinterpret_cast<const uint32_t *>(reinterpret_cast<const uint8_t *>(s->tglPlatformCopy)+0x20+24*ddi);
 if(!port){reject(4096);return;}
 if(port[0x117]){reject(8192);return;}
 if(*reinterpret_cast<const uint32_t **>(port+0x548)!=cfg){reject(16384);return;}
 if(cfg[0]!=ddi || cfg[2]!=0 || cfg[3]!=0){reject(32768);return;}
 if(*reinterpret_cast<uint32_t *>(port+0x550)!=1){reject(65536);return;}
 if(s->adlsDisplaySelected && !s->adlsWiring.boundPanel(s->tglPlatformCopy,cfg)){reject(131072);return;}
 auto access=*reinterpret_cast<uint8_t **>(c+0xC40);
 auto power=*reinterpret_cast<uint8_t **>(c+0xC8);
 if(!access){reject(262144);return;}
 if(!power){reject(524288);return;}
 if(*reinterpret_cast<void **>(power+0x10)!=controller || power[0x18]){reject(1048576);return;}
 if(*reinterpret_cast<void **>(power+0x78)!=access || *reinterpret_cast<void **>(port+0x578)!=access){reject(2097152);return;}
 if(!*reinterpret_cast<void **>(access+0x50)){reject(4194304);return;}
 if(*reinterpret_cast<uint32_t *>(access+0x60)<0xC7210){reject(8388608);return;}"""
rep(old1, new1, "timing")

# ---- 2. snapshot helper after wrapTGLPanelTiming --------------------------
old2 = """uint32_t XE::wrapTGLPanelTiming(void *controller) {
 const auto result=FunctionCast(wrapTGLPanelTiming,callbackXE->orgTGLPanelTiming)(controller);
 if(!result)tglApplyPanelTiming(controller,true);
 return result;
}"""
new2 = old2 + """
// Hand-rolled ADL-S diagnostic: sample PCH panel-power and PWM registers around
// the donor light-up sequence. Read-only; never programs hardware.
void XE::tglPanelPowerSnapshot(void *controller,uint32_t tag) {
 auto s=callbackXE;
 if(!controller || !s->orgTGLRegisterRead)return;
 auto c=static_cast<uint8_t *>(controller);
 auto access=*reinterpret_cast<uint8_t **>(c+0xC40);
 auto power=*reinterpret_cast<uint8_t **>(c+0xC8);
 if(!access || !power || *reinterpret_cast<void **>(power+0x10)!=controller || power[0x18] ||
    !*reinterpret_cast<void **>(access+0x50) || !s->tglTCNativeFunctions.complete())return;
 auto &f=s->tglTCNativeFunctions;
 f.getPG(power,1);
 const auto read=[&](uint32_t reg){return FunctionCast(wrapTGLRegisterRead,s->orgTGLRegisterRead)(access,reg);};
 uint64_t rec[]{uint64_t(tag),uint64_t(read(0xC7200)),uint64_t(read(0xC7204)),uint64_t(read(0xC7208)),
  uint64_t(read(0xC720C)),uint64_t(read(0xC8250)),uint64_t(read(0xC8254)),uint64_t(read(0xC8258)),
  uint64_t(read(0xC2014)),uint64_t(read(0x45404)),uint64_t(read(0x42000))};
 f.putPG(power,1);
 IORegistryEntry::getRegistryRoot()->setProperty("WEXPanelPowerSnapshot",rec,sizeof(rec));
}"""
rep(old2, new2, "snapshot")

# ---- 3. adlsPanelPWMTarget ----------------------------------------------
old3 = """bool XE::adlsPanelPWMTarget(void *controller,void *&access,void *&power) {
 auto s=callbackXE;auto c=static_cast<uint8_t *>(controller);access=power=nullptr;
 if(!s->adlsDisplaySelected || XELP::displayAdapter(s->xeProfile.family)!=XELP::DisplayAdapter::ADLS || !s->adlsPanelPWMReady || !s->tglActive || !c || c!=s->tglObservationController ||
    !s->tglTCNativeFunctions.complete() || *s->tglTCNativeFunctions.controllerSlot!=controller ||
    !XELP::PanelPower::nativePPS0(s->firmwarePorts,s->xeProfile.family) || c[0x918] ||
    *reinterpret_cast<void **>(c+0xD0) || *reinterpret_cast<void **>(c+0xD40)!=s->tglPlatformCopy ||
    !s->orgTGLRegisterRead || !s->orgTGLRegisterWrite)return false;
 // Native resetSoftwareState starts at mode0. The bound panel record and
 // access owner already identify PPS/PWM before LightUpEDP sets mode1.
 auto port=static_cast<uint8_t *>(s->tglTCNativeFunctions.portByDDI(0));
 if(!port || port[0x117] || *reinterpret_cast<uint32_t *>(port+0x550)>1 || !s->adlsWiring.boundPanel(s->tglPlatformCopy,*reinterpret_cast<uint32_t **>(port+0x548)))return false;
 auto a=*reinterpret_cast<uint8_t **>(c+0xC40);auto p=*reinterpret_cast<uint8_t **>(c+0xC8);
 if(!a || !p || *reinterpret_cast<void **>(p+0x10)!=controller || p[0x18] ||
    *reinterpret_cast<void **>(p+0x78)!=a || *reinterpret_cast<void **>(port+0x578)!=a ||
    !*reinterpret_cast<void **>(a+0x50) || *reinterpret_cast<uint32_t *>(a+0x60)<0xC825C)return false;
 access=a;power=p;return true;
}"""
new3 = """bool XE::adlsPanelPWMTarget(void *controller,void *&access,void *&power) {
 auto s=callbackXE;auto c=static_cast<uint8_t *>(controller);access=power=nullptr;
 const auto reject=[&](uint32_t bit){uint64_t r[]{uint64_t(bit),uint64_t(reinterpret_cast<uintptr_t>(controller))};
  IORegistryEntry::getRegistryRoot()->setProperty("WEXPanelPWMTargetReject",r,sizeof(r));return false;};
 if(!s->adlsDisplaySelected)return reject(1);
 if(XELP::displayAdapter(s->xeProfile.family)!=XELP::DisplayAdapter::ADLS)return reject(2);
 if(!s->adlsPanelPWMReady)return reject(4);
 if(!s->tglActive)return reject(8);
 if(!c)return reject(16);
 if(c!=s->tglObservationController)return reject(32);
 if(!s->tglTCNativeFunctions.complete())return reject(64);
 if(*s->tglTCNativeFunctions.controllerSlot!=controller)return reject(128);
 if(!XELP::PanelPower::nativePPS0(s->firmwarePorts,s->xeProfile.family))return reject(256);
 if(c[0x918])return reject(512);
 if(*reinterpret_cast<void **>(c+0xD0))return reject(1024);
 if(*reinterpret_cast<void **>(c+0xD40)!=s->tglPlatformCopy)return reject(2048);
 if(!s->orgTGLRegisterRead)return reject(4096);
 if(!s->orgTGLRegisterWrite)return reject(8192);
 // Native resetSoftwareState starts at mode0. The bound panel record and
 // access owner already identify PPS/PWM before LightUpEDP sets mode1.
 auto port=static_cast<uint8_t *>(s->tglTCNativeFunctions.portByDDI(0));
 if(!port)return reject(16384);
 if(port[0x117])return reject(32768);
 if(*reinterpret_cast<uint32_t *>(port+0x550)>1)return reject(65536);
 if(!s->adlsWiring.boundPanel(s->tglPlatformCopy,*reinterpret_cast<uint32_t **>(port+0x548)))return reject(131072);
 auto a=*reinterpret_cast<uint8_t **>(c+0xC40);auto p=*reinterpret_cast<uint8_t **>(c+0xC8);
 if(!a)return reject(262144);
 if(!p)return reject(524288);
 if(*reinterpret_cast<void **>(p+0x10)!=controller || p[0x18])return reject(1048576);
 if(*reinterpret_cast<void **>(p+0x78)!=a || *reinterpret_cast<void **>(port+0x578)!=a)return reject(2097152);
 if(!*reinterpret_cast<void **>(a+0x50))return reject(4194304);
 if(*reinterpret_cast<uint32_t *>(a+0x60)<0xC825C)return reject(8388608);
 access=a;power=p;return true;
}"""
rep(old3, new3, "pwmtarget")

# ---- 4. adlsCapturePanelPWM: publish raw registers -----------------------
old4 = """ auto &f=s->tglTCNativeFunctions;f.getPG(power,1);
 const auto read=[&](uint32_t reg){return FunctionCast(wrapTGLRegisterRead,s->orgTGLRegisterRead)(access,reg);};
 const auto wells=read(0x45404),fuse=read(0x42000);
 if(wells!=~0U && fuse!=~0U && (wells&1) && (fuse&0x01000000)) {
  const auto period=read(0xC8254),control=read(0xC8250);
  const auto &p=s->firmwarePorts.panel;
  s->adlsPanelPWM=XELP::PanelPWM::select(period,control,period?0:read(0xC2014),p.pwmHz,p.activeLowPWM);
 }
 f.putPG(power,1);return s->adlsPanelPWM.valid();"""
new4 = """ auto &f=s->tglTCNativeFunctions;f.getPG(power,1);
 const auto read=[&](uint32_t reg){return FunctionCast(wrapTGLRegisterRead,s->orgTGLRegisterRead)(access,reg);};
 const auto wells=read(0x45404),fuse=read(0x42000);
 if(wells!=~0U && fuse!=~0U && (wells&1) && (fuse&0x01000000)) {
  const auto period=read(0xC8254),control=read(0xC8250);
  const auto &p=s->firmwarePorts.panel;
  s->adlsPanelPWM=XELP::PanelPWM::select(period,control,period?0:read(0xC2014),p.pwmHz,p.activeLowPWM);
  uint64_t rec[]{1,wells,fuse,period,control,period?0:uint32_t(0xFFFFFFFF),
   uint32_t(p.pwmHz),uint32_t(p.activeLowPWM),s->adlsPanelPWM.period,s->adlsPanelPWM.polarity,
   uint32_t(s->adlsPanelPWM.valid())};
  IORegistryEntry::getRegistryRoot()->setProperty("WEXPanelPWMCapture",rec,sizeof(rec));
 } else {
  uint64_t rec[]{0,wells,fuse,0,0,0,0,0,0,0,0};
  IORegistryEntry::getRegistryRoot()->setProperty("WEXPanelPWMCapture",rec,sizeof(rec));
 }
 f.putPG(power,1);return s->adlsPanelPWM.valid();"""
rep(old4, new4, "pwmcapture")

# ---- 5. wrapADLSLightUpEDP: never veto the donor sequence ----------------
old5 = """ auto s=callbackXE;
 if(s->display13FramebufferRequested && s->adlnOutputWiring.panel && !display13PanelCapture(controller))return kIOReturnNotReady;
 if(s->adlsDisplaySelected && s->adlsWiring.panel) {
  if(!adlsCapturePanelPWM(controller))return kIOReturnNotReady;
  *reinterpret_cast<uint32_t *>(static_cast<uint8_t *>(controller)+0xE60)=s->adlsPanelPWM.period;
 }
 const auto result=FunctionCast(wrapADLSLightUpEDP,s->orgADLSLightUpEDP)(controller,fb,path,timing);
 if(s->display13FramebufferRequested && !display13PanelHealthy())return kIOReturnNotReady;
 return result;"""
new5 = """ auto s=callbackXE;
 if(s->display13FramebufferRequested && s->adlnOutputWiring.panel && !display13PanelCapture(controller))return kIOReturnNotReady;
 const bool wanted=s->adlsDisplaySelected && s->adlsWiring.panel;
 bool captured=false;
 // Hand-rolled ADL-S policy: a failed PWM capture must not veto the donor's own
 // light-up sequence -- that sequence is what physically powers this panel (it
 // also works with WEX unloaded). Degrade to native and record the outcome.
 if(wanted) {
  captured=adlsCapturePanelPWM(controller);
  if(captured)*reinterpret_cast<uint32_t *>(static_cast<uint8_t *>(controller)+0xE60)=s->adlsPanelPWM.period;
 }
 tglPanelPowerSnapshot(controller,1);
 const auto result=FunctionCast(wrapADLSLightUpEDP,s->orgADLSLightUpEDP)(controller,fb,path,timing);
 tglPanelPowerSnapshot(controller,2);
 if(s->display13FramebufferRequested && !display13PanelHealthy())return kIOReturnNotReady;
 uint64_t rec[]{1,uint32_t(wanted),uint32_t(captured),uint32_t(result)};
 IORegistryEntry::getRegistryRoot()->setProperty("WEXLightUpEDPRecord",rec,sizeof(rec));
 return result;"""
rep(old5, new5, "lightup")

# ---- 6. wrapADLSPanelBacklight: degrade instead of failing ---------------
old6 = """ void *access,*power;uint32_t duty;
 if(!adlsCapturePanelPWM(controller) || !adlsPanelPWMTarget(controller,access,power) ||
    !s->adlsPanelPWM.duty(brightness,duty))return kIOReturnNotReady;"""
new6 = """ void *access,*power;uint32_t duty=0;
 const bool captured=adlsCapturePanelPWM(controller);
 const bool targeted=adlsPanelPWMTarget(controller,access,power);
 const bool computed=targeted && s->adlsPanelPWM.duty(brightness,duty);
 uint64_t brec[]{uint32_t(captured),uint32_t(targeted),uint32_t(computed),uint32_t(brightness),
  duty,s->adlsPanelPWM.period,s->adlsPanelPWM.polarity};
 IORegistryEntry::getRegistryRoot()->setProperty("WEXBacklightRecord",brec,sizeof(brec));
 if(!computed)return FunctionCast(wrapADLSPanelBacklight,s->orgADLSPanelBacklight)(controller,brightness);"""
rep(old6, new6, "backlight")

cpp.write_text(src)

h = hpp.read_text()
oldh = " static uint32_t wrapTGLPanelTiming(void *controller);"
newh = oldh + "\n static void tglPanelPowerSnapshot(void *controller,uint32_t tag);"
if h.count(oldh) != 1:
    print("MISMATCH hpp"); sys.exit(1)
hpp.write_text(h.replace(oldh, newh))
print("patched ok")
