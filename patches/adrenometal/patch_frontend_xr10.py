#!/usr/bin/env python3
"""Patch NativeBridgeMetalFrontend.mm for iPadOS 17.7.11 (21H461) on metal2vulkan >= 81ced9a1cb:
1. Remap Apple XR10 formats (550..555) in render/tile pipelines (and 552..555 in standalone textures)
   to RGBA16Float / BGRA8Unorm[_sRGB] so QuartzCore's luma_boost_lph framebuffer-fetch pipeline
   compiles cleanly instead of aborting backboardd with 'Metal failed to build render pipeline'.
2. Expand GpuTraceProblem streaming from 2 chunks (176 B) to 4 chunks (352 B).
3. Avoid dup2(fd, STDERR_FILENO) on iOS/iPadOS where backboardd's sandbox denies syscall 90.
"""
import sys
from pathlib import Path

path = Path(sys.argv[1])
s = path.read_text()

# 1. Add helper + remap standalone 552..555 in textureDescriptor
t1_old = """static bool textureDescriptor(MTLTextureDescriptor *d,NmbTextureDescriptor *out) {
 if(!d)return false;
 *out={(uint64_t)d.textureType,(uint64_t)d.pixelFormat,d.width,d.height,d.depth,d.mipmapLevelCount,d.sampleCount,d.arrayLength,(uint64_t)d.usage,(uint64_t)d.resourceOptions,"""
t1_new = """static uint64_t mapWujiXR10Format(uint64_t pf,bool includeTwoPlane) {
 switch(pf) {
  case 552: case 553: return (uint64_t)MTLPixelFormatRGBA16Float;
  case 554: return (uint64_t)MTLPixelFormatBGRA8Unorm;
  case 555: return (uint64_t)MTLPixelFormatBGRA8Unorm_sRGB;
  case 550: return includeTwoPlane ? (uint64_t)MTLPixelFormatBGRA8Unorm : pf;
  case 551: return includeTwoPlane ? (uint64_t)MTLPixelFormatBGRA8Unorm_sRGB : pf;
  default: return pf;
 }
}
static bool textureDescriptor(MTLTextureDescriptor *d,NmbTextureDescriptor *out) {
 if(!d)return false;
 *out={(uint64_t)d.textureType,mapWujiXR10Format((uint64_t)d.pixelFormat,false),d.width,d.height,d.depth,d.mipmapLevelCount,d.sampleCount,d.arrayLength,(uint64_t)d.usage,(uint64_t)d.resourceOptions,"""
assert t1_old in s, "textureDescriptor target not found"
s = s.replace(t1_old, t1_new, 1)

# 2. Remap 550..555 in renderDescriptor
t2_old = """  p->colors[i]={(uint64_t)a.pixelFormat,(uint64_t)a.writeMask,(uint64_t)a.blendingEnabled,(uint64_t)a.sourceRGBBlendFactor,(uint64_t)a.destinationRGBBlendFactor,"""
t2_new = """  p->colors[i]={mapWujiXR10Format((uint64_t)a.pixelFormat,true),(uint64_t)a.writeMask,(uint64_t)a.blendingEnabled,(uint64_t)a.sourceRGBBlendFactor,(uint64_t)a.destinationRGBBlendFactor,"""
assert t2_old in s, "renderDescriptor target not found"
s = s.replace(t2_old, t2_new, 1)

# 3. Remap 550..555 in tile pipeline
t3_old = """ for(unsigned i=0;i<8;i++)p.formats[i]=d.colorAttachments[i].pixelFormat;"""
t3_new = """ for(unsigned i=0;i<8;i++)p.formats[i]=mapWujiXR10Format((uint64_t)d.colorAttachments[i].pixelFormat,true);"""
assert t3_old in s, "tile pipeline target not found"
s = s.replace(t3_old, t3_new, 1)

# 4. Expand GpuTraceProblem to 4 parts (352 chars)
t4_old = """  for(uint64_t part=0;part<2 && part*88<length;++part) {"""
t4_new = """  for(uint64_t part=0;part<4 && part*88<length;++part) {"""
assert t4_old in s, "noteProblem part<2 target not found"
s = s.replace(t4_old, t4_new, 1)

# 5. Guard dup2(fd, STDERR_FILENO) with TARGET_OS_OSX
t5_old = """   if(fd!=STDERR_FILENO){dup2(fd,STDERR_FILENO);close(fd);}"""
t5_new = """#if TARGET_OS_OSX
   if(fd!=STDERR_FILENO){dup2(fd,STDERR_FILENO);close(fd);}
#else
   if(fd!=STDERR_FILENO)close(fd);
#endif"""
assert t5_old in s, "dup2 target not found"
s = s.replace(t5_old, t5_new, 1)

path.write_text(s)
print("PATCHED_FRONTEND_XR10_OK:", path)
