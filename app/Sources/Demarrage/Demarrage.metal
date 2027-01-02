#include <metal_stdlib>
using namespace metal;
#include "DemarrageCommun.h"

struct DmTex {
    texture2d_array<float> nets, flous;
    texture2d<float> lueur, lut;
    float texel(int x, int y, uint i) const { return (x < 0 || y < 0 || x >= 1425 || y >= 579) ? 0.0 : nets.read(uint2(x, y), i).r; }
    float flou(float2 uv, uint i) const { constexpr sampler s(filter::linear, address::clamp_to_zero); return flous.sample(s, uv, i, level(0)).r; }
    float halo(float2 uv) const { constexpr sampler s(filter::linear, address::clamp_to_zero); return lueur.sample(s, uv, level(0)).r; }
    float3 couleur(float u) const { constexpr sampler s(filter::linear, address::clamp_to_edge); return lut.sample(s, float2(u, .5f), level(0)).rgb; }
};

struct DmSommet {
    float4 position [[position]];
    // constantes sur le triangle
    float E [[flat]]; float f [[flat]]; float retrait [[flat]]; float S [[flat]]; float op [[flat]]; float R [[flat]];
    float z [[flat]]; float eclat [[flat]]; float ob [[flat]]; float q [[flat]]; float kl [[flat]]; float kw [[flat]];
    float temps [[flat]]; float grain [[flat]]; float rayon [[flat]]; float L [[flat]]; float H [[flat]];
};

vertex DmSommet demarrageSommet(uint id [[vertex_id]], constant DemarrageEntree& e [[buffer(0)]]) {
    DemarrageImage o = dm_preparer(e);
    DmSommet v;
    v.position = float4(float((id << 1) & 2) * 2.0 - 1.0, float(id & 2) * 2.0 - 1.0, 0.0, 1.0);
    v.E = o.E; v.f = o.f; v.retrait = o.retrait; v.S = o.S; v.op = o.op; v.R = o.R; v.z = o.z; v.eclat = o.eclat;
    v.ob = o.ob; v.q = o.q; v.kl = o.kl; v.kw = o.kw; v.temps = o.temps; v.grain = o.grain;
    v.rayon = o.rayon; v.L = o.L; v.H = o.H;
    return v;
}

fragment float4 demarragePixel(DmSommet v [[stage_in]],
                               texture2d_array<float> nets [[texture(0)]], texture2d_array<float> flous [[texture(1)]],
                               texture2d<float> lueur [[texture(2)]], texture2d<float> lut [[texture(3)]]) {
    DemarrageImage o = {v.E, v.f, v.retrait, v.S, v.op, v.R, v.z, v.eclat, v.ob, v.q, v.kl, v.kw,
                        v.temps, v.grain, v.rayon, v.L, v.H};
    DmTex tex = {nets, flous, lueur, lut};
    return dm_sortie(tex, o, v.position.xy);
}
