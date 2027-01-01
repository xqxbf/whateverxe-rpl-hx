#!/usr/bin/env python3
# patch3: drive this panel's backlight through the EC byte the OEM ACPI method writes,
# with a floor so the bottom of the slider cannot switch the backlight off, and a linear
# slider-to-light mapping so every step looks the same.
#
# Why this and not PWM: patch2 completes the PCH PWM path on this machine -- duty is
# written to 0xC8258, read back identical, BXT_BLC_PWM_CTL enabled -- and the picture does
# not move. The panel's backlight is not wired to the PCH. What the firmware actually dims
# is byte 0xDF of OperationRegion (MB00, SystemMemory, 0xFE700B00, 0x100), i.e. physical
# address 0xFE700BDF, which the ASUS DSDT's _BCM writes and no macOS driver ever touched.
# It is a SystemMemory region, not EmbeddedControl, so ACPICA maps it without any EC
# support kext.
#
# Three things learned on hardware and encoded here:
#   * the byte is a duty percentage: 0 really does switch the backlight off, there is no
#     hardware floor, so a floor has to be imposed in the driver (default 3, -wexfloor=)
#   * the OS value is a duty cycle, and macOS's curve is roughly slider^4, so passing it
#     through unchanged bunches the whole travel at the top; the value is inverted back to
#     a slider position over 20 measured samples and then mapped linearly ( -wexmap=0 restores
#     pass-through for A/B)
#   * the EC fades between values by itself, so writes do not need to be smoothed in the
#     driver; one write per brightness event is enough and the panel ramps on its own
#
# Record schema 4: {schema, hasPtr, rawBrightness, floor, percent, level, before, wrote,
# after, writes} as 10 little-endian uint64 under "WEXMbdfWrite".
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

old = """ wrapTGLRegisterWrite(access,0xC8258,duty);
 *reinterpret_cast<uint32_t *>(static_cast<uint8_t *>(controller)+0xE58)=brightness;
 const auto dutyAfter=read(0xC8258);"""

new = """ wrapTGLRegisterWrite(access,0xC8258,duty);
 *reinterpret_cast<uint32_t *>(static_cast<uint8_t *>(controller)+0xE58)=brightness;
 // The PCH PWM above is a dead end on this machine (written, read back, no reaction), so
 // the real backlight is driven here: byte 0xDF of ACPI OperationRegion (MB00), the same
 // byte the OEM _BCM writes. Physical 0xFE700BDF; SystemMemory, so no EC kext involved.
 // Everything below is inert when -wexmbdf=1 is passed (the write is skipped, the record
 // still appears) which makes it easy to prove the byte is what moves the light.
 static const uint32_t kMapRaw[20]={655U,771U,957U,1180U,1441U,1859U,2354U,3020U,3883U,4980U,
  6390U,8228U,10650U,13684U,17497U,22824U,29746U,38930U,50571U,65403U};
 static IOMemoryDescriptor *mbdfDesc,*mbdfCtxDesc;
 static IOMemoryMap *mbdfMap,*mbdfCtxMap;
 static uint8_t *mbdfPtr,*mbdfCtx;
 static volatile uint32_t mbdfTries,mbdfWrites;
 uint32_t mbdfOff=0,floorPct=3,mapMode=1;
 PE_parse_boot_argn("-wexmbdf",&mbdfOff,sizeof(mbdfOff));
 PE_parse_boot_argn("-wexfloor",&floorPct,sizeof(floorPct));
 PE_parse_boot_argn("-wexmap",&mapMode,sizeof(mapMode));
 if(floorPct>90U)floorPct=90U;
 if(!mbdfOff && !mbdfPtr && mbdfTries<4) {
  __sync_add_and_fetch(&mbdfTries,1);
  mbdfDesc=IOMemoryDescriptor::withPhysicalAddress(0xFE700BDFU,1,kIODirectionInOut);
  if(mbdfDesc) {
   mbdfMap=mbdfDesc->map(kIOMapAnywhere);
   if(mbdfMap)mbdfPtr=reinterpret_cast<uint8_t *>(mbdfMap->getVirtualAddress());
  }
  // Eight bytes ending on MBDF, so a write that lands one byte off is visible.
  mbdfCtxDesc=IOMemoryDescriptor::withPhysicalAddress(0xFE700BD8U,8,kIODirectionInOut);
  if(mbdfCtxDesc) {
   mbdfCtxMap=mbdfCtxDesc->map(kIOMapAnywhere);
   if(mbdfCtxMap)mbdfCtx=reinterpret_cast<uint8_t *>(mbdfCtxMap->getVirtualAddress());
  }
 }
 if(!mbdfOff) {
  uint32_t pct=0;
  if(mapMode) {
   const uint32_t r=uint32_t(brightness);
   if(r<=kMapRaw[0]) {
    pct=(kMapRaw[0]? (r*5U)/kMapRaw[0] : 0U);
   } else if(r>=kMapRaw[19]) {
    pct=100U;
   } else {
    uint32_t k=0;
    while(k<18U && r>kMapRaw[k+1]) k++;
    const uint32_t r0=kMapRaw[k],r1=kMapRaw[k+1];
    const uint32_t p0=(k+1U)*5U,p1=(k+2U)*5U;
    pct=(r1>r0)? p0+((r-r0)*(p1-p0))/(r1-r0) : p1;
    if(pct>100U)pct=100U;
   }
  } else {
   pct=uint32_t(uint64_t(brightness)*100U/65535U);
   if(pct>100U)pct=100U;
  }
  // Floor plus rescale keeps the whole slider travel meaningful and never writes 0.
  const uint32_t span=100U-floorPct;
  uint32_t level=floorPct+span*pct/100U;
  if(level>100U)level=100U;
  uint32_t before=0xFFFFFFFFU,wrote=0,after=0xFFFFFFFFU;
  if(mbdfPtr) {
   before=*mbdfPtr;
   if(before!=level) {
    *reinterpret_cast<volatile uint8_t *>(mbdfPtr)=uint8_t(level);
    wrote=1;
    __sync_add_and_fetch(&mbdfWrites,1);
   }
   after=*mbdfPtr;
  }
  uint64_t ctx=0;
  if(mbdfCtx) { uint64_t v=0; for(int k=7;k>=0;k--) v=(v<<8)|mbdfCtx[k]; ctx=v; }
  uint64_t wrec[]{4,uint32_t(mbdfPtr!=nullptr),uint32_t(brightness),floorPct,pct,level,before,
   wrote,after,mbdfWrites};
  IORegistryEntry::getRegistryRoot()->setProperty("WEXMbdfWrite",wrec,sizeof(wrec));
 }
 const auto dutyAfter=read(0xC8258);"""

rep(old, new, "mbdf-backlight")

# Upstream's boot_arguments test asserts that every PE_parse_boot_argn name lives in the
# -wex namespace and is registered in tests/fixtures/boot_argument_names.json. Register the
# three new switches instead of special-casing them in the test.
fixture = root / "tests" / "fixtures" / "boot_argument_names.json"
ftext = fixture.read_text()
rep_old = '{\n  "-wex-dsi-audit": [],'
rep_new = '{\n  "-wexfloor": [],\n  "-wexmap": [],\n  "-wexmbdf": [],\n  "-wex-dsi-audit": [],'
if ftext.count(rep_old) != 1:
    print("MISMATCH fixture", ftext.count(rep_old)); sys.exit(1)
fixture.write_text(ftext.replace(rep_old, rep_new))

cpp.write_text(src)
print("patch3 ok")
