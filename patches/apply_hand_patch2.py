#!/usr/bin/env python3
# patch2: accept live PWM period (fuse heuristic is dead on RPL-HX) and
# enable BXT_BLC_PWM_CTL before writing duty.
import os, sys, pathlib

root = pathlib.Path(os.environ.get(
    "WEX_SRC",
    str(pathlib.Path(__file__).resolve().parent.parent / "src" / "WhateverXe-0.9.0"))).resolve()
if not root.is_dir():
    sys.exit("WEX_SRC does not exist: %s\nFetch WhateverXe 0.9.0 source and place it at src/WhateverXe-0.9.0" % root)
cpp = root / "WhateverXe" / "kern_xe.cpp"
src = cpp.read_text()

def rep(old, new, tag):
    global src
    if src.count(old) != 1:
        print("MISMATCH", tag, src.count(old)); sys.exit(1)
    src = src.replace(old, new)

oldA = """ const auto wells=read(0x45404),fuse=read(0x42000);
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

newA = """ const auto wells=read(0x45404),fuse=read(0x42000);
 const auto period=read(0xC8254),control=read(0xC8250);
 const auto &p=s->firmwarePorts.panel;
 const bool fuseGate=wells!=~0U && fuse!=~0U && (wells&1) && (fuse&0x01000000);
 // Hand-rolled RPL-HX acceptance: the vendor fuse heuristic (bit 0x01000000)
 // reads 0x8C000000 on this silicon and can never authorize the PWM, although
 // the donor has already programmed a valid period/duty. Trust the live period.
 if(period && period!=~0U)
  s->adlsPanelPWM=XELP::PanelPWM::select(period,control,0,p.pwmHz,p.activeLowPWM);
 else if(fuseGate)
  s->adlsPanelPWM=XELP::PanelPWM::select(period,control,read(0xC2014),p.pwmHz,p.activeLowPWM);
 uint64_t rec[]{period?uint64_t(1):uint64_t(0),wells,fuse,period,control,uint32_t(p.pwmHz),
  uint32_t(p.activeLowPWM),s->adlsPanelPWM.period,s->adlsPanelPWM.polarity,
  uint32_t(s->adlsPanelPWM.valid())};
 IORegistryEntry::getRegistryRoot()->setProperty("WEXPanelPWMCapture",rec,sizeof(rec));
 f.putPG(power,1);return s->adlsPanelPWM.valid();"""
rep(oldA, newA, "capture")

oldB = """ uint64_t brec[]{uint32_t(captured),uint32_t(targeted),uint32_t(computed),uint32_t(brightness),
  duty,s->adlsPanelPWM.period,s->adlsPanelPWM.polarity};
 IORegistryEntry::getRegistryRoot()->setProperty("WEXBacklightRecord",brec,sizeof(brec));
 if(!computed)return FunctionCast(wrapADLSPanelBacklight,s->orgADLSPanelBacklight)(controller,brightness);
 auto &f=s->tglTCNativeFunctions;f.getPG(power,1);
 const auto wells=FunctionCast(wrapTGLRegisterRead,s->orgTGLRegisterRead)(access,0x45404);
 const auto fuse=FunctionCast(wrapTGLRegisterRead,s->orgTGLRegisterRead)(access,0x42000);
 const bool ready=wells!=~0U && fuse!=~0U && (wells&1) && (fuse&0x01000000);
 if(ready) {
  wrapTGLRegisterWrite(access,0xC8258,duty);
  *reinterpret_cast<uint32_t *>(static_cast<uint8_t *>(controller)+0xE58)=brightness;
 }
 f.putPG(power,1);return ready?0:kIOReturnNotReady;"""

newB = """ static volatile uint32_t backlightCalls;
 const uint32_t callNo=__sync_add_and_fetch(&backlightCalls,1);
 uint64_t brec[]{callNo,uint32_t(captured),uint32_t(targeted),uint32_t(computed),uint32_t(brightness),
  duty,s->adlsPanelPWM.period,s->adlsPanelPWM.polarity};
 IORegistryEntry::getRegistryRoot()->setProperty("WEXBacklightRecord",brec,sizeof(brec));
 if(!computed)return FunctionCast(wrapADLSPanelBacklight,s->orgADLSPanelBacklight)(controller,brightness);
 auto &f=s->tglTCNativeFunctions;f.getPG(power,1);
 const auto read=[&](uint32_t reg){return FunctionCast(wrapTGLRegisterRead,s->orgTGLRegisterRead)(access,reg);};
 const auto ctl=read(0xC8250);
 // The donor programs FREQ/DUTY but leaves BXT_BLC_PWM_CTL disabled on this
 // silicon, so the backlight sits at a fixed PP_CONTROL level. Enable it here.
 uint32_t enabled=0;
 if(!(ctl&0x80000000U)) {
  wrapTGLRegisterWrite(access,0xC8250,0x80000000U|s->adlsPanelPWM.polarity);
  enabled=1;
 }
 wrapTGLRegisterWrite(access,0xC8258,duty);
 *reinterpret_cast<uint32_t *>(static_cast<uint8_t *>(controller)+0xE58)=brightness;
 const auto dutyAfter=read(0xC8258);
 f.putPG(power,1);
 uint64_t wrec[]{callNo,uint32_t(brightness),duty,s->adlsPanelPWM.period,
  s->adlsPanelPWM.polarity,ctl,enabled,dutyAfter};
 IORegistryEntry::getRegistryRoot()->setProperty("WEXPWMWrite",wrec,sizeof(wrec));
 return 0;"""
rep(oldB, newB, "backlight")

cpp.write_text(src)
print("patch2 ok")
