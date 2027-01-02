#include <metal_stdlib>
using namespace metal;

// Layouts shared with core/ (see noolume_core.h).
struct Uniforms {
    float4x4 viewProjection, current, previous, inverse, shadowNear, shadowFar;
    float4 eye, previousEye, sun, screen, player, detail, cut;
    float4 room[4];
    // The moment of the day (core/src/daytime.rs), ratios to the dusk: direct
    // light, ambient light; colour of the disc.
    float4 tintSun, tintSky, disc;
    float4x4 shadowHero, shadowCrowd;
};
// What the sky is baked from.
struct SkyParams {
    float4 sun, key, bandSun, bandAway, zenith, veilAway, veilSun, cloudLit, cloudShade, floor_;
};
struct Ground { packed_float3 position; packed_char4 normal; packed_uchar4 cover;
                float coarseHeight; packed_char4 coarseNormal; packed_uchar4 coarseCover; };
struct Blade { packed_float3 position; packed_uchar4 shape; packed_uchar4 tone; };
struct Vertex { packed_float3 position; packed_float3 normal; packed_uchar4 color; packed_uchar4 extra; };
struct Prop { float4 r0, r1, r2, info; };
struct GrassParams { float width, segments, reach, count; };
// Water on the character (core/src/water.rs), feet first in wet and film.
struct WaterFx { float4 body, state, wet[4], film[4], ripples[16], lamps[6], flow, spots[8]; };
struct Print { float4 at, look; };     // position, yaw; half length, water, pitch
struct Drop { float4 at, motion; };    // position, radius; velocity, landing height

struct Surface {
    float4 color [[color(0)]];
    float2 motion [[color(1)]];
};

constexpr sampler tiled(filter::linear, mip_filter::linear, address::repeat);
constexpr sampler aniso(filter::linear, mip_filter::linear, address::repeat, max_anisotropy(4));
constexpr sampler around(filter::linear, address::clamp_to_zero);
constexpr sampler compare(filter::linear, address::clamp_to_edge, compare_func::less_equal);

// ---------------------------------------------------------------- shared

// `current`, `previous`: x, y and w of the clip position.
static float2 motion_of(float3 current, float3 previous) {
    return previous.xy / previous.z - current.xy / current.z;
}

constexpr sampler panorama(filter::linear, mip_filter::linear, s_address::repeat, t_address::clamp_to_edge);

// The panorama holds the upper half of the sky: azimuth, then the square root
// of the height, which spends its texels near the horizon.
static float2 sky_uv(float3 d) {
    return float2(atan2(d.z, d.x) / 6.2831853 + 0.5, sqrt(saturate(d.y)));
}

static float3 sky_at(float3 d, texture2d<float> sky, float lod) {
    return sky.sample(panorama, sky_uv(normalize(d)), level(lod)).rgb;
}

// Aerial perspective: blue is scattered first, so that far ridges turn blue
// plane after plane, and the haze takes the colour of the sky behind them.
static float3 apply_fog(float3 color, float3 world, constant Uniforms &u, texture2d<float> sky) {
    float3 v = world - u.eye.xyz;
    float distance = length(v);
    if (distance <= 25.0) { return color; }   // nothing of the air shows yet
    float3 d = v / max(distance, 1e-3);
    float low = exp(-max(world.y, 0.0) / 55.0);
    float depth = max(distance - 25.0, 0.0) * (0.00022 + 0.00050 * low);
    float3 through = exp(-depth * float3(0.72, 0.98, 1.38));
    float3 haze = sky_at(float3(d.x, 0.03 + max(d.y, 0.0) * 0.3, d.z), sky, 4.0);
    haze = mix(haze, float3(0.16, 0.20, 0.40) * u.tintSky.rgb, 0.30 * (1.0 - smoothstep(900.0, 3500.0, distance)));
    haze += float3(0.55, 0.24, 0.10) * pow(saturate(dot(d, u.sun.xyz)), 8.0) * 0.5 * u.tintSun.rgb;
    return color * through + haze * (1.0 - through);
}

// Colour of the grass seen from afar: the ground and the last blades share it,
// so the end of the sown area does not show as a band.
//
// The five noise reads are the caller's: implicit ones with `meadow_here`, or
// with explicit derivatives (`meadow_at`) inside a branch. Colours are computed
// in 16 bits, positions stay in 32.
// Colours validated on 02/01 (lanterns and flowers only), docs/tech/couleurs-p3.md.
// Same luminance and (nearly) hue, purer: at least `k`, just past the sRGB edge
// when 1.7 allows it. The negative components are Display P3 in extended sRGB.
static inline float3 purer(float3 c, float k) {
    float y = dot(c, float3(0.2126, 0.7152, 0.0722));
    float past = 1.08 * y / max(y - min(c.r, min(c.g, c.b)), 1.0e-4);
    return y + (c - y) * clamp(max(k, past), 1.0, 1.7);
}
// For flowers only: the caller tells them apart, as straw and dry leaves are as
// saturated as petals. White, cream and greens with more green than red or blue
// come out unchanged.
static inline float3 vivid(float3 c) {
    float hi = max(c.r, max(c.g, c.b));
    float s = (hi - min(c.r, min(c.g, c.b))) / max(hi, 1.0e-4);
    float w = smoothstep(0.5, 0.75, s) * step(c.g, max(c.r, c.b));
    return w > 0.0 ? mix(c, purer(c, 1.3), w) : c;
}

static float3 meadow_mix(float4 mid, float4 patch, float4 grain, float4 drifts, float4 dots, float dry) {
    half3 c = mix(half3(0.115, 0.230, 0.045), half3(0.285, 0.250, 0.098), half(dry));
    c *= 0.68h + half(mid.r) * 0.50h + (half(grain.g) - 0.5h) * 0.45h;
    c = mix(c, half3(0.075, 0.180, 0.040), half(smoothstep(0.55, 0.75, patch.r) * 0.75));
    c = mix(c, half3(0.330, 0.360, 0.060), half(smoothstep(0.56, 0.72, patch.g) * 0.55));
    // Drifts of small flowers, too far to be modelled.
    half drift = half(smoothstep(0.62, 0.74, drifts.g));
    half dot_ = half(smoothstep(0.70, 0.80, dots.b)) * drift * 0.6h;
    half3 petal = patch.b > 0.5 ? half3(0.80, 0.78, 0.66) : half3(0.921, 0.596, -0.119);
    half3 grown = mix(c, petal, dot_ * 0.6h);
    return float3(mix(half3(dot(grown, half3(0.2126, 0.7152, 0.0722))), grown, 0.78h));
}

// `mid` is noise at p / 13, which the ground has already read.
static float3 meadow_here(float2 p, float4 mid, float dry, texture2d<float> noise) {
    return meadow_mix(mid, noise.sample(tiled, p / 41.0 + 0.19), noise.sample(tiled, p / 1.9),
                      noise.sample(tiled, p / 67.0 + 0.53), noise.sample(tiled, p / 5.3), dry);
}

static float4 scaled_noise(float2 p, float2 gx, float2 gy, float size, float shift, texture2d<float> noise) {
    return noise.sample(tiled, p / size + shift, gradient2d(gx / size, gy / size));
}

static float3 meadow_at(float2 p, float2 gx, float2 gy, float dry, texture2d<float> noise) {
    return meadow_mix(scaled_noise(p, gx, gy, 13.0, 0.0, noise), scaled_noise(p, gx, gy, 41.0, 0.19, noise),
                      scaled_noise(p, gx, gy, 1.9, 0.0, noise), scaled_noise(p, gx, gy, 67.0, 0.53, noise),
                      scaled_noise(p, gx, gy, 5.3, 0.0, noise), dry);
}

// Contact occlusion (r) and trodden paths (g) around the player, see core/contact.rs.
static float2 contact_at(float2 p, float4 rect, texture2d<float> map) {
    return map.sample(around, (p - rect.xy) * rect.z, level(0)).rg;
}

// Interleaved gradient noise: the pattern of level of detail hand-overs.
static float dither(float2 pixel) {
    return fract(52.9829189 * fract(dot(pixel, float2(0.06711056, 0.00583715))));
}

// Negative fade keeps the complement of the same pattern, so the two levels
// of a hand-over always cover each pixel once.
// `phase`: on screen, `fract(u.screen.x)`, the temporal jitter, so that the
// upscaler blends the two levels instead of keeping the dots of one pattern;
// zero without jitter, and in the shadow maps, which are kept between frames.
static bool faded(float fade, float2 pixel, float phase) {
    float d = fract(dither(pixel) + phase);
    return fade >= 0.0 ? d >= fade : d < -fade;
}

// What stands between the eye and the walker while the camera cannot back off
// (`cut`: the point on the walker, how far the view is open, 0 to 1): anything
// near the eye or the sight line, short of the walker, dissolves in a dither
// with soft edges. The pattern is shifted from that of level of detail.
static float cut_line(float3 world, float4 eye, float4 cut) {
    if (cut.w <= 0.0) { return 0.0; }
    float3 from = world - eye.xyz;
    float3 to = cut.xyz - eye.xyz;
    float far = length(to);
    float3 axis = to / max(far, 1e-4);
    float along = dot(from, axis);
    float cover = 1.0 - smoothstep(0.4, 0.6, length(from));
    if (along > 0.0) {
        float line = 1.0 - smoothstep(0.45, 0.75, length(from - axis * along));
        cover = max(cover, line * (1.0 - smoothstep(far - 0.6, far - 0.35, along)));
    }
    return cover * cut.w;
}

// The room opened around the walker (`room`: centre and heading; strength of
// its four sides; half sizes and largest strength; low, ceiling, its strength,
// radius): what stands at or beyond a side the eye looks over, and above the
// ceiling it looks down through, dissolves.
static float cut_room(float3 world, constant float4 (&room)[4]) {
    if (room[2].z <= 0.0 || world.y < room[3].x) { return 0.0; }
    float2 d = world.xz - room[0].xy;
    float near = 1.0 - smoothstep(room[3].w - 1.0, room[3].w, length(d));
    if (near <= 0.0) { return 0.0; }
    float2 q = float2(room[0].z * d.x - room[0].w * d.y, room[0].w * d.x + room[0].z * d.y);
    float4 side = smoothstep(room[2].xxyy - 0.3, room[2].xxyy - 0.12, float4(q.x, -q.x, q.y, -q.y)) * room[1];
    float lid = smoothstep(room[3].y - 0.3, room[3].y - 0.15, world.y) * room[3].z;
    return near * max(lid, max(max(side.x, side.y), max(side.z, side.w)));
}

static bool cut_away(float3 world, constant Uniforms &u, float2 pixel) {
    float cover = max(cut_line(world, u.eye, u.cut), cut_room(world, u.room));
    return cover > 0.0 && dither(pixel + float2(47.0, 17.0)) < cover;
}

static float cell_random(float2 c) {
    return fract(sin(dot(c, float2(127.1, 311.7))) * 43758.5453);
}

static float cloud_shade(float3 world, constant Uniforms &u, texture2d<float> noise) {
    float2 p = (world.xz + u.sun.xz * (120.0 - world.y)) / 310.0 + u.eye.w * float2(0.0045, 0.0017);
    float c = noise.sample(tiled, p, level(0)).r * 0.7 + noise.sample(tiled, p * 2.7, level(0)).g * 0.3;
    return 1.0 - smoothstep(0.50, 0.70, c) * 0.55;
}

// Depth (NDC) gained per texture coordinate along the receiving plane of
// normal `n`, for an orthographic light matrix: each PCF read then compares
// with the depth of the plane where it reads.
static float2 receiver_slope(float4x4 m, float3 n) {
    float3 x = float3(m[0][0], m[1][0], m[2][0]), y = float3(m[0][1], m[1][1], m[2][1]);
    float3 z = float3(m[0][2], m[1][2], m[2][2]);   // away from the sun
    float facing = min(dot(n, z), -0.15 * length(z));
    float2 ndc = -float2(dot(n, x) / dot(x, x), dot(n, y) / dot(y, y)) * dot(z, z) / facing;
    return ndc * float2(2.0, -2.0);
}

// `tight`: a receiver that is exactly its own caster (ground, grass): 3 cm of
// bias instead of 22, so that shadows touch the foot of what casts them.
static float shadow_at(float3 world, float3 n, constant Uniforms &u,
                       depth2d<float> near, depth2d<float> far, bool tight = false) {
    float4 p = u.shadowNear * float4(world + n * (tight ? 0.02 : 0.07), 1);
    // The map is a quarter wider than what it shows and centred near the
    // focus, not on it (`core/src/game.rs`): the fade stays around the focus.
    float edge = max(abs(p.x - u.detail.y), abs(p.y - u.detail.z)) * 1.25;
    float out = p.z < 1.0 ? smoothstep(0.72, 0.96, edge) : 1.0;
    float lit = 1.0;
    if (out < 1.0) {
        float2 uv = float2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5);
        float texel = 1.0 / near.get_width();
        float2 slope = 0.0;
        float bias = 0.00025;
        if (tight) {
            float4x4 m = u.shadowNear;
            slope = receiver_slope(m, n);
            bias = 0.03 * length(float3(m[0][2], m[1][2], m[2][2]));
        }
        float z = p.z - bias;
        lit = near.sample_compare(compare, uv, z) * 2.0;
        lit += near.sample_compare(compare, uv + float2(1.4, 0.5) * texel, z + dot(slope, float2(1.4, 0.5) * texel));
        lit += near.sample_compare(compare, uv + float2(-1.4, -0.5) * texel, z + dot(slope, float2(-1.4, -0.5) * texel));
        lit += near.sample_compare(compare, uv + float2(-0.5, 1.4) * texel, z + dot(slope, float2(-0.5, 1.4) * texel));
        lit += near.sample_compare(compare, uv + float2(0.5, -1.4) * texel, z + dot(slope, float2(0.5, -1.4) * texel));
        lit /= 6.0;
    }
    // One cascade melts into the next, and the last one into full light.
    if (out > 0.0) {
        float4 q = u.shadowFar * float4(world + n * 0.5, 1);
        float reach = max(abs(q.x), abs(q.y));
        float behind = 1.0;
        if (reach < 1.0 && q.z < 1.0) {
            float2 uv = float2(q.x * 0.5 + 0.5, 0.5 - q.y * 0.5);
            behind = mix(far.sample_compare(compare, uv, q.z - 0.0008), 1.0, smoothstep(0.75, 1.0, reach));
        }
        lit = mix(lit, behind, out);
    }
    return lit;
}

// Sun left after the shadow maps and the clouds. Where the maps already give
// nothing, the two cloud reads cannot change it (docs/tech/optim-pixels.md, A). Non compilé.
static float sun_through(float3 world, float3 n, constant Uniforms &u,
                         depth2d<float> near, depth2d<float> far, texture2d<float> noise, bool tight = false) {
    float lit = shadow_at(world, n, u, near, far, tight);
    if (lit > 0.0) { lit *= cloud_shade(world, u, noise); }
    return lit;
}

// Moving casters (docs/tech/ombres-mobiles.md): one 1536 x 1024 map, the crowd
// on the left 1024 x 1024, the hero in the 512 x 512 at the top right.
static float mobile_box(float4x4 m, float3 world, float2 origin, float2 size, depth2d<float> moving) {
    float4 q = m * float4(world, 1);
    float reach = max(abs(q.x), abs(q.y));
    if (reach >= 0.99 || q.z <= 0.0 || q.z >= 1.0) { return 1.0; }
    float2 uv = origin + size * float2(q.x * 0.5 + 0.5, 0.5 - q.y * 0.5);
    float2 texel = float2(1.0 / 1536.0, 1.0 / 1024.0);
    float z = q.z - 0.00006;   // 1 cm: receivers never cast into this map
    float lit = moving.sample_compare(compare, uv, z) * 2.0;
    lit += moving.sample_compare(compare, uv + float2(1.4, 0.5) * texel, z);
    lit += moving.sample_compare(compare, uv + float2(-1.4, -0.5) * texel, z);
    lit += moving.sample_compare(compare, uv + float2(-0.5, 1.4) * texel, z);
    lit += moving.sample_compare(compare, uv + float2(0.5, -1.4) * texel, z);
    return mix(lit / 6.0, 1.0, smoothstep(0.85, 0.99, reach));
}

// `sun_through` for what stands still: Pompli, inhabitants and animals shade it.
static float sun_on(float3 world, float3 n, constant Uniforms &u, depth2d<float> near, depth2d<float> far,
                    depth2d<float> moving, texture2d<float> noise, bool tight = false) {
    float lit = sun_through(world, n, u, near, far, noise, tight);
    if (lit > 0.0) {
        lit *= min(mobile_box(u.shadowHero, world, float2(2.0 / 3.0, 0.0), float2(1.0 / 3.0, 0.5), moving),
                   mobile_box(u.shadowCrowd, world, float2(0.0), float2(2.0 / 3.0, 1.0), moving));
    }
    return lit;
}

// The light volume holds three slabs along z on one grid of probes.
static float3 slab_uv(float3 uvw, texture3d<float> volume, int slab) {
    float half_texel = 1.5 / float(volume.get_depth());
    return float3(uvw.xy, (clamp(uvw.z, half_texel, 1.0 - half_texel) + float(slab)) / 3.0);
}

// Every lamp of the village, baked (scripts/bake_light.py): irradiance and the
// direction it comes from. Two reads whatever the number of lamps, one where no
// lamp reaches, none outside the village. A negative half side switches them
// off, to measure what they cost on the device.
static float3 lamp_light(float3 world, float3 n, texture3d<float> volume, float4 area) {
    constexpr sampler smooth_(filter::linear, address::clamp_to_edge);
    if (area.z <= 0.0) { return 0.0; }
    float3 at = world + n * 0.25;
    float3 uvw = float3((at.x - area.x) / (2.0 * area.z) + 0.5, (at.y - area.w) / 8.0,
                        (at.z - area.y) / (2.0 * area.z) + 0.5);
    if (any(uvw < 0.0) || any(uvw > 1.0)) { return 0.0; }
    float3 c = volume.sample(smooth_, slab_uv(uvw, volume, 1), level(0)).rgb;
    c *= c * 6.0;
    if (max3(c.r, c.g, c.b) < 0.004) { return 0.0; }
    float4 aim = volume.sample(smooth_, slab_uv(uvw, volume, 2), level(0));
    float3 from = aim.rgb * 2.0 - 1.0;
    float facing = saturate(dot(n, from * rsqrt(max(dot(from, from), 1e-4))) * 0.75 + 0.25);
    return c * mix(0.65, facing * 1.4, aim.a);
}

// Lamp light on an upward blade: one read, no direction (grass is vertex bound).
static float3 lamp_glow(float3 world, texture3d<float> volume, float4 area) {
    constexpr sampler smooth_(filter::linear, address::clamp_to_edge);
    if (area.z <= 0.0) { return 0.0; }
    float3 uvw = float3((world.x - area.x) / (2.0 * area.z) + 0.5, (world.y + 0.25 - area.w) / 8.0,
                        (world.z - area.y) / (2.0 * area.z) + 0.5);
    if (any(uvw < 0.0) || any(uvw > 1.0)) { return 0.0; }
    float3 c = volume.sample(smooth_, slab_uv(uvw, volume, 1), level(0)).rgb;
    return c * c * 6.0;
}

// Bounced sun (rgb) and share of the sky seen (a). `area`: anchor of the
// village in x, z, its half extent, its height. Outside: open field.
static float4 indirect(float3 world, float3 n, texture3d<float> volume, float4 area) {
    constexpr sampler smooth_(filter::linear, address::clamp_to_edge);
    float4 open = float4(0.070, 0.055, 0.042, 1.0);
    if (area.z == 0.0) { return open; }
    float half_side = abs(area.z);
    float3 at = world + n * 0.45;
    float3 uvw = float3((at.x - area.x) / (2.0 * half_side) + 0.5, (at.y - area.w) / 8.0,
                        (at.z - area.y) / (2.0 * half_side) + 0.5);
    float edge = max(abs(uvw.x - 0.5), abs(uvw.z - 0.5));
    float inside = (1.0 - smoothstep(0.42, 0.49, edge)) * (1.0 - smoothstep(0.85, 1.0, uvw.y));
    if (inside <= 0.0) { return open; }
    float4 probe = volume.sample(smooth_, slab_uv(uvw, volume, 0), level(0));
    float4 baked = float4(probe.rgb * probe.rgb * 4.2, pow(saturate(probe.a / 0.92), 1.6));
    return mix(open, baked, inside);
}

// Lighting is colour: computed in 16 bits, as Apple GPUs prefer.
static half3 ambient_light(half3 n, half4 gi, constant Uniforms &u) {
    half3 sky = half3(0.23, 0.32, 0.66) * (0.62h + 0.55h * n.y) * gi.a * half3(u.tintSky.rgb);
    // Bounced light keeps a little of the colour it left, not all of it.
    half3 ground = mix(half3(dot(gi.rgb, half3(0.2126, 0.7152, 0.0722))), gi.rgb, 0.6h) * (1.0h - 0.35h * n.y);
    // The bounce was baked for the dusk: sun and sky share its change.
    ground *= half3((u.tintSun.rgb + u.tintSky.rgb) * 0.5);
    return sky * 0.80h + ground * 1.15h + half3(0.028, 0.028, 0.040);
}

static float3 indoor_light(float3 albedo, float3 n, float ao, float lamp, constant Uniforms &u) {
    half3 day = half3(0.22, 0.24, 0.34) * (0.82h + 0.18h * half(n.y)) * half3(u.tintSky.rgb);
    return float3(half3(albedo) * (day * half(ao) + half3(1.95, 1.18, 0.55) * half(lamp) * mix(0.35h, 1.0h, half(ao))));
}

static float3 light_in(float3 albedo, float3 n, float lit, float ao, float4 gi, constant Uniforms &u) {
    half wrap = saturate((half(dot(n, u.sun.xyz)) + 0.12h) / 1.12h);
    return float3(half3(albedo) * (half3(2.90, 1.80, 1.08) * half3(u.tintSun.rgb) * wrap * half(lit) + ambient_light(half3(n), half4(gi), u) * half(ao)));
}

static float3 light(float3 albedo, float3 n, float lit, float ao, constant Uniforms &u) {
    return light_in(albedo, n, lit, ao, float4(0.11, 0.105, 0.05, 1.0), u);
}

// Linear, unclamped: the tone curve comes after MetalFX.
static float4 finish(float3 color, float3 world, constant Uniforms &u, texture2d<float> sky) {
    return float4(apply_fog(color, world, u, sky) * u.sun.w, 1);
}

// Slow large gusts that travel across the land, plus a local flutter.
static float2 wind_at(float2 p, float time, float phase, float strength, texture2d<float> noise) {
    const float2 direction = float2(0.86, 0.51);
    float gust = noise.sample(tiled, (p - direction * time * 5.5) / 46.0, level(0)).r;
    float wave = noise.sample(tiled, (p - direction * time * 3.2) / 13.0, level(0)).g;
    float push = 0.10 + smoothstep(0.35, 0.75, gust) * 0.55 + (wave - 0.5) * 0.45;
    float flutter = sin(time * 3.7 + phase * 6.283 + dot(p, direction) * 1.9) * 0.07;
    return (direction * (push + flutter) + float2(-direction.y, direction.x) * flutter * 0.8) * strength;
}

// ---------------------------------------------------------------- scanned ground

// Layers of the `ground_1024` array (art/nature/out/catalog.json).
constant uint G_LITTER = 2, G_PATH = 3, G_MUD = 4, G_GRAVEL = 5, G_ROCK = 6, G_GRASS = 7;
constant float G_SIDE = 2.2;   // metres covered by one tile

struct Matter { float3 albedo; float3 normal; float3 orm; };   // orm: occlusion, roughness, height

static Matter matter(uint layer, float2 uv, float2 dx, float2 dy, texture2d_array<float> albedo,
                     texture2d_array<float> normals, texture2d_array<float> orm) {
    Matter m;
    m.albedo = albedo.sample(aniso, uv, layer, gradient2d(dx, dy)).rgb;
    m.normal = normals.sample(tiled, uv, layer, gradient2d(dx, dy)).rgb * 2.0 - 1.0;
    m.orm = orm.sample(tiled, uv, layer, gradient2d(dx, dy)).rgb;
    return m;
}

// ---------------------------------------------------------------- ground

struct GroundOut {
    float4 position [[position]];
    float3 world;
    float3 normal;
    float4 cover;
    float3 current;
    float3 previous;
};

// 0 near, 1 where the vertex stands on the parent node's grid. The quadtree
// merges a node of side s once its parent is 1.8 s away: every vertex is then at
// least that far, and a coarser neighbour's shared edge too (no crack).
static float ground_morph(Ground g, float2 eye) {
    float level = float(g.normal[3]), side = 32.0 * exp2(level);
    if (level > 4.5) { return 0.0; }   // the roots never merge
    return saturate((length(float3(g.position).xz - eye) - 1.2 * side) / (0.55 * side));
}

vertex GroundOut ground_vertex(uint id [[vertex_id]], const device Ground *v [[buffer(0)]],
                               constant Uniforms &u [[buffer(1)]]) {
    GroundOut o;
    o.world = float3(v[id].position);
    // Towards the parent's grid before the quadtree merges this node into it:
    // the ground never changes shape at once.
    float k = ground_morph(v[id], u.eye.xz);
    o.world.y = mix(o.world.y, v[id].coarseHeight, k);
    o.normal = mix(float3(char3(v[id].normal[0], v[id].normal[1], v[id].normal[2])),
                   float3(char3(v[id].coarseNormal[0], v[id].coarseNormal[1], v[id].coarseNormal[2])), k) / 127.0;
    o.cover = mix(float4(uchar4(v[id].cover)), float4(uchar4(v[id].coarseCover)), k) / 255.0;
    o.position = u.viewProjection * float4(o.world, 1);
    o.current = (u.current * float4(o.world, 1)).xyw;
    o.previous = (u.previous * float4(o.world, 1)).xyw;
    return o;
}

fragment Surface ground_fragment(GroundOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                 depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]],
                                 texture2d<float> noise [[texture(2)]], texture2d<float> contacts [[texture(3)]],
                                 constant float4 &rect [[buffer(2)]], constant float4 &area [[buffer(5)]],
                                 texture2d<float> sky [[texture(7)]], texture3d<float> volume [[texture(9)]],
                                 texture2d_array<float> g_albedo [[texture(13)]],
                                 texture2d_array<float> g_normal [[texture(14)]],
                                 texture2d_array<float> g_orm [[texture(15)]]) {
    float3 n = normalize(in.normal);
    float2 p = in.world.xz;
    float2 contact = contact_at(p, rect, contacts);
    float distance = length(in.world - u.eye.xyz);
    float4 broad = noise.sample(tiled, p / 97.0);
    float4 mid = noise.sample(tiled, p / 13.0);
    float4 fine = noise.sample(tiled, p / 2.3);
    float4 grain = noise.sample(tiled, p / 0.55);

    bool scanned = u.detail.w > 0.5;
    float dry = saturate(in.cover.y + (broad.g - 0.5) * 0.9);
    float steep = smoothstep(0.20, 0.36, 1.0 - n.y + (mid.b - 0.5) * 0.14);
    float snow = smoothstep(0.35, 0.65, in.cover.w + (mid.r - 0.5) * 0.5) * (1.0 - steep * 0.7);
    float beach = smoothstep(0.25, 0.75, in.cover.z + (fine.g - 0.5) * 0.9 + (mid.r - 0.5) * 0.6);
    float path = smoothstep(0.12, 0.62, contact.y + (fine.r - 0.5) * 0.45);
    float2 cobble = float2(0);
    float2 relief = float2(0);   // tangent normal of the scanned matter
    float cavity = 1.0;
    float3 albedo;
    float3 meadow = meadow_here(p, mid, dry, noise);
    float2 uv = p / G_SIDE, dx = dfdx(uv), dy = dfdy(uv);
    if (scanned) {
        // Meadow underneath, and the one other ground that weighs most here:
        // never more than two matters, six texture reads.
        float earth = smoothstep(0.58, 0.76, noise.sample(tiled, p / 4.1 + 0.27).g);
        uint other = G_MUD;
        float weight = earth * 0.8;
        if (in.cover.x > weight) { other = G_LITTER; weight = in.cover.x; }
        if (beach > weight) { other = G_GRAVEL; weight = beach; }
        if (path > weight) { other = mid.g > 0.52 ? G_GRAVEL : G_PATH; weight = path; }
        if (steep > weight) { other = G_ROCK; weight = steep; }
        float3 tint = mix(float3(dot(meadow, float3(0.2126, 0.7152, 0.0722))), meadow, 0.85);
        float3 grass = mix(tint * 0.75, float3(0.10, 0.13, 0.05), dry * 0.3);
        float3 under = grass, over = grass;
        float2 under_n = float2(0), over_n = float2(0);
        float under_c = 1.0, over_c = 1.0, under_h = 0.5, over_h = 0.5;
        if (weight < 0.98) {
            Matter m = matter(G_GRASS, uv, dx, dy, g_albedo, g_normal, g_orm);
            float lum = dot(m.albedo, float3(0.2126, 0.7152, 0.0722));
            under = mix(m.albedo, tint * (0.35 + lum * 4.0), 0.45);
            under_n = m.normal.xy; under_c = m.orm.r; under_h = m.orm.b;
        }
        if (weight > 0.02) {
            Matter m = matter(other, uv + 0.37, dx, dy, g_albedo, g_normal, g_orm);
            over = m.albedo;
            over_n = m.normal.xy; over_c = m.orm.r; over_h = m.orm.b;
        }
        // The higher relief wins inside the band: stones stand out of the grass.
        float share = saturate((weight - 0.5) * 2.2 + 0.5 + (over_h - under_h) * 1.4 * weight * (1.0 - weight) * 4.0);
        albedo = mix(under, over, share) * (0.80 + broad.r * 0.25 + mid.r * 0.2);
        relief = mix(under_n, over_n, share);
        cavity = mix(under_c, over_c, share);
    } else {
        float3 soil = mix(float3(0.070, 0.140, 0.022), float3(0.220, 0.160, 0.048), dry);
        // Short growth between the tufts.
        soil *= 0.55 + fine.b * 0.6 + grain.g * 0.45;
        // Fallen blades and thatch: thin crossed streaks, close to the eye only.
        float close = 1.0 - smoothstep(6.0, 18.0, distance);
        float straw = 0.0;
        if (close > 0.0) {
            straw = max(smoothstep(0.62, 0.80, noise.sample(tiled, float2(p.x + p.y, (p.x - p.y) * 9.0) / 5.0, level(1)).b),
                        smoothstep(0.64, 0.80, noise.sample(tiled, float2((p.x - p.y) * 0.8 + p.y, p.x * 8.0) / 4.3 + 0.31, level(1)).b));
        }
        soil = mix(soil * (1.0 - 0.25 * close), mix(float3(0.16, 0.30, 0.04), float3(0.42, 0.30, 0.09), dry), straw * close * 0.7);
        // Under the tufts the ground already has the colour of the meadow, more so
        // with distance, so the end of the blades does not show.
        albedo = mix(mix(soil, meadow * 0.62, 0.45), meadow, smoothstep(8.0, 42.0, distance));
        if (close > 0.0) {
            // Clover carpets, bare crumbs of earth, fallen petals.
            float clover = smoothstep(0.55, 0.68, noise.sample(tiled, p / 7.3 + 0.61).r);
            float2 c = float2(p.x * 0.80 - p.y * 0.60, p.x * 0.60 + p.y * 0.80) / 0.11
                + (noise.sample(tiled, p / 0.9).rg - 0.5) * 2.2;
            float2 id = floor(c);
            float r = cell_random(id);
            float2 q = fract(c) - 0.5 - (float2(r, fract(r * 9.7)) - 0.5) * 0.45;
            float lobes = 0.30 + 0.13 * cos(atan2(q.y, q.x) * 3.0 + r * 40.0);
            float leaf = (1.0 - smoothstep(lobes - 0.10, lobes + 0.05, length(q))) * step(0.35, fract(r * 3.1));
            albedo = mix(albedo, float3(0.070, 0.200, 0.040) * (0.8 + r * 0.6), leaf * clover * close * 0.7);
            float earth = smoothstep(0.60, 0.74, noise.sample(tiled, p / 4.1 + 0.27).g);
            albedo = mix(albedo, float3(0.165, 0.100, 0.050) * (0.6 + grain.a * 0.8), earth * close * 0.75);
            float petal = step(0.993, fract(r * 5.3)) * leaf * close;
            albedo = mix(albedo, fract(r * 31.0) > 0.5 ? float3(1.025, 0.575, 0.640) : float3(0.92, 0.88, 0.70), petal);
        }
        float3 forest = mix(float3(0.060, 0.050, 0.022), float3(0.075, 0.125, 0.030), smoothstep(0.4, 0.65, mid.g));
        forest = mix(forest, float3(0.170, 0.085, 0.030), smoothstep(0.66, 0.80, fine.r));
        albedo = mix(albedo, forest, in.cover.x * 0.85);
        float3 sand = float3(0.36, 0.27, 0.15) * (0.6 + grain.a * 0.55 + fine.r * 0.35);
        float pebble = smoothstep(0.62, 0.74, grain.b);
        sand = mix(sand, float3(0.23, 0.21, 0.19), pebble * 0.8);
        albedo = mix(albedo, mix(sand, soil, smoothstep(0.55, 0.75, mid.b) * 0.7), beach);
        // Bare rock with strata on steep slopes.
        float strata = noise.sample(tiled, float2(in.world.y / 9.0, (p.x + p.y) / 140.0)).g;
        float3 rock = mix(float3(0.135, 0.125, 0.135), float3(0.33, 0.29, 0.25), strata) * (0.7 + mid.r * 0.6);
        albedo = mix(albedo, rock, steep);
        albedo = mix(albedo, float3(0.66, 0.70, 0.84), snow);
    }
    if (scanned) { albedo = mix(albedo, float3(0.66, 0.70, 0.84), snow); }

    // Far away: a patchwork of fields and woods, so that the hills do not
    // read as one pale sheet.
    float far_land = smoothstep(55.0, 130.0, distance) * (1.0 - steep) * (1.0 - snow) * (1.0 - beach);
    if (far_land > 0.0) {
        float2 field = noise.sample(tiled, p / 310.0 + 0.17).rg;
        albedo *= mix(float3(1.0), mix(float3(0.78, 0.96, 0.80), float3(1.35, 1.10, 0.66), smoothstep(0.38, 0.62, field.x)), far_land);
        float wood = smoothstep(0.50, 0.58, noise.sample(tiled, p / 173.0 + 0.43).b + (field.y - 0.5) * 0.3);
        float crowns = noise.sample(tiled, p / 21.0).a;
        albedo = mix(albedo, float3(0.030, 0.075, 0.032) * (0.45 + crowns * 1.5), wood * far_land * 0.9);
    }

    // Trodden earth with flat stones, and a ragged grassy edge.
    if (!scanned && path > 0.0) {
        float3 earth = float3(0.290, 0.195, 0.105) * (0.70 + mid.g * 0.35 + grain.a * 0.3);
        float2 c = p / 0.27 + (noise.sample(tiled, p / 1.3).rg - 0.5) * 0.8;
        float2 base = floor(c);
        float first = 9.0, second = 9.0, r = 0.0;
        float2 away = float2(0);
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                float2 id = base + float2(i, j);
                float h = cell_random(id);
                float2 d = c - id - 0.15 - 0.7 * float2(h, fract(h * 13.7));
                float l = length(d);
                if (l < first) { second = first; first = l; r = h; away = d; }
                else if (l < second) { second = l; }
            }
        }
        float stone = smoothstep(0.04, 0.16, second - first) * step(0.12, fract(r * 3.3))
            * (1.0 - smoothstep(25.0, 45.0, distance));
        float3 rock = mix(float3(0.34, 0.27, 0.19), float3(0.27, 0.25, 0.25), fract(r * 7.0));
        rock = mix(rock, float3(0.36, 0.23, 0.19), step(0.82, fract(r * 11.0)));
        float3 joint = mix(earth * 0.65, float3(0.060, 0.120, 0.025), smoothstep(0.45, 0.65, fine.g));
        earth = mix(joint, rock * (0.80 + grain.a * 0.3 + fine.b * 0.2), stone);
        cobble = away * smoothstep(0.18, 0.55, first) * stone * path;
        albedo = mix(albedo, earth, path);
    }

    float wet = 1.0 - smoothstep(0.02, 0.28, in.world.y);
    albedo *= 1.0 - wet * 0.45;
    // Caustics: thin bright lines where two drifting fields cross.
    if (in.world.y < -0.02) {
        float c1 = noise.sample(tiled, p / 1.1 + u.eye.w * float2(0.031, 0.019), level(1.0)).r;
        float c2 = noise.sample(tiled, p / 0.8 - u.eye.w * float2(0.023, 0.037), level(1.0)).g;
        float caustic = pow(1.0 - saturate(abs(c1 - c2) * 4.0), 6.0);
        albedo *= 1.0 + caustic * 0.7 * smoothstep(-1.2, -0.05, in.world.y);
    }

    // Gullies and ledges on far rock, where the mesh is too coarse to show them.
    float massif = steep * smoothstep(120.0, 300.0, distance);
    if (massif > 0.0) {
        float2 a = noise.sample(tiled, float2(p.x + p.y * 0.3, in.world.y * 3.0) / 190.0).rg;
        float2 b = noise.sample(tiled, float2(p.y - p.x * 0.4, in.world.y * 2.0) / 61.0).gb;
        albedo *= 1.0 + massif * ((a.x - 0.5) * 0.55 + (b.x - 0.5) * 0.25);
        n = normalize(n + float3(a.y - 0.5, 0, b.y - 0.5) * massif * 0.8);
    }
    float2 bump = (fine.rg - 0.5) * 0.7 + (grain.rg - 0.5) * 0.5 * (1.0 - smoothstep(10.0, 30.0, distance));
    bump += (mid.gb - 0.5) * (0.3 + steep);
    bump = mix(bump, cobble * 1.4, path * 0.8);
    // Image up is towards -z when the matter is laid from above.
    if (scanned) { bump = bump * 0.25 + float2(relief.x, -relief.y) * 0.9; }
    float3 bumped = normalize(n + float3(bump.x, 0, bump.y));
    // Turned from the sun past the wrap of `light_in`: no lookup.
    float lit = 0.0;
    if (half(dot(bumped, u.sun.xyz)) + 0.12h > 0.0h) { lit = sun_on(in.world, n, u, near, far, moving, noise, true); }
    float ao = (1.0 - (1.0 - smoothstep(20.0, 60.0, distance)) * (scanned ? 0.0 : 0.22)) * (1.0 - contact.x * 0.68) * cavity;
    float3 color = light_in(albedo, bumped, lit * (1.0 - contact.x * 0.45), ao,
                            indirect(in.world, n, volume, area), u);
    color += albedo * lamp_light(in.world, bumped, volume, area) * ao;
    // Soaked sand just above the water mirrors the sky at grazing angles.
    if (wet > 0.0 && in.world.y > -0.01) {
        float3 eye = normalize(u.eye.xyz - in.world);
        float3 mirrored = reflect(-eye, n);
        float grazing = 0.02 + 0.98 * pow(1.0 - saturate(dot(n, eye)), 5.0);
        color += sky_at(float3(mirrored.x, abs(mirrored.y), mirrored.z), sky, 3.0) * grazing * wet * 0.6;
    }

    Surface s;
    s.color = finish(color, in.world, u, sky);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

vertex float4 ground_shadow_vertex(uint id [[vertex_id]], const device Ground *v [[buffer(0)]],
                                   constant float4x4 &light [[buffer(1)]], constant float4 &eye [[buffer(3)]]) {
    float3 p = float3(v[id].position);
    p.y = mix(p.y, v[id].coarseHeight, ground_morph(v[id], eye.xz));
    return light * float4(p, 1);
}

// ---------------------------------------------------------------- grass

struct GrassOut {
    float4 position [[position]];
    float3 world;
    half3 normal;
    half3 color;
    half2 shade;    // height along the blade, ambient occlusion
    half3 glow;     // lamp light, read once per vertex
    half cloud;     // cloud shade: it varies over metres, a vertex is enough
    float3 current;
    float3 previous;
};

static float3 bezier(float3 a, float3 b, float3 c, float t) {
    return mix(mix(a, b, t), mix(b, c, t), t);
}

// Knee and tip of a blade, shared by the cull kernel and the vertex shader.
// Kinds: 3 broken blade, 4 lying straw, 5 low rosette. Every shape stays within
// the reach `grass_cull` assumes (core/tests/grass_cull_bound.rs).
static void blade_shape(uint kind, float3 root, float2 facing, float2 lean, float height,
                        thread float3 &knee, thread float3 &tip) {
    float l = length(lean);
    knee = root + float3(lean.x * height * 0.12, height * 0.66, lean.y * height * 0.12);
    tip = root + float3(lean.x * height * 0.75, height * max(0.25, 1.0 - 0.34 * l * l), lean.y * height * 0.75);
    float3 ahead = float3(facing.x, 0, facing.y), blown = float3(lean.x, 0, lean.y), up = float3(0, 1, 0);
    if (kind == 3) {
        knee = root + height * (blown * 0.10 + up * 0.72);
        tip = root + height * (ahead * 0.40 + blown * 0.30 + up * 0.42);
    } else if (kind == 4) {
        knee = root + height * (ahead * 0.35 + blown * 0.04 + up * 0.20);
        tip = root + height * (ahead * 0.85 + blown * 0.07 + up * 0.10);
    } else if (kind == 5) {
        knee = root + height * (ahead * 0.40 + up * 0.70);
        tip = root + height * (ahead * 0.95 + up * 0.30);
    }
}

// Everything that is the same for the 3 to 7 vertices of a blade, computed once
// per blade and per frame: eleven texture reads that the vertex shader repeated.
struct BladeState {
    float2 lean, before;   // where the tip goes, now and at the previous frame
    float2 facing;
    float height, contact;
    half2 cloud;   // at the root and at the tip
    packed_uchar4 tint;     // half the tint: it goes past 1
    packed_uchar4 meadow;   // square root of the meadow colour at the root
    packed_half3 glow_root, glow_tip;
};
static_assert(sizeof(BladeState) == 56, "bladeStateStride in Renderer.swift");

// A blade stays inside the hull of its root, knee and tip, thickened by its half
// width: out of view when all three points are beyond one plane by more than it.
static bool blade_out(float3 root, float3 knee, float3 tip, float width, float3 eye, float4x4 viewProjection) {
    float4x4 t = transpose(viewProjection);
    float farthest = max(distance(eye, root), max(distance(eye, knee), distance(eye, tip)));
    float radius = max(0.02 * width, farthest * 0.00055) * 1.01 + 0.01;
    float4 planes[6] = { t[3] + t[0], t[3] - t[0], t[3] + t[1], t[3] - t[1], t[2], t[3] - t[2] };
    for (int k = 0; k < 6; k++) {
        float limit = -radius * length(planes[k].xyz);
        if (dot(planes[k], float4(root, 1)) < limit && dot(planes[k], float4(knee, 1)) < limit
            && dot(planes[k], float4(tip, 1)) < limit) { return true; }
    }
    return false;
}

// Early form of `blade_out`, from the root alone: knee and tip stay within
// `reach` of it, so a root farther than that beyond a plane (plus the largest
// radius `blade_out` could give) means all three points are out. Rejects only
// blades `blade_out` would reject. Non compilé.
static bool root_out(float3 root, float reach, float width, float3 eye, float4x4 viewProjection) {
    float4x4 t = transpose(viewProjection);
    float radius = max(0.02 * width, (distance(eye, root) + reach) * 0.00055) * 1.01 + 0.01;
    float4 planes[6] = { t[3] + t[0], t[3] - t[0], t[3] + t[1], t[3] - t[1], t[2], t[3] - t[2] };
    for (int k = 0; k < 6; k++) {
        if (dot(planes[k], float4(root, 1)) < -(radius + reach) * length(planes[k].xyz)) { return true; }
    }
    return false;
}

// Also lists the blades in view, for an indirect draw of those alone.
kernel void grass_cull(const device Blade *blades [[buffer(0)]], constant Uniforms &u [[buffer(1)]],
                          constant GrassParams &g [[buffer(2)]], constant float4 &rect [[buffer(3)]],
                          device BladeState *states [[buffer(4)]], constant float4 &area [[buffer(5)]],
                          texture2d<float> noise [[texture(2)]], texture2d<float> contacts [[texture(3)]],
                          texture3d<float> volume [[texture(9)]], device uint *visible [[buffer(6)]],
                          device atomic_uint *drawn [[buffer(7)]], uint instance [[thread_position_in_grid]]) {
    if (instance >= uint(g.count)) { return; }   // whole threadgroups only (simulator)
    Blade blade = blades[instance];
    float3 root = float3(blade.position);
    float4 shape = float4(uchar4(blade.shape)) / 255.0;
    float phase = float(blade.tone[3]) / 255.0;
    uint kind = blade.shape[3] & 7;
    float curve = float(blade.shape[3] >> 3) / 31.0;   // shared by a clump
    float yaw = shape.x * 6.2831853;

    float distance = length(root.xz - u.eye.xz);
    float height = shape.y * 1.2;
    height *= 1.0 - smoothstep(g.reach * 0.55, g.reach * 0.96, distance);
    // The last blades of the drawn prefix grow in instead of popping.
    height *= 0.45 + 0.55 * saturate((g.count - float(instance)) / (g.count * 0.12 + 1.0));
    float bend = 0.18 + mix(fract(phase * 7.13), curve, 0.65) * 0.55;
    if (kind == 1) { bend *= 0.45; }
    if (kind == 2) { bend = 0.55 + bend * 0.6; }

    // Out of view whatever the stature, the contact and the wind: no texture
    // read for this blade. 1.68 = 1.40 * 1.20, the tallest stature below;
    // 0.95 bounds the length of `wind_at` for a strength of 1.
    float lean = bend + 0.95 * abs(u.player.w);
    float reach = height * 1.68 * sqrt(1.0 + 0.5625 * lean * lean) * 1.01;
    if (root_out(root, reach, g.width, u.eye.xyz, u.viewProjection)) { return; }

    // Meadow and short lawn alternate; nothing tall on a path or against a wall.
    float2 contact = contact_at(root.xz, rect, contacts);
    float stature = noise.sample(tiled, root.xz / 9.0 + 0.13, level(0)).g;
    float broad = noise.sample(tiled, root.xz / 31.0 + 0.71, level(0)).r;
    height *= mix(0.40, 1.40, smoothstep(0.30, 0.68, stature)) * (0.8 + 0.4 * broad);
    height *= 1.0 - smoothstep(0.08, 0.45, contact.y);
    height *= 1.0 - contact.x * 0.30;

    yaw += (fract(phase * 13.7) - 0.5) * 2.4;
    float2 facing = float2(cos(yaw), sin(yaw));

    BladeState s;
    s.facing = facing;
    s.height = height;
    s.contact = contact.x;
    s.lean = facing * bend + wind_at(root.xz, u.eye.w, phase, u.player.w, noise);
    s.before = facing * bend + wind_at(root.xz, u.previousEye.w, phase, u.player.w, noise);
    float3 knee, tip;
    blade_shape(kind, root, facing, s.lean, height, knee, tip);
    // Unlisted blades are never drawn: the rest of their state is not needed.
    if (blade_out(root, knee, tip, g.width, u.eye.xyz, u.viewProjection)) { return; }
    visible[atomic_fetch_add_explicit(drawn, 1, memory_order_relaxed)] = instance;
    // Drifts of darker clover green and of sunny straw.
    float4 patch = noise.sample(tiled, root.xz / 41.0 + 0.19, level(0));
    float3 tint = mix(float3(1), float3(0.55, 0.78, 0.85), smoothstep(0.52, 0.72, patch.r))
                  * mix(float3(1), float3(1.28, 1.14, 0.74), smoothstep(0.55, 0.72, patch.g));
    s.tint = packed_uchar4(uchar4(float4(saturate(tint * 0.5), 0) * 255.0 + 0.5));
    // The colour of the ground this blade grows from, once per blade: the same
    // five reads the ground makes, with the ground's dryness (the sown tone is
    // 0.8 of it, plus the noise and the clump of the blade).
    float dry = saturate(float(blade.tone[0]) / 255.0 * 1.25);
    float3 meadow = meadow_mix(noise.sample(tiled, root.xz / 13.0, level(0)), patch,
                               noise.sample(tiled, root.xz / 1.9, level(0)),
                               noise.sample(tiled, root.xz / 67.0 + 0.53, level(0)),
                               noise.sample(tiled, root.xz / 5.3, level(0)), dry);
    s.meadow = packed_uchar4(uchar4(float4(sqrt(saturate(meadow)), 0) * 255.0 + 0.5));
    // Cloud shade and lamp light vary little along a blade: root and tip, then
    // interpolated. (The cloud alone at the root shows: it is read along the
    // sun, so height moves it.)
    s.cloud = half2(cloud_shade(root, u, noise), cloud_shade(tip, u, noise));
    s.glow_root = half3(lamp_glow(root, volume, area));
    s.glow_tip = half3(lamp_glow(tip, volume, area));
    states[instance] = s;
}

vertex GrassOut grass_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                             const device Blade *blades [[buffer(0)]],
                             constant Uniforms &u [[buffer(1)]],
                             constant GrassParams &g [[buffer(2)]],
                             const device BladeState *states [[buffer(4)]],
                             const device uint *visible [[buffer(5)]]) {
    uint index = visible[instance];
    Blade blade = blades[index];
    BladeState s = states[index];
    float3 root = float3(blade.position);
    float4 shape = float4(uchar4(blade.shape)) / 255.0;
    float4 tone = float4(uchar4(blade.tone)) / 255.0;
    uint kind = blade.shape[3] & 7;
    float phase = tone.w;
    float height = s.height;
    float2 facing = s.facing;

    float segments = g.segments;
    uint row = id / 2;
    float t = min(float(row) / segments, 1.0);
    float side = (id & 1) ? 1.0 : -1.0;
    if (id >= uint(segments) * 2) { side = 0.0; t = 1.0; }
    // A blade folds into the shape with one segment less before its cell is
    // drawn with it (planner: 3 segments under 16 m, 2 under 36 m).
    if (segments > 1.5) {
        float2 band = segments > 2.5 ? float2(9.0, 14.0) : float2(28.0, 34.0);
        float fold = saturate((length(root.xz - u.eye.xz) - band.x) / (band.y - band.x));
        t = mix(t, min(float(row) / (segments - 1.0), 1.0), fold);
        if (row == uint(segments) - 1) { side *= 1.0 - fold; }
    }

    float3 points[2];
    float3 tangent = float3(0, 1, 0);
    for (int k = 0; k < 2; k++) {
        float2 lean = k == 0 ? s.lean : s.before;
        float3 knee, tip;
        blade_shape(kind, root, facing, lean, height, knee, tip);
        // A broken blade is two straight lengths, the fold at six tenths.
        points[k] = kind == 3 ? (t < 0.6 ? mix(root, knee, t / 0.6) : mix(knee, tip, (t - 0.6) / 0.4))
                              : bezier(root, knee, tip, t);
        if (k == 0) {
            tangent = normalize(kind == 3 ? (t < 0.6 ? knee - root : tip - knee) : mix(knee - root, tip - knee, t));
        }
    }

    float3 view = u.eye.xyz - points[0];
    float view_distance = length(view);
    view /= view_distance;
    float3 across = float3(-facing.y, 0, facing.x);
    float3 face = normalize(cross(across, tangent));
    // Blades seen edge-on turn a little towards the eye so they do not vanish.
    float edge = 1.0 - abs(dot(face, view));
    float3 screen_across = normalize(cross(view, tangent) + across * 1e-3);
    if (dot(screen_across, across) < 0) { screen_across = -screen_across; }
    across = normalize(mix(across, screen_across, edge * 0.7));

    float half_width = 0.0068 + shape.z * 0.0048;
    float profile = 1.0 - t * t * 0.82;
    if (kind == 1) {
        half_width = 0.0026;
        profile = t > 0.66 ? 1.0 + 2.6 * sin((t - 0.66) / 0.34 * 2.6) : 1.0;
    } else if (kind == 2) {
        half_width = 0.012 + shape.z * 0.008;
        profile = sin(0.35 + t * 2.6);
    } else if (kind == 5) {
        half_width = 0.009 + shape.z * 0.005;
        profile = sin(0.3 + t * 2.7);
    }
    half_width *= g.width * profile;
    half_width = max(half_width, view_distance * 0.00055);

    float3 offset = across * side * half_width;
    float3 world = points[0] + offset;

    float dry = saturate(tone.x + (tone.z - 0.6) * 0.5);
    float3 base = mix(float3(0.035, 0.095, 0.012), float3(0.150, 0.100, 0.022), dry);
    float3 top = mix(float3(0.225, 0.420, 0.075), float3(0.560, 0.470, 0.200), dry);
    float3 color = mix(base, top, pow(t, 1.15)) * (0.72 + tone.z * 0.45);
    if (kind == 1 && t > 0.66) { color = mix(float3(0.46, 0.34, 0.13), float3(0.34, 0.17, 0.13), fract(phase * 3.7)); }
    if (kind == 2) { color = mix(color, top * 0.85, 0.45) * float3(0.95, 1.1, 0.95); }
    float3 straw = mix(float3(0.30, 0.22, 0.09), float3(0.58, 0.47, 0.22), tone.z);
    if (kind == 3) { color = mix(color, straw, smoothstep(0.5, 0.8, t) * 0.7); }
    if (kind == 4) { color = straw * (0.75 + 0.25 * t); }
    if (kind == 5) { color = mix(color, top * 0.8, 0.5) * float3(0.8, 1.0, 0.85); }
    color = mix(color, color * float3(0.6, 0.75, 0.7), tone.y);
    color *= float4(uchar4(s.tint)).xyz * (2.0 / 255.0);
    // Out of the ground in the ground's colour, less so towards the tip.
    float3 meadow = float4(uchar4(s.meadow)).xyz / 255.0;
    color = mix(color, meadow * meadow * (0.75 + 0.6 * t), kind == 4 ? 0.25 : mix(0.65, 0.35, t));

    if (dot(face, view) < 0) { face = -face; }
    GrassOut o;
    o.glow = half3(mix(float3(s.glow_root), float3(s.glow_tip), t));
    o.world = world;
    o.cloud = mix(s.cloud.x, s.cloud.y, half(t));
    o.normal = half3(normalize(mix(normalize(face + across * side * 0.55), float3(0, 1, 0), 0.42)));
    o.color = half3(color);
    o.shade = half2(float2(t, mix(0.40, 1.0, saturate(t * 1.5)) * (1.0 - s.contact * 0.55)));
    o.position = u.viewProjection * float4(world, 1);
    o.current = (u.current * float4(world, 1)).xyw;
    o.previous = (u.previous * float4(points[1] + offset, 1)).xyw;
    return o;
}

fragment Surface grass_fragment(GrassOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]],
                                texture2d<float> sky [[texture(7)]]) {
    float3 n = normalize(float3(in.normal));
    float lit = shadow_at(in.world, float3(0, 1, 0), u, near, far, true) * float(in.cloud);
    if (lit > 0.0) {
        lit *= min(mobile_box(u.shadowHero, in.world, float2(2.0 / 3.0, 0.0), float2(1.0 / 3.0, 0.5), moving),
                   mobile_box(u.shadowCrowd, in.world, float2(0.0), float2(2.0 / 3.0, 1.0), moving));
    }
    // Deep in the tuft less sun gets through.
    float along = float(in.shade.x);
    float direct = lit * mix(0.35, 1.0, saturate(along * 1.7)) * mix(0.55, 1.0, float(in.shade.y));
    float3 albedo = float3(in.color);   // the meadow is already in it
    n = normalize(mix(n, float3(0, 1, 0), 0.3));
    float3 color = light(albedo, n, direct, float(in.shade.y), u);
    float3 view = normalize(u.eye.xyz - in.world);
    float back = pow(saturate(dot(-view, u.sun.xyz) * 0.5 + 0.5), 4.0);
    color += albedo * float3(1.2, 1.15, 0.4) * u.tintSun.rgb * back * along * lit + albedo * float3(in.glow) * float(in.shade.y);
    float gloss = pow(saturate(dot(n, normalize(view + u.sun.xyz))), 40.0);
    color += float3(0.14, 0.11, 0.07) * u.tintSun.rgb * gloss * along * lit;

    Surface s;
    s.color = finish(color, in.world, u, sky);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

// ---------------------------------------------------------------- plants and stones

struct PlantOut {
    float4 position [[position]];
    float3 world;
    half3 normal;
    half3 color;
    float3 extra;    // wind weight, translucency, occlusion
    float species [[flat]];
    float fray;
    float above;     // metres above the foot of the object
    float3 rest;     // position before the wind: what is drawn on a leaf stays on it
    float3 current;
    float3 previous;
    float fade [[flat]];
};

static float3 place(Prop p, float3 local) {
    float4 v = float4(local, 1);
    return float3(dot(p.r0, v), dot(p.r1, v), dot(p.r2, v));
}

static float3 sway(float3 world, float weight, float leaf, float time, float strength) {
    float phase = world.x * 0.31 + world.z * 0.23;
    float gust = 0.55 + 0.45 * sin(time * 0.7 - (world.x * 0.86 + world.z * 0.51) * 0.09);
    float2 bend = float2(0.86, 0.51) * sin(time * 1.35 + phase) * gust * weight * weight * 0.14;
    float3 flutter = float3(sin(time * 6.1 + world.y * 5.0 + world.x * 3.0),
                            sin(time * 5.3 + world.x * 4.0 + world.z * 2.0),
                            sin(time * 6.7 + world.z * 5.0)) * 0.018 * leaf * weight;
    return world + (float3(bend.x, 0, bend.y) + flutter) * strength;
}

vertex PlantOut plant_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                             const device Vertex *v [[buffer(0)]],
                             constant Uniforms &u [[buffer(1)]],
                             const device Prop *props [[buffer(2)]]) {
    Vertex in = v[id];
    Prop p = props[instance];
    float3 local = float3(in.position);
    float3 extra = float3(uchar4(in.extra).xyz) / 255.0;
    float3 base = place(p, local);
    bool still = extra.x == 0.0;
    float3 world = still ? base : sway(base, extra.x, extra.y, u.eye.w, u.player.w);
    float3 before = still ? base : sway(base, extra.x, extra.y, u.previousEye.w, u.player.w);
    float3 n = float3(in.normal);
    PlantOut o;
    o.world = world;
    o.normal = half3(normalize(float3(dot(p.r0.xyz, n), dot(p.r1.xyz, n), dot(p.r2.xyz, n))));
    float3 srgb = float3(uchar4(in.color).xyz) / 255.0;
    o.color = half3(pow(srgb, float3(2.2)));
    // Each plant has its own shade of green.
    if (extra.y > 0.5) {
        o.color *= half3(mix(float3(0.82, 0.92, 0.9), float3(1.22, 1.08, 0.75), fract(p.info.y * 5.7)));
    }
    o.extra = extra;
    o.species = p.info.x;
    o.fade = p.info.z;
    o.fray = float(in.extra[3]) / 255.0;
    o.above = base.y - p.r1.w;
    o.rest = base;
    o.position = u.viewProjection * float4(world, 1);
    o.current = (u.current * float4(world, 1)).xyw;
    o.previous = (u.previous * float4(before, 1)).xyw;
    return o;
}

// `cut`: a literal in both callers, so the solid variant compiles without any
// discard and keeps hidden surface removal.
static inline Surface plant_surface(PlantOut in, constant Uniforms &u, depth2d<float> near, depth2d<float> far, depth2d<float> moving,
                                    texture2d<float> noise, texture2d<float> sky, texture3d<float> volume,
                                    float4 area, bool cut) {
    if (cut && (faded(in.fade, in.position.xy, fract(u.screen.x)) || cut_away(in.world, u, in.position.xy))) { discard_fragment(); }
    float3 n = normalize(float3(in.normal));
    float3 albedo = float3(in.color);
    float3 q = in.rest;
    if (in.species > 3.5 && in.species < 4.5) {
        // Stone: speckles, veins and moss on top.
        float a = noise.sample(tiled, q.xz / 1.7 + q.y * 0.31).g;
        float b = noise.sample(tiled, float2(q.x + q.z, q.y * 2.0) / 0.9).b;
        albedo *= 0.55 + a * 0.6 + b * 0.35;
        float moss = smoothstep(0.55, 0.85, n.y + (a - 0.5) * 1.1);
        albedo = mix(albedo, float3(0.075, 0.150, 0.025) * (0.6 + b), moss);
        n = normalize(n + (float3(a, b, noise.sample(tiled, q.zy / 1.1).g) - 0.5) * 0.6);
    } else if (in.extra.y < 0.5) {
        // Bark: vertical furrows and lichen.
        float furrow = noise.sample(tiled, float2((q.x + q.z) / 0.8, q.y / 4.5)).b;
        albedo *= 0.5 + furrow * 1.0;
        float lichen = smoothstep(0.6, 0.75, noise.sample(tiled, float2(q.x - q.z, q.y) / 2.9).g);
        albedo = mix(albedo, float3(0.16, 0.22, 0.07), lichen * 0.5);
        n = normalize(n + float3(furrow - 0.5, 0, 0.5 - furrow) * 0.9);
    }
    if (in.fray > 0.5) {
        float leaf = noise.sample(tiled, (q.xz + q.y * 0.71) / 2.1).b * 0.6
            + noise.sample(tiled, (q.zy + q.x * 0.53) / 0.9).b * 0.4;
        // Holes belong to the surface: nothing here depends on the eye.
        if (cut && leaf > 0.66) { discard_fragment(); }
        albedo *= 0.55 + leaf * 0.9;
        n = normalize(n + (float3(leaf, noise.sample(tiled, q.xy / 1.3).g, 1.0 - leaf) - 0.5) * 1.1);
    }
    float lit = sun_on(in.world, n, u, near, far, moving, noise);
    float ao = in.extra.z;
    if (in.extra.y < 0.5) {
        // Contact with the ground: darker, with moss climbing the foot.
        float foot = smoothstep(0.0, 0.7, in.above);
        float moss = 1.0 - smoothstep(0.2, 1.6, in.above + (noise.sample(tiled, q.xz / 0.7 + q.y).g - 0.5) * 2.0);
        albedo = mix(albedo, float3(0.070, 0.135, 0.022), moss * 0.6);
        ao *= 0.40 + 0.60 * foot;
    }
    if (in.species > 4.5 && in.species < 8.5) { albedo = vivid(albedo); }   // flowers (meadow.rs 5-8)
    float3 color = light(albedo, n, lit * (0.35 + 0.65 * ao), ao, u);
    float3 view = normalize(u.eye.xyz - in.world);
    float back = pow(saturate(dot(-view, u.sun.xyz) * 0.5 + 0.5), 3.0);
    color += albedo * float3(1.1, 1.0, 0.4) * u.tintSun.rgb * back * in.extra.y * ao * (0.25 + 0.75 * lit);
    color += albedo * lamp_light(in.world, n, volume, area) * ao;
    Surface s;
    s.color = finish(color, in.world, u, sky);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

fragment Surface plant_fragment(PlantOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]],
                                texture2d<float> noise [[texture(2)]], texture2d<float> sky [[texture(7)]],
                                texture3d<float> volume [[texture(9)]], constant float4 &area [[buffer(5)]]) {
    return plant_surface(in, u, near, far, moving, noise, sky, volume, area, true);
}

// Whole instances of meshes without holes (Renderer.swift, drawPlants).
fragment Surface plant_solid_fragment(PlantOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                      depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]],
                                      texture2d<float> noise [[texture(2)]], texture2d<float> sky [[texture(7)]],
                                      texture3d<float> volume [[texture(9)]], constant float4 &area [[buffer(5)]]) {
    return plant_surface(in, u, near, far, moving, noise, sky, volume, area, false);
}

// Casters that hand over to another mesh: the dither is on the texels of the
// shadow map, and its filter blends the two.
struct FadeShadowOut {
    float4 position [[position]];
    float fade [[flat]];
};

vertex FadeShadowOut plant_shadow_fade_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                                              const device Vertex *v [[buffer(0)]],
                                              constant float4x4 &light [[buffer(1)]],
                                              const device Prop *props [[buffer(2)]]) {
    return { light * float4(place(props[instance], float3(v[id].position)), 1), props[instance].info.z };
}

fragment void plant_shadow_fade_fragment(FadeShadowOut in [[stage_in]]) {
    if (faded(in.fade, in.position.xy, 0.0)) { discard_fragment(); }
}

vertex float4 plant_shadow_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                                  const device Vertex *v [[buffer(0)]],
                                  constant float4x4 &light [[buffer(1)]],
                                  const device Prop *props [[buffer(2)]]) {
    return light * float4(place(props[instance], float3(v[id].position)), 1);
}

// ---------------------------------------------------------------- water

struct WaterOut {
    float4 position [[position]];
    float3 world;
    float depth;
};

vertex WaterOut water_vertex(uint id [[vertex_id]], const device Ground *v [[buffer(0)]],
                             constant Uniforms &u [[buffer(1)]]) {
    float3 p = float3(v[id].position);
    WaterOut o;
    o.world = float3(p.x, 0, p.z);
    o.depth = -p.y;
    o.position = u.viewProjection * float4(o.world, 1);
    return o;
}

// Slope of the rings spreading from steps, entries and drops.
static float2 ripple_slope(float2 p, constant WaterFx &fx) {
    float2 slope = 0.0;
    for (int i = 0; i < 16; i++) {
        float4 ring = fx.ripples[i];
        if (ring.w <= 0.0) { continue; }
        float2 from = p - ring.xy;
        float d = length(from);
        float x = d - 0.45 * ring.z;
        if (abs(x) > 0.35 || d < 1e-3) { continue; }
        float height = ring.w * exp(-0.9 * ring.z) * saturate(1.0 - ring.z / 4.0) * (1.0 - abs(x) / 0.35);
        slope += from / d * (height * 0.35 * sin(x * 40.0) / sqrt(1.0 + 4.0 * d));
    }
    return slope;
}

// The nearest lamps in the water: a narrow streak, stretched by the ripples.
static float3 lamp_streaks(float3 world, float3 r, constant WaterFx &fx) {
    float glow = 0.0;
    for (int i = 0; i < 6; i++) {
        float4 lamp = fx.lamps[i];
        if (lamp.w <= 0.0) { continue; }
        float3 d = r - normalize(lamp.xyz - world);
        glow += exp(-(dot(d.xz, d.xz) * 900.0 + d.y * d.y * 60.0));
    }
    return float3(7.839, 2.578, -0.149) * glow;
}

fragment float4 water_fragment(WaterOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                               depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]],
                               texture2d<float> noise [[texture(2)]], texture2d<float> sky [[texture(7)]],
                               constant WaterFx &fx [[buffer(6)]]) {
    float2 p = in.world.xz;
    float t = u.eye.w;
    float2 a = noise.sample(tiled, p / 9.0 + t * float2(0.021, 0.013)).rg;
    float2 b = noise.sample(tiled, p / 3.1 - t * float2(0.017, 0.031)).gb;
    float2 c = noise.sample(tiled, p / 0.9 + t * float2(-0.04, 0.05)).bg;
    float calm = 1.0 / (1.0 + length(in.world - u.eye.xyz) * 0.018);
    // Breeze patches ruffle some of the surface and leave the rest glassy.
    float breeze = smoothstep(0.40, 0.66, noise.sample(tiled, p / 23.0 - t * float2(0.012, 0.007)).r);
    float2 slope = ((a - 0.5) * 0.16 + (b - 0.5) * (0.10 + 0.20 * breeze) + (c - 0.5) * (0.04 + 0.18 * breeze)) * calm;
    slope += ripple_slope(p, fx);
    float3 n = normalize(float3(slope.x, 1, slope.y));
    float3 view = normalize(u.eye.xyz - in.world);
    float3 r = reflect(-view, n);
    r.y = abs(r.y);
    float fresnel = 0.02 + 0.98 * pow(1.0 - saturate(dot(n, view)), 5.0);
    float3 reflection = sky_at(r, sky, 1.0);
    // Banks and woods darken the lower reflections.
    // A line of trees and banks mirrored above the far shore.
    // Above 0.196 (the highest skyline, 0.15, plus 0.045) the sky is left whole.
    if (r.y < 0.196) {
        float2 heading = normalize(r.xz);
        float skyline = 0.035 + noise.sample(tiled, heading * 1.7, level(0)).g * 0.09
            + noise.sample(tiled, heading * 5.0 + slope, level(0)).g * 0.025;
        float3 bank = mix(float3(0.030, 0.075, 0.040), float3(0.11, 0.20, 0.13), smoothstep(0.0, skyline, r.y)) * u.tintSky.rgb;
        reflection = mix(bank, reflection, smoothstep(skyline - 0.035, skyline + 0.045, r.y));
    }
    float depth = max(in.depth + (b.x - 0.5) * 0.12, 0.0);
    float3 body = mix(float3(0.040, 0.150, 0.140), float3(0.004, 0.035, 0.080), smoothstep(0.0, 1.6, depth)) * u.tintSky.rgb;
    float lit = sun_on(in.world, n, u, near, far, moving, noise);
    // Beer-Lambert along the way down and back: what is left of the bed, which
    // is the ground already drawn underneath. `color` is premultiplied.
    float3 through = exp(-max(in.depth, 0.0) * (1.0 + 1.0 / max(view.y, 0.15)) * float3(0.90, 0.45, 0.35));
    float left = dot(through, float3(1.0 / 3.0));
    float mirror = min(saturate(fresnel * 1.3 + 0.03), 0.72) * smoothstep(0.0, 0.05, in.depth);
    float3 color = body * (0.6 + 1.2 * lit) * (1.0 - left) * (1.0 - mirror) + reflection * 0.82 * mirror;
    float alpha = 1.0 - (1.0 - mirror) * left;
    color += lamp_streaks(in.world, r, fx) * max(fresnel, 0.06) * smoothstep(0.0, 0.05, in.depth);
    float spark = pow(saturate(dot(r, u.sun.xyz)), 260.0);
    color += float3(6.5, 3.8, 2.0) * u.tintSun.rgb * spark * lit;
    // Foam: a lacy line at the shore and a second one a little further out.
    float lace = c.x * 0.6 + b.y * 0.6;
    float foam = (1.0 - smoothstep(0.02, 0.12, depth)) * smoothstep(0.54, 0.78, lace) * 0.65;
    foam += (1.0 - smoothstep(0.0, 0.05, abs(depth - 0.22 - sin(t * 0.9 + lace * 4.0) * 0.05))) * smoothstep(0.60, 0.78, lace) * 0.6;
    // Churned water where the character stands in it.
    float around_legs = length(p - fx.body.xz);
    if (fx.state.x > 0.02) {
        foam += (1.0 - smoothstep(0.02, 0.10, abs(around_legs - 0.26 * fx.body.w))) * smoothstep(0.50, 0.75, lace) * 0.5;
    }
    color = mix(color, float3(0.50, 0.50, 0.58) * u.tintSky.rgb * (0.5 + 0.7 * lit), saturate(foam));
    alpha = mix(alpha, 1.0, saturate(foam));
    // Lily pads in the quiet water near the banks, a few in flower.
    float2 cell = p / 0.62;
    float2 id = floor(cell);
    float pick = cell_random(id);
    if (pick > 0.72 && length(in.world - u.eye.xyz) < 28.0 && in.depth > 0.12 && depth < 1.3 && noise.sample(tiled, id / 23.0).g > 0.56) {
        float2 q = fract(cell) - 0.5 - (float2(fract(pick * 7.3), fract(pick * 13.1)) - 0.5) * 0.35;
        float angle = atan2(q.y, q.x) + pick * 40.0;
        float radius = 0.20 + 0.16 * fract(pick * 3.7);
        float inside = (1.0 - smoothstep(radius - 0.025, radius, length(q))) * step(0.16, abs(fract(angle / 6.2831853) - 0.5));
        if (inside > 0.0) {
            float3 pad = mix(float3(0.085, 0.230, 0.045), float3(0.210, 0.400, 0.070), length(q) / radius) * (0.8 + 1.1 * lit);
            if (fract(pick * 17.0) > 0.66 && length(q) < 0.09 * (0.75 + 0.25 * cos(angle * 7.0))) {
                pad = mix(float3(1.043, 0.744, 0.078), float3(1.053, 0.509, 0.686), smoothstep(0.015, 0.04, length(q))) * (0.7 + 0.6 * lit);
            }
            color = mix(color, pad * u.tintSky.rgb * 0.45, inside);
            alpha = mix(alpha, 1.0, inside);
        }
    }
    float cover = max(alpha, 1e-3);
    return float4(finish(color / cover, in.world, u, sky).rgb * cover, alpha);
}

// ---------------------------------------------------------------- footprints and drops

struct PrintOut {
    float4 position [[position]];
    float3 world;
    float2 corner;
    float water;
};

vertex PrintOut print_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                             const device Print *prints [[buffer(0)]], constant Uniforms &u [[buffer(1)]]) {
    Print mark = prints[instance];
    float2 corner = float2(float(id & 1), float(id >> 1)) * 2.0 - 1.0;
    float2 forward = float2(sin(mark.at.w), -cos(mark.at.w));
    float2 right = float2(-forward.y, forward.x);
    float2 at = right * corner.x * mark.look.x * 0.72 + forward * corner.y * mark.look.x;
    PrintOut o;
    o.world = mark.at.xyz + float3(at.x, 0.012 + corner.y * mark.look.x * mark.look.z, at.y);
    o.position = u.viewProjection * float4(o.world, 1);
    o.corner = corner;
    o.water = mark.look.y;
    return o;
}

// Darker ground under a film that mirrors the sky. Premultiplied.
fragment float4 print_fragment(PrintOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                               texture2d<float> noise [[texture(2)]], texture2d<float> sky [[texture(7)]]) {
    float ragged = noise.sample(tiled, in.world.xz * 2.3).g - 0.5;
    float inside = 1.0 - smoothstep(0.65, 0.95, length(in.corner) + ragged * 0.7);
    float wet = sqrt(saturate(in.water)) * inside;
    float3 view = normalize(u.eye.xyz - in.world);
    float fresnel = 0.02 + 0.98 * pow(1.0 - saturate(view.y), 5.0);
    float3 mirrored = float3(-view.x + ragged * 0.1, view.y, -view.z);
    float shine = min(fresnel * 1.6, 0.6) * wet;
    float3 color = sky_at(mirrored, sky, 1.0) * u.sun.w * shine;
    return float4(color, 1.0 - (1.0 - 0.45 * wet) * (1.0 - shine));
}

struct DropOut {
    float4 position [[position]];
    float2 corner;
    float3 view;
    float3 side;
};

// A bead stretched along its fall.
vertex DropOut drop_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                           const device Drop *drops [[buffer(0)]], constant Uniforms &u [[buffer(1)]]) {
    Drop bead = drops[instance];
    float2 corner = float2(float(id & 1), float(id >> 1)) * 2.0 - 1.0;
    float3 view = normalize(u.eye.xyz - bead.at.xyz);
    float speed = length(bead.motion.xyz);
    float3 along = bead.motion.xyz / max(speed, 1e-3);
    float3 side = normalize(cross(along, view) + float3(1e-4, 0, 0));
    float3 world = bead.at.xyz + side * corner.x * bead.at.w + along * corner.y * (bead.at.w + speed * 0.008);
    DropOut o;
    o.position = u.viewProjection * float4(world, 1);
    o.corner = corner;
    o.view = view;
    o.side = side;
    return o;
}

// Clear in the middle, bright at the rim, the sky upside down, one spark.
fragment float4 drop_fragment(DropOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                              texture2d<float> sky [[texture(7)]]) {
    float d = length(in.corner);
    float inside = 1.0 - smoothstep(0.75, 1.0, d);
    float3 through = -in.view + in.side * in.corner.x * 0.8;
    through.y = 0.35 - in.corner.y * 0.3;
    float spark = pow(saturate(1.0 - length(in.corner - float2(-0.35, 0.35)) * 2.5), 2.0);
    float alpha = (0.18 + 0.5 * d * d) * inside;
    float3 color = sky_at(through, sky, 2.0) * (0.5 + d * d) * alpha + float3(2.5, 1.7, 1.0) * u.tintSun.rgb * spark;
    return float4(color * u.sun.w, saturate(alpha + spark));
}

// ---------------------------------------------------------------- wet fur
// Ready for the hero's vertex and fragment shaders: not wired, the engine has
// no character yet. `h` is the height of the strand root in the bind pose,
// 0 at the feet and 1 at the top, so any mesh works.

// `bands` is WaterFx.wet or WaterFx.film.
static inline float band_value(constant float4 *bands, float h) {
    float x = clamp(h * 16.0 - 0.5, 0.0, 15.0);
    int i = int(x);
    int j = min(i + 1, 15);
    return mix(bands[i >> 2][i & 3], bands[j >> 2][j & 3], x - float(i));
}

// Wet strands gather in locks: `guide` is the same point (`t` along the
// strand) on the guide strand of the lock, chosen at cook. The strand keeps
// its distance to its root.
static inline float3 wet_clump(float3 root, float3 position, float3 guide, float t, float wet) {
    float3 pulled = mix(position, guide, saturate(wet) * 0.85 * t * t) - root;
    return root + pulled * (length(position - root) / max(length(pulled), 1e-5));
}

// Water fills the gaps of the coat: darker, a little more saturated.
static inline float3 wet_albedo(float3 albedo, float wet) {
    return mix(albedo, pow(albedo, float3(1.35)) * 0.75, saturate(wet));
}

// Highlight along the strand, tighter and stronger when wet, plus beads on the
// tips of the strands that carry running water. `id`: random 0..1 per strand.
static inline float wet_shine(float3 tangent, float3 view, float3 lamp, float t, float wet, float film, float id) {
    float along = dot(tangent, normalize(view + lamp));
    float lobe = pow(sqrt(saturate(1.0 - along * along)), mix(16.0, 90.0, saturate(wet)));
    float shine = lobe * mix(0.03, 0.35, saturate(max(wet, film)));
    float bead = step(1.0 - 0.04 * saturate(film * 2.0), id) * smoothstep(0.75, 0.9, t);
    return shine + bead * (0.25 + 2.0 * pow(saturate(dot(view, lamp) * 0.5 + 0.5), 8.0));
}

// ---------------------------------------------------------------- village

// 28 bytes, written by scripts/cook_village.py.
struct MeshBox { float4 low, size; };
struct VillageVertex {
    packed_ushort4 position;   // fractions of the mesh box
    packed_half2 uv;
    packed_char4 normal, tangent;
    packed_uchar4 color, extra;   // colour: square root of the linear tint, AO
};

struct VillageOut {
    float4 position [[position]];
    float3 world;
    half3 normal;
    half3 tangent;
    float2 uv;
    half4 color;
    float layer [[flat]];
    float fade [[flat]];
    float height;
    float3 rest;
    float indoor [[flat]];  // 1: a furnished room, lit by its windows and lamps
    float lamp;             // lamp light baked per vertex by the art scripts
    float3 current;
    float3 previous;
};

static float3 flutter(float3 world, float weight, float time, float strength) {
    float phase = world.x * 2.1 + world.z * 1.7;
    return world + float3(sin(time * 2.1 + phase), sin(time * 3.3 + phase * 1.3) * 0.4, sin(time * 1.7 + phase))
        * weight * strength * 0.025;
}

static float3 unpack(VillageVertex v, constant MeshBox &box) {
    return box.low.xyz + float3(ushort3(v.position[0], v.position[1], v.position[2])) / 65535.0 * box.size.xyz;
}

static float3 turn(Prop p, float3 v) {
    return normalize(float3(dot(p.r0.xyz, v), dot(p.r1.xyz, v), dot(p.r2.xyz, v)));
}

vertex VillageOut village_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                                 const device VillageVertex *v [[buffer(0)]], constant Uniforms &u [[buffer(1)]],
                                 const device Prop *props [[buffer(2)]], constant MeshBox &box [[buffer(4)]]) {
    VillageVertex in = v[id];
    Prop p = props[instance];
    float3 local = unpack(in, box);
    float3 base = place(p, local);
    float sway = float(in.extra[1]) / 255.0;
    float3 world = sway > 0 ? flutter(base, sway, u.eye.w, u.player.w) : base;
    float4 c = float4(uchar4(in.color)) / 255.0;
    VillageOut o;
    o.world = world;
    o.normal = half3(turn(p, float3(char3(in.normal[0], in.normal[1], in.normal[2])) / 127.0));
    o.tangent = half3(turn(p, float3(char3(in.tangent[0], in.tangent[1], in.tangent[2])) / 127.0));
    o.uv = float2(in.uv);
    o.color = half4(float4(c.rgb * c.rgb, c.a));
    o.layer = float(in.extra[0]);
    o.fade = p.info.y;
    o.height = local.y;
    o.rest = base;
    o.indoor = p.info.z;
    o.lamp = float(in.extra[2]) / 255.0 * 1.6;
    o.position = u.viewProjection * float4(world, 1);
    o.current = (u.current * float4(world, 1)).xyw;
    o.previous = (u.previous * float4(sway > 0 ? flutter(base, sway, u.previousEye.w, u.player.w) : base, 1)).xyw;
    return o;
}

static Surface village_surface(VillageOut in, constant Uniforms &u, depth2d<float> near, depth2d<float> far, depth2d<float> moving,
                               texture2d<float> noise, texture2d_array<float> albedo, texture2d_array<float> normals,
                               texture2d<float> contacts, float4 rect, float4 area,
                               texture2d_array<float> orm, texture2d<float> sky, texture3d<float> volume,
                               texture2d_array<float> g_albedo, texture2d_array<float> g_normal,
                               texture2d_array<float> g_orm) {
    float3 n = normalize(float3(in.normal));
    float3 view = normalize(u.eye.xyz - in.world);
    float3 sun = u.sun.xyz;
    float3 color;
    float layer = floor(in.layer + 0.5);
    float3 tint = float3(in.color.rgb);
    float3 world_dx = dfdx(in.world), world_dy = dfdy(in.world);
    // Painted surfaces lean towards earth and lime: no candy colours.
    if (layer < 50.0) { tint = mix(float3(dot(tint, float3(0.2126, 0.7152, 0.0722))), tint, 0.86); }
    if (layer > 101.5) {             // the room behind a window
        // Far level: one flat quad, uv from 0 to 1 (`cook_village.py`). Its back
        // wall is read 0.22 m deeper along the view ray, with the shading of the
        // recessed room of the near level, so that the window does not turn
        // flat with distance. Near rooms carry no uv.
        if (any(in.uv > 0.0)) {
            float3 side = normalize(float3(in.tangent));
            float3 up = cross(n, side);
            float reach = 0.22 / max(dot(view, n), 0.35);
            float2 q = in.uv - 0.5 + float2(-dot(view, side) / 0.54, dot(view, up) / 0.62) * reach;
            float shade = max(abs(q.x), abs(q.y)) > 0.5 ? 0.45 : max(0.55, 1.18 - length(q) * 0.95);
            tint *= shade;
        }
        color = mix(tint, float3(0.95, 0.52, 0.20), 0.6) * 1.5;
    } else if (layer > 100.5) {      // window panes
        float warm = smoothstep(0.08, 0.2, dot(tint, float3(0.33)));
        float3 r = reflect(-view, n);
        float fresnel = pow(1.0 - saturate(dot(n, view)), 5.0);
        float3 glass = mix(float3(0.030, 0.042, 0.055), sky_at(float3(r.x, abs(r.y), r.z), sky, 1.5) * 0.7,
                           saturate(0.10 + 0.9 * fresnel + max(r.y, 0.0) * 0.25));
        // Dusk: every window is lit, some rooms brighter than others.
        float glow = noise.sample(tiled, (in.world.xz + in.world.y) / 11.0, level(0)).r;
        color = mix(glass, float3(3.099, 1.106, -0.028) * (0.35 + glow * 1.1) + tint * warm * 0.3, 0.86);
        // The sun only glints where it reaches; looked up for glinting pixels only.
        float glint = pow(saturate(dot(r, sun)), 60.0);
        if (glint > 0.004 && in.indoor < 0.5) { color += float3(2.6, 1.6, 0.9) * u.tintSun.rgb * glint * shadow_at(in.world, n, u, near, far); }
        // Old glass is never even: grain of the paint layer (12), by world position
        // (`art/village/render.py`). One sample, on pane pixels only.
        float g = albedo.sample(aniso, float2(in.world.x + in.world.z, in.world.y) / 0.7, 12).r;
        color *= clamp(1.0 + (g / 0.49 - 1.0) * 1.3, 0.75, 1.25);
    } else if (layer > 50.0) {       // lanterns, jars
        bool flame = tint.r > 0.2 && tint.r > tint.b * 1.2;
        color = flame ? purer(tint * 3.4 + float3(0.55, 0.26, 0.06), 1.4) : tint * 0.3;
    } else {
        uint slice = uint(layer);
        // Bare soil (8) and lawn (13). The layer is flat, so this branch is the
        // same for a whole quad and implicit derivatives stay valid in it.
        bool soil = u.detail.w > 0.5 && ((layer > 7.5 && layer < 8.5) || (layer > 12.5 && layer < 13.5));
        bool laid = soil && n.y > 0.6;
        float3 base = float3(0), packed_n = float3(0.5, 0.5, 1), material = float3(0);
        if (!soil) {
            base = albedo.sample(aniso, in.uv, slice, bias(u.detail.x)).rgb;
            packed_n = normals.sample(aniso, in.uv, slice, bias(u.detail.x * 0.5)).rgb;
            material = orm.sample(aniso, in.uv, slice, bias(u.detail.x * 0.5)).rgb;
        }
        float2 uv_dx = dfdx(in.uv), uv_dy = dfdy(in.uv);
        Matter ground_;
        if (laid) {   // the scanned matter replaces the three textures of the village
            ground_ = matter(layer < 10.0 ? G_MUD : G_GRASS, in.world.xz / G_SIDE, world_dx.xz / G_SIDE,
                             world_dy.xz / G_SIDE, g_albedo, g_normal, g_orm);
        } else if (soil) {   // the rare steep bits of soil
            float k = exp2(u.detail.x), h = exp2(u.detail.x * 0.5);
            base = albedo.sample(aniso, in.uv, slice, gradient2d(uv_dx * k, uv_dy * k)).rgb;
            packed_n = normals.sample(aniso, in.uv, slice, gradient2d(uv_dx * h, uv_dy * h)).rgb;
            material = orm.sample(aniso, in.uv, slice, gradient2d(uv_dx * h, uv_dy * h)).rgb;
        }
        base = min(base * tint * 1.72, float3(0.84));
        if (layer < 0.5) {           // weathered lime wash, damp foot
            float patches = noise.sample(tiled, float2(in.world.x + in.world.z, in.world.y) / 4.3).r;
            base *= 0.74 + 0.5 * patches;
            base *= mix(float3(0.72, 0.70, 0.60), float3(1.0), smoothstep(0.1, 1.0, in.height + patches * 0.5 - 0.25));
        }
        // Bare soil and lawn of the village are the scanned matters: the old
        // twig texture read as a crossed pattern between the cobbles.
        if (laid) {
            float lum = max(dot(tint, float3(0.2126, 0.7152, 0.0722)), 0.05);
            base = ground_.albedo * mix(float3(1.0), tint / lum, 0.45) * (layer < 10.0 ? 0.9 : 1.15);
        }
        // Lived-in walls (lime, clay, brick, planks): rain streaks and splashed
        // earth at the foot. One noise read.
        if (abs(n.y) < 0.5 && (layer < 0.5 || (layer > 2.5 && layer < 5.5))) {
            float2 wear = noise.sample(tiled, float2((in.world.x + in.world.z) / 1.7, in.world.y / 9.0)).gb;
            base *= 1.0 - 0.30 * smoothstep(0.50, 0.74, wear.x) * smoothstep(0.2, 1.4, in.height);
            float foot = 1.0 - smoothstep(0.05, 0.45 + wear.y * 0.5, in.height);
            base = mix(base, float3(0.10, 0.082, 0.048), foot * 0.55);
        }
        // The village lawn takes the colour of the meadow towards its border,
        // so that no straight line shows where one ground ends.
        if (layer > 12.5 && layer < 13.5 && tint.g > tint.r) {
            float edge = abs(area.z) - max(abs(in.world.x - area.x), abs(in.world.z - area.y))
                + (noise.sample(tiled, in.world.xz / 7.0).r - 0.5) * 7.0;
            float3 meadow = meadow_at(in.world.xz, world_dx.xz, world_dy.xz, 0.3, noise) * 0.8;
            base = mix(base, meadow, mix(1.0, 0.45, smoothstep(0.0, 11.0, edge)));
        }
        float3 t = normalize(float3(in.tangent) - n * dot(n, float3(in.tangent)) + 1e-5);
        float3 nm = packed_n * 2.0 - 1.0;
        nm.xy *= 1.7;   // relief that reads under a grazing sun
        float3 bump = normalize(t * nm.x - cross(n, t) * nm.y + n * max(nm.z, 0.2));
        if (laid) {
            bump = normalize(n + float3(ground_.normal.x, 0, -ground_.normal.y));
            material = float3(ground_.orm.r, ground_.orm.g, 0);
        }
        float rough = clamp(material.g, 0.25, 1.0);
        float ao = (float(in.color.a) * float(in.color.a) * 0.6 + float(in.color.a) * 0.4) * (0.35 + 0.65 * material.r);
        // Stone (posts, walls, paving): veins, speckle, grime at the foot and
        // moss, drawn in the world so that no two blocks look alike.
        if ((layer > 0.5 && layer < 2.5) || (layer > 8.5 && layer < 9.5) || (layer > 10.5 && layer < 11.5)) {
            float3 w = in.world;
            float2 q = float2(w.x + w.y * 0.83, w.z - w.y * 0.71);
            float4 big = noise.sample(tiled, q / 1.9);
            float4 small = noise.sample(tiled, q / 0.47 + 0.19);
            float speck = noise.sample(tiled, q / 0.13 + 0.53).a;
            base = min(base, float3(0.62));
            base *= (0.62 + big.r * 0.76) * (0.80 + small.g * 0.40) * (0.86 + speck * 0.28);
            base *= mix(float3(1.08, 1.0, 0.88), float3(0.90, 0.95, 1.08), smoothstep(0.35, 0.65, big.b));
            base *= 1.0 - 0.45 * smoothstep(0.60, 0.72, small.r);
            float moss = smoothstep(0.54, 0.68, big.g + (small.b - 0.5) * 0.5) * saturate(0.35 + n.y * 0.5);
            base = mix(base, float3(0.090, 0.160, 0.030) * (0.6 + speck), moss * 0.75);
            if (abs(n.y) < 0.6) {
                base *= mix(float3(0.58, 0.55, 0.46), float3(1.0), smoothstep(0.02, 0.45, in.height + small.r * 0.2));
            }
            bump = normalize(bump + (float3(small.r, big.a, small.a) - 0.5) * 0.9);
        }
        // Faces turned from the sun and rooms get none: no lookup for them.
        float turned = smoothstep(-0.2, 0.05, dot(n, sun));
        float lit = 0.0;
        if (in.indoor <= 0.5 && turned > 0.0) {
            lit = sun_on(in.world, n, u, near, far, moving, noise) * turned;
        }
        // Soft contact under whatever stands on the flat ground.
        if (n.y > 0.7 && (in.height < 0.14 || (in.height > 1.0 && in.height < 1.3 && layer < 12.5))) {
            float held = contact_at(in.world.xz, rect, contacts).x;
            held = smoothstep(0.0, 0.85, held);
            ao *= 1.0 - held * 0.70;
            lit *= 1.0 - held * 0.55;
        }
        if (layer < 12.5 && in.height < 0.45 && tint.g > tint.r * 1.15 && tint.g > tint.b * 1.15) {
            base = mix(base, float3(0.200, 0.370, 0.065), 0.55);
            ao = max(ao, 0.85);
            bump = normalize(mix(bump, float3(0, 1, 0), 0.7));
        }
        bool inside = in.indoor > 0.5;
        float4 gi = float4(0);
        if (inside) {      // no sun through the roof, no sky to mirror
            color = indoor_light(base, bump, ao, in.lamp, u);
        } else {
            gi = indirect(in.world, n, volume, area);
            color = light_in(base, bump, lit * mix(1.0, ao, 0.35), ao, gi, u)
                + base * lamp_light(in.world, bump, volume, area) * mix(0.5, 1.0, ao);
        }
        // Sun highlight and sky reflection, both widened by the roughness.
        float rough4 = rough * rough * rough * rough;
        if (lit > 0.0) {
            float3 h = normalize(sun + view);
            float nh = saturate(dot(bump, h)), lh = saturate(dot(sun, h));
            float spread = nh * nh * (rough4 - 1.0) + 1.0;
            float highlight = rough4 / (spread * spread * max(lh * lh, 0.1) * (rough * 4.0 + 2.0));
            color += float3(2.60, 1.70, 1.05) * u.tintSun.rgb * 0.04 * min(highlight, 12.0) * saturate(dot(bump, sun)) * lit;
        }
        if (!inside) {
            float grazing = pow(1.0 - saturate(dot(bump, view)), 5.0);
            float mirror = 0.03 + (1.0 - rough) * (1.0 - rough) * grazing;
            color += sky_at(reflect(-view, bump), sky, 2.0 + rough * 5.0) * mirror * gi.a * ao;
        }
    }
    Surface s;
    s.color = finish(color, in.world, u, sky);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

fragment Surface village_fragment(VillageOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                  depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]],
                                  texture2d<float> noise [[texture(2)]],
                                  texture2d_array<float> albedo [[texture(4)]], texture2d_array<float> normals [[texture(5)]],
                                  texture2d<float> contacts [[texture(3)]], constant float4 &rect [[buffer(2)]],
                                  constant float4 &area [[buffer(5)]],
                                  texture2d<float> sky [[texture(7)]], texture2d_array<float> orm [[texture(8)]],
                                  texture3d<float> volume [[texture(9)]],
                                  texture2d_array<float> g_albedo [[texture(13)]],
                                  texture2d_array<float> g_normal [[texture(14)]],
                                  texture2d_array<float> g_orm [[texture(15)]]) {
    return village_surface(in, u, near, far, moving, noise, albedo, normals, contacts, rect, area, orm, sky, volume,
                           g_albedo, g_normal, g_orm);
}

fragment Surface village_fade_fragment(VillageOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                       depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]],
                                       texture2d<float> noise [[texture(2)]],
                                       texture2d_array<float> albedo [[texture(4)]], texture2d_array<float> normals [[texture(5)]],
                                  texture2d<float> contacts [[texture(3)]], constant float4 &rect [[buffer(2)]],
                                  constant float4 &area [[buffer(5)]],
                                  texture2d<float> sky [[texture(7)]], texture2d_array<float> orm [[texture(8)]],
                                  texture3d<float> volume [[texture(9)]],
                                  texture2d_array<float> g_albedo [[texture(13)]],
                                  texture2d_array<float> g_normal [[texture(14)]],
                                  texture2d_array<float> g_orm [[texture(15)]]) {
    if (faded(in.fade, in.position.xy, fract(u.screen.x)) || cut_away(in.world, u, in.position.xy)) { discard_fragment(); }
    return village_surface(in, u, near, far, moving, noise, albedo, normals, contacts, rect, area, orm, sky, volume,
                           g_albedo, g_normal, g_orm);
}

constexpr sampler leaves(filter::linear, mip_filter::linear, address::clamp_to_edge);

// Atlas of 4x4 (art/village/fetch_assets.py): row 1 holds the flower cards and
// cell 15 the modelled petals and hearts (`PETAL`, art/village/flora.py). Other
// modelled leaves are in cell 8; blades, stems and straw in the white cell 9.
static inline bool village_flower(float2 uv) {
    return (uv.y > 0.25 && uv.y < 0.5) || (uv.x > 0.75 && uv.y > 0.75);
}

// For RenderTests.
kernel void village_flower_probe(const device float2 *in [[buffer(0)]], device uint *out [[buffer(1)]],
                                 uint i [[thread_position_in_grid]]) {
    out[i] = village_flower(in[i]);
}

// Leaves, flowers and cloth. `coverage`: the target has samples for the edges.
constant bool coverage [[function_constant(0)]];

fragment Surface village_leaf_fragment(VillageOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                       depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]],
                                       texture2d<float> noise [[texture(2)]],
                                       texture2d_array<float> atlas [[texture(6)]],
                                       constant float4 &area [[buffer(5)]], texture2d<float> sky [[texture(7)]],
                                       texture3d<float> volume [[texture(9)]]) {
    float4 tex = atlas.sample(leaves, in.uv, 0);
    float alpha = saturate((tex.a - 0.45) / max(fwidth(tex.a), 1e-4) + 0.5);
    if (alpha < (coverage ? 0.05 : 0.5) || faded(in.fade, in.position.xy, fract(u.screen.x)) || cut_away(in.world, u, in.position.xy)) { discard_fragment(); }
    float3 base = tex.rgb * float3(in.color.rgb);
    if (village_flower(in.uv)) { base = vivid(base); }
    float3 n = normalize(float3(in.normal));
    float3 view = normalize(u.eye.xyz - in.world);
    float lit = in.indoor > 0.5 ? 0.0 : sun_on(in.world, u.sun.xyz, u, near, far, moving, noise);
    float ao = 0.35 + 0.65 * float(in.color.a);
    float3 facing = normalize(n + float3(0, 0.6, 0));
    float green = step(base.r, base.g) * step(base.b, base.g);
    float low = (1.0 - smoothstep(0.12, 0.40, in.height)) * green;
    // Clumps of light and shade, young and old leaves: ivy and bushes must
    // not read as flat patches.
    float2 q = float2(in.rest.x + in.rest.z, in.rest.y * 1.3 + (in.rest.x - in.rest.z) * 0.4);
    float clump = noise.sample(tiled, q / 1.1).r;
    float4 single = noise.sample(tiled, q / 0.21 + 0.37);
    float vary = green * (1.0 - low);
    base *= mix(float3(1.0), (0.45 + clump * 1.1) * mix(float3(0.70, 0.92, 1.05), float3(1.40, 1.12, 0.62), smoothstep(0.34, 0.68, single.g)), vary);
    // Low growth takes the colour of the ground at its foot, lighter at the tip.
    float2 gx = dfdx(in.rest.xz), gy = dfdy(in.rest.xz);
    if (low > 0.0) {   // ivy and crowns never need it: five reads spared
        float3 meadow = meadow_at(in.rest.xz, gx, gy, 0.25, noise);
        base = mix(base, meadow * (0.45 + saturate(in.height / 0.26) * 0.75), low * 0.85);
    }
    lit = mix(lit, max(lit, 0.75), low);
    facing = normalize(mix(facing, float3(0, 1, 0), low));
    ao = mix(ao, max(ao, 0.85), low);
    float3 color = in.indoor > 0.5 ? indoor_light(base, facing, ao, in.lamp, u)
        : light_in(base, facing, lit * ao, ao, indirect(in.world, facing, volume, area), u);
    color += base * float3(1.0, 0.95, 0.35) * u.tintSun.rgb * pow(saturate(dot(-view, u.sun.xyz) * 0.5 + 0.5), 3.0) * lit * ao;
    if (in.indoor <= 0.5) { color += base * lamp_light(in.world, facing, volume, area) * ao; }
    Surface s;
    s.color = float4(finish(color, in.world, u, sky).rgb, coverage ? alpha : 1.0);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

struct ShadowOut {
    float4 position [[position]];
    float2 uv;
};

vertex ShadowOut village_shadow_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                                       const device VillageVertex *v [[buffer(0)]],
                                       constant float4x4 &light [[buffer(1)]], const device Prop *props [[buffer(2)]],
                                       constant MeshBox &box [[buffer(4)]]) {
    return { light * float4(place(props[instance], unpack(v[id], box)), 1), float2(v[id].uv) };
}

fragment void village_shadow_fragment(ShadowOut in [[stage_in]], texture2d_array<float> atlas [[texture(6)]]) {
    if (atlas.sample(leaves, in.uv, 0).a < 0.45) { discard_fragment(); }
}

// The stream of the village, shaded by the water of the world.
vertex WaterOut village_water_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                                     const device VillageVertex *v [[buffer(0)]], constant Uniforms &u [[buffer(1)]],
                                     const device Prop *props [[buffer(2)]], constant MeshBox &box [[buffer(4)]]) {
    VillageVertex in = v[id];
    WaterOut o;
    o.world = place(props[instance], unpack(in, box));
    o.depth = 0.04 + 0.62 * (1.0 - min(abs(in.uv[1] - 0.5) * 2.0, 1.0));
    o.position = u.viewProjection * float4(o.world, 1);
    return o;
}

struct SmokeOut {
    float4 position [[position]];
    float2 corner;
    float alpha;
};

vertex SmokeOut smoke_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                             const device float4 *chimneys [[buffer(0)]], constant Uniforms &u [[buffer(1)]]) {
    uint chimney = instance / 7;
    float t = fract(u.eye.w * 0.085 + float(instance % 7) / 7.0 + float(chimney) * 0.37);
    float3 centre = chimneys[chimney].xyz
        + float3(t * t * 1.5 + sin(t * 9.0 + float(chimney)) * 0.12, t * 2.4, t * t * 0.8);
    float3 view = normalize(centre - u.eye.xyz);
    float3 right = normalize(cross(view, float3(0, 1, 0)));
    float3 up = cross(right, view);
    float2 corner = float2(float(id & 1), float(id >> 1)) * 2.0 - 1.0;
    float size = 0.13 + t * 0.42;
    SmokeOut o;
    o.position = u.viewProjection * float4(centre + (right * corner.x + up * corner.y) * size, 1);
    o.corner = corner;
    o.alpha = smoothstep(0.0, 0.15, t) * (1.0 - t) * 0.42;
    return o;
}

fragment float4 smoke_fragment(SmokeOut in [[stage_in]]) {
    float soft = 1.0 - smoothstep(0.25, 1.0, length(in.corner));
    return float4(0.34, 0.31, 0.36, soft * in.alpha);
}

// ---------------------------------------------------------------- photoscanned nature

// Meshes use the village vertex; extra: layer of the array, wind weight.
struct NatureOut {
    float4 position [[position]];
    float3 world;
    half3 normal;
    half4 tangent;
    float2 uv;
    float4 color;    // linear tint, occlusion
    uint layer [[flat]];
    float fade [[flat]];
    float flowers [[flat]];   // 1: a kit in bloom (Nature.swift)
    float3 current;
    float3 previous;
};

vertex NatureOut nature_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                               const device VillageVertex *v [[buffer(0)]], constant Uniforms &u [[buffer(1)]],
                               const device Prop *props [[buffer(2)]], constant MeshBox &box [[buffer(4)]]) {
    VillageVertex in = v[id];
    Prop p = props[instance];
    float3 base = place(p, unpack(in, box));
    float weight = float(in.extra[1]) / 255.0;
    float3 world = base, before = base;
    if (weight > 0.0) {
        world = sway(base, sqrt(weight) * 0.6, weight * 0.5, u.eye.w, u.player.w);
        before = sway(base, sqrt(weight) * 0.6, weight * 0.5, u.previousEye.w, u.player.w);
    }
    float4 c = float4(uchar4(in.color)) / 255.0;
    NatureOut o;
    o.world = world;
    o.normal = half3(turn(p, float3(char3(in.normal[0], in.normal[1], in.normal[2])) / 127.0));
    o.tangent = half4(float4(turn(p, float3(char3(in.tangent[0], in.tangent[1], in.tangent[2])) / 127.0),
                       in.tangent[3] < 0 ? -1.0 : 1.0));
    o.uv = float2(in.uv);
    // Each plant has its own shade.
    float3 shade = weight > 0.0 ? mix(float3(0.86, 0.95, 0.92), float3(1.14, 1.05, 0.86), fract(p.info.y * 5.7)) : float3(1.0);
    o.color = float4(c.rgb * c.rgb * shade, c.a);
    o.layer = in.extra[0];
    o.fade = p.info.z;
    o.flowers = box.low.w;
    o.position = u.viewProjection * float4(world, 1);
    o.current = (u.current * float4(world, 1)).xyw;
    o.previous = (u.previous * float4(before, 1)).xyw;
    return o;
}

#define NATURE_INPUTS NatureOut in [[stage_in]], constant Uniforms &u [[buffer(1)]], \
    depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]], texture2d<float> noise [[texture(2)]], \
    constant float4 &area [[buffer(5)]], texture2d<float> sky [[texture(7)]], texture3d<float> volume [[texture(9)]], \
    texture2d_array<float> albedo [[texture(10)]], texture2d_array<float> normals [[texture(11)]], \
    texture2d_array<float> orm [[texture(12)]], constant ushort *orm_layers [[buffer(6)]]
#define NATURE_PASS in, u, near, far, moving, noise, area, sky, volume, albedo, normals, orm, orm_layers

// Rocks, trunks, stumps and pebbles.
static Surface nature_solid(NatureOut in, constant Uniforms &u, depth2d<float> near, depth2d<float> far, depth2d<float> moving,
                            texture2d<float> noise, float4 area, texture2d<float> sky, texture3d<float> volume,
                            texture2d_array<float> albedo, texture2d_array<float> normals, texture2d_array<float> orm,
                            constant ushort *orm_layers) {
    float3 n = normalize(float3(in.normal));
    float3 t = normalize(float3(in.tangent.xyz) - n * dot(n, float3(in.tangent.xyz)) + 1e-5);
    float3 nm = normals.sample(aniso, in.uv, in.layer, bias(u.detail.x * 0.5)).rgb * 2.0 - 1.0;
    float3 bump = normalize(t * nm.x + cross(n, t) * (nm.y * in.tangent.w) + n * max(nm.z, 0.2));
    // Repeated orm layers are kept once (scripts/pack_assets.py, share_layers).
    float3 material = orm.sample(tiled, in.uv, orm_layers[in.layer], bias(u.detail.x * 0.5)).rgb;
    float3 base = albedo.sample(aniso, in.uv, in.layer, bias(u.detail.x)).rgb * float3(in.color.rgb);
    float ao = float(in.color.a) * material.r;
    float turned = smoothstep(-0.2, 0.05, dot(n, u.sun.xyz));
    float lit = 0.0;
    if (turned > 0.0) { lit = sun_on(in.world, n, u, near, far, moving, noise) * turned; }
    float3 color = light_in(base, bump, lit * mix(1.0, ao, 0.35), ao, indirect(in.world, n, volume, area), u)
        + base * lamp_light(in.world, bump, volume, area) * ao;
    float3 view = normalize(u.eye.xyz - in.world);
    float rough = clamp(material.g, 0.35, 1.0);
    float gloss = pow(saturate(dot(bump, normalize(view + u.sun.xyz))), 2.0 / (rough * rough * rough * rough));
    color += float3(0.10, 0.07, 0.045) * u.tintSun.rgb * gloss * (1.0 - rough) * lit;
    Surface s;
    s.color = finish(color, in.world, u, sky);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

fragment Surface nature_fragment(NATURE_INPUTS) {
    return nature_solid(NATURE_PASS);
}

fragment Surface nature_fade_fragment(NATURE_INPUTS) {
    if (faded(in.fade, in.position.xy, fract(u.screen.x)) || cut_away(in.world, u, in.position.xy)) { discard_fragment(); }
    return nature_solid(NATURE_PASS);
}

// Leaf cards, grass and plants: light wraps and goes through.
fragment Surface nature_leaf_fragment(NATURE_INPUTS) {
    float4 tex = albedo.sample(tiled, in.uv, in.layer, bias(u.detail.x));
    float alpha = saturate((tex.a - 0.45) / max(fwidth(tex.a), 1e-4) + 0.5);
    if (alpha < (coverage ? 0.05 : 0.5) || faded(in.fade, in.position.xy, fract(u.screen.x)) || cut_away(in.world, u, in.position.xy)) { discard_fragment(); }
    float3 base = tex.rgb * float3(in.color.rgb);
    if (in.flowers > 0.5) { base = vivid(base); }
    float3 n = normalize(float3(in.normal));
    float3 facing = normalize(n + float3(0, 0.6, 0));
    float3 view = normalize(u.eye.xyz - in.world);
    float lit = sun_on(in.world, u.sun.xyz, u, near, far, moving, noise);
    float ao = 0.35 + 0.65 * float(in.color.a);
    float3 color = light_in(base, facing, lit * ao, ao, indirect(in.world, facing, volume, area), u);
    color += base * (float3(1.0, 0.95, 0.35) * u.tintSun.rgb * pow(saturate(dot(-view, u.sun.xyz) * 0.5 + 0.5), 3.0) * lit * ao
                     + lamp_light(in.world, facing, volume, area) * ao);
    Surface s;
    s.color = float4(finish(color, in.world, u, sky).rgb, coverage ? alpha : 1.0);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

struct ScanShadowOut {
    float4 position [[position]];
    float2 uv;
    uint layer [[flat]];
    float fade [[flat]];
};

vertex ScanShadowOut nature_shadow_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                                          const device VillageVertex *v [[buffer(0)]],
                                          constant float4x4 &light [[buffer(1)]], const device Prop *props [[buffer(2)]],
                                          constant MeshBox &box [[buffer(4)]]) {
    return { light * float4(place(props[instance], unpack(v[id], box)), 1), float2(v[id].uv), v[id].extra[0], props[instance].info.z };
}

fragment void nature_shadow_fragment(ScanShadowOut in [[stage_in]], texture2d_array<float> albedo [[texture(10)]]) {
    if (albedo.sample(tiled, in.uv, in.layer).a < 0.45) { discard_fragment(); }
}

fragment void nature_shadow_fade_fragment(ScanShadowOut in [[stage_in]]) {
    if (faded(in.fade, in.position.xy, 0.0)) { discard_fragment(); }
}

fragment void nature_leaf_shadow_fade_fragment(ScanShadowOut in [[stage_in]], texture2d_array<float> albedo [[texture(10)]]) {
    if (faded(in.fade, in.position.xy, 0.0) || albedo.sample(tiled, in.uv, in.layer).a < 0.45) { discard_fragment(); }
}

// Far trees: one quad showing the nearest of 8 x 8 views of the upper half
// space (hemi-octahedron, art/nature/bake.py).
struct Impostor { float4 centre; float4 layer; };   // centre.w: radius

struct ImpostorOut {
    float4 position [[position]];
    float3 world;
    float2 uv, uv1, uv2;
    float3 weights;
    float3 turn0 [[flat]], turn1 [[flat]], turn2 [[flat]];
    uint layer [[flat]];
    float fade [[flat]];
    float3 tint [[flat]];
    float3 current;
    float3 previous;
};

vertex ImpostorOut impostor_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                                   constant Uniforms &u [[buffer(1)]], const device Prop *props [[buffer(2)]],
                                   constant Impostor &kit [[buffer(4)]]) {
    Prop p = props[instance];
    float size = length(float3(p.r0.x, p.r1.x, p.r2.x));
    float3 centre = place(p, kit.centre.xyz);
    // The inverse of a rotation is its transpose: the eye seen by the object.
    float3 away = u.eye.xyz - centre;
    float3 d = float3(dot(float3(p.r0.x, p.r1.x, p.r2.x), away), dot(float3(p.r0.y, p.r1.y, p.r2.y), away),
                      dot(float3(p.r0.z, p.r1.z, p.r2.z), away));
    d.y = max(d.y, 0.0);
    d = normalize(d);
    float2 oct = d.xz / (abs(d.x) + abs(d.y) + abs(d.z));
    // The three baked views around this direction, blended by how close each
    // is: no jump from one view to the next when the camera moves. The card
    // faces the eye itself.
    float2 grid = (float2(oct.x + oct.y, oct.x - oct.y) * 0.5 + 0.5) * 7.0;
    float2 cell = min(floor(grid), float2(6.0));
    float2 f = saturate(grid - cell);
    bool upper = f.x + f.y > 1.0;
    float3 right = cross(float3(0, 1, 0), d);
    right = length(right) < 1e-4 ? float3(1, 0, 0) : normalize(right);
    float3 up = cross(d, right);
    float2 corner = float2(float(id & 1), float(id >> 1)) * 2.0 - 1.0;
    float3 offset = (right * corner.x + up * corner.y) * kit.centre.w;
    ImpostorOut o;
    o.world = centre + float3(dot(p.r0.xyz, offset), dot(p.r1.xyz, offset), dot(p.r2.xyz, offset));
    float2 uv = (float2(corner.x, -corner.y) * 0.5 + 0.5) / 8.0;
    o.uv = uv + (cell + (upper ? float2(1.0) : float2(0.0))) / 8.0;
    o.uv1 = uv + (cell + float2(1, 0)) / 8.0;
    o.uv2 = uv + (cell + float2(0, 1)) / 8.0;
    o.weights = upper ? float3(f.x + f.y - 1.0, 1.0 - f.y, 1.0 - f.x) : float3(1.0 - f.x - f.y, f.x, f.y);
    o.turn0 = p.r0.xyz / size;
    o.turn1 = p.r1.xyz / size;
    o.turn2 = p.r2.xyz / size;
    o.layer = uint(kit.layer.x);
    o.fade = p.info.z;
    // The same shade of green as the mesh of this plant.
    o.tint = mix(float3(0.86, 0.95, 0.92), float3(1.14, 1.05, 0.86), fract(p.info.y * 5.7));
    o.position = u.viewProjection * float4(o.world, 1);
    o.current = (u.current * float4(o.world, 1)).xyw;
    o.previous = (u.previous * float4(o.world, 1)).xyw;
    return o;
}

fragment Surface impostor_fragment(ImpostorOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                   depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]],
                                   texture2d<float> noise [[texture(2)]], texture2d<float> sky [[texture(7)]],
                                   texture2d_array<float> albedo [[texture(10)]],
                                   texture2d_array<float> normals [[texture(11)]],
                                   texture3d<float> volume [[texture(9)]], constant float4 &area [[buffer(5)]]) {
    float2 dx = dfdx(in.uv), dy = dfdy(in.uv);
    float4 a0 = albedo.sample(leaves, in.uv, in.layer, gradient2d(dx, dy));
    float4 a1 = albedo.sample(leaves, in.uv1, in.layer, gradient2d(dx, dy));
    float4 a2 = albedo.sample(leaves, in.uv2, in.layer, gradient2d(dx, dy));
    // Colour weighted by coverage, so that an empty view does not darken.
    float3 w = in.weights * float3(a0.a, a1.a, a2.a);
    float covered = w.x + w.y + w.z;
    float4 tex = float4((a0.rgb * w.x + a1.rgb * w.y + a2.rgb * w.z) / max(covered, 1e-4), covered);
    float alpha = saturate((tex.a - 0.4) / max(fwidth(tex.a), 1e-4) + 0.5);
    if (alpha < (coverage ? 0.05 : 0.5) || faded(in.fade, in.position.xy, fract(u.screen.x)) || cut_away(in.world, u, in.position.xy)) { discard_fragment(); }
    float3 m = (normals.sample(leaves, in.uv, in.layer, gradient2d(dx, dy)).xyz * w.x
                + normals.sample(leaves, in.uv1, in.layer, gradient2d(dx, dy)).xyz * w.y
                + normals.sample(leaves, in.uv2, in.layer, gradient2d(dx, dy)).xyz * w.z) / max(covered, 1e-4) * 2.0 - 1.0;
    float3 n = normalize(float3(dot(in.turn0, m), dot(in.turn1, m), dot(in.turn2, m)) + float3(0, 0.6, 0));
    float lit = sun_on(in.world, u.sun.xyz, u, near, far, moving, noise);
    float3 base = tex.rgb * in.tint;
    // The same light as the leaves of the mesh it stands for (mean occlusion of
    // the kits: 0.35 + 0.65 * 0.77), lamps included, or its tint jumps on approach.
    const float ao = 0.85;
    float3 color = light_in(base, n, lit * ao, ao, indirect(in.world, n, volume, area), u);
    float3 view = normalize(u.eye.xyz - in.world);
    color += base * (float3(1.0, 0.95, 0.35) * u.tintSun.rgb * pow(saturate(dot(-view, u.sun.xyz) * 0.5 + 0.5), 3.0) * lit * ao
                     + lamp_light(in.world, n, volume, area) * ao);
    Surface s;
    s.color = float4(finish(color, in.world, u, sky).rgb, coverage ? alpha : 1.0);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

// ---------------------------------------------------------------- lamp glows

struct HaloOut {
    float4 position [[position]];
    float2 corner;
    float strength;
};

// The bloom a camera sees around a flame, without a bloom pass: one additive
// card per lamp, pulled a little towards the eye so that its own glass does not
// cut it.
vertex HaloOut halo_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                           const device float4 *halos [[buffer(0)]], constant Uniforms &u [[buffer(1)]]) {
    float4 halo = halos[instance];
    float3 away = u.eye.xyz - halo.xyz;
    float distance = max(length(away), 1e-3);
    float3 view = away / distance;
    float3 right = normalize(cross(float3(0, 1, 0), view) + float3(1e-4, 0, 0));
    float3 up = cross(view, right);
    float2 corner = float2(float(id & 1), float(id >> 1)) * 2.0 - 1.0;
    float3 centre = halo.xyz + view * min(0.3, distance * 0.5);
    HaloOut o;
    o.position = u.viewProjection * float4(centre + (right * corner.x + up * corner.y) * halo.w * 0.7, 1);
    o.corner = corner;
    // Close to the eye a card would cover the screen: it fades out there.
    o.strength = smoothstep(0.6, 2.5, distance) * u.sun.w;
    return o;
}

fragment float4 halo_fragment(HaloOut in [[stage_in]]) {
    float r = saturate(1.0 - length(in.corner));
    return float4(float3(0.85, 0.42, 0.13) * (r * r * r) * in.strength, 0);
}

// ---------------------------------------------------------------- sky

struct ScreenOut {
    float4 position [[position]];
    float2 uv;
};

vertex ScreenOut screen_vertex(uint id [[vertex_id]]) {
    float2 p = float2((id << 1) & 2, id & 2);
    return { float4(p * 2 - 1, 0, 1), float2(p.x, 1 - p.y) };
}

struct SkyOut {
    float4 position [[position]];
    float3 ray;   // towards the far point, affine across the screen
};

vertex SkyOut sky_vertex(uint id [[vertex_id]], constant Uniforms &u [[buffer(1)]]) {
    float2 p = float2((id << 1) & 2, id & 2) * 2 - 1;
    // Without jitter in the matrix: a sub-pixel shift of the sky is invisible.
    float4 point = u.inverse * float4(p, 0.5, 1);
    return { float4(p, 0, 1), point.xyz / point.w - u.eye.xyz };
}

fragment Surface sky_fragment(SkyOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                              texture2d<float> sky [[texture(7)]]) {
    float3 d = normalize(in.ray);
    // The clouds drift by turning the whole panorama, very slowly.
    float2 uv = sky_uv(d) + float2(u.eye.w * 0.00006, 0);
    float4 sample = sky.sample(panorama, uv, level(0));
    float toward = saturate(dot(d, u.sun.xyz));
    float3 color = sample.rgb + u.disc.rgb * smoothstep(0.99955, 0.9998, toward) * (1.0 - sample.a);

    Surface s;
    s.color = float4(color * u.sun.w, 1);
    s.motion = motion_of((u.current * float4(d, 0)).xyw, (u.previous * float4(d, 0)).xyw);
    return s;
}

// ---- the panorama itself: single scattering air, then two cloud layers

static float2 sphere(float3 from, float3 d, float radius) {
    float b = dot(from, d);
    float h = b * b - dot(from, from) + radius * radius;
    if (h < 0.0) { return float2(1e9, -1e9); }
    h = sqrt(h);
    return float2(-b - h, -b + h);
}

static float3 air(float3 d, float3 sun) {
    const float planet = 6371e3, top = 6471e3, hr = 8000.0, hm = 1200.0;
    const float3 rayleigh = float3(5.5e-6, 13.0e-6, 22.4e-6);
    const float mie = 14e-6, g = 0.76;
    float3 from = float3(0, planet + 200.0, 0);
    float step = sphere(from, d, top).y / 24.0;
    float2 depth = 0.0;
    float3 r = 0.0, m = 0.0;
    for (int i = 0; i < 24; i++) {
        float3 at = from + d * step * (float(i) + 0.5);
        float height = length(at) - planet;
        float2 here = float2(exp(-height / hr), exp(-height / hm)) * step;
        depth += here;
        float toSun = sphere(at, sun, top).y / 8.0;
        float2 light = 0.0;
        for (int j = 0; j < 8; j++) {
            float h = max(length(at + sun * toSun * (float(j) + 0.5)) - planet, 0.0);
            light += float2(exp(-h / hr), exp(-h / hm)) * toSun;
        }
        float3 through = exp(-(rayleigh * (depth.x + light.x) + mie * 1.1 * (depth.y + light.y)));
        r += here.x * through;
        m += here.y * through;
    }
    float mu = dot(d, sun);
    float pr = 3.0 / (16.0 * 3.14159) * (1.0 + mu * mu);
    float pm = 3.0 / (8.0 * 3.14159) * ((1.0 - g * g) * (1.0 + mu * mu))
        / (pow(1.0 + g * g - 2.0 * mu * g, 1.5) * (2.0 + g * g));
    // A little multiple scattering keeps the horizon from going dull.
    return 19.0 * (pr * rayleigh * r + pm * mie * m) + rayleigh * r * 0.55;
}

// Cumulus between 1500 and 2700 m.
static float cloud_density(float3 at, texture2d<float> noise, bool detail, float edge) {
    float height = (at.y - 1500.0) / 1200.0;
    if (height < 0.0 || height > 1.0) { return 0.0; }
    float2 p = at.xz;
    float weather = noise.sample(tiled, p / 23000.0 + 0.11, level(0)).r;
    float base = noise.sample(tiled, p / 7300.0, level(0)).r * 0.62
        + noise.sample(tiled, p / 2900.0 + 0.37, level(0)).g * 0.38 + (weather - 0.5) * 0.5;
    float profile = smoothstep(0.0, 0.12, height) * (1.0 - smoothstep(0.25, 1.0, height));
    float d = base * profile - 0.40;   // scattered fair weather cumulus
    if (d > -0.10 && detail) {
        float a = noise.sample(tiled, (p + at.y * float2(0.9, -0.6)) / 1100.0, level(0)).b;
        float b = noise.sample(tiled, (p - at.y * float2(0.5, 1.1)) / 370.0 + 0.6, level(0)).g;
        d -= (1.0 - a) * 0.17 + (1.0 - b) * 0.095 - 0.105;
    }
    return saturate(d * edge);
}

fragment float4 sky_bake_fragment(ScreenOut in [[stage_in]], constant SkyParams &p [[buffer(0)]],
                                  texture2d<float> noise [[texture(2)]]) {
    float3 sun = normalize(p.sun.xyz);
    float3 key = normalize(p.key.xyz);   // what lights the clouds: sun or moon
    float y = max((1.0 - in.uv.y) * (1.0 - in.uv.y), 0.0004);
    float phi = (in.uv.x - 0.5) * 6.2831853;
    float3 d = float3(cos(phi) * sqrt(1.0 - y * y), y, sin(phi) * sqrt(1.0 - y * y));
    // Nothing to march once the moment has no scattering left (night).
    float3 color = 0.0, horizon = 0.0, zenith = 0.0;
    if (p.sun.w > 0.0) {
        color = air(d, sun) * p.sun.w;
        horizon = air(normalize(float3(d.x, 0.04, d.z)), sun) * p.sun.w;
        zenith = air(float3(0, 1, 0), sun) * p.sun.w;
    }

    color *= float3(0.74, 0.93, 1.22);   // the curve would otherwise grey the blue
    // Dusk: deeper zenith, a band of fire towards the sun and a rose one
    // opposite, as the long path through the air gives them.
    float facing_sun = saturate(dot(normalize(float3(d.x, 0, d.z)), normalize(float3(sun.x, 0, sun.z))) * 0.5 + 0.5);
    float low_sky = pow(1.0 - y, 6.0);
    color *= mix(1.0, 0.62, smoothstep(0.0, 0.7, y));
    color += p.bandSun.rgb * low_sky * pow(facing_sun, 4.0)
        + p.bandAway.rgb * low_sky * (1.0 - facing_sun)
        + p.zenith.rgb * smoothstep(0.1, 0.8, y)
        + p.floor_.rgb * (1.0 - 0.35 * y);
    horizon += p.floor_.rgb;

    // High thin streaks.
    float2 q = d.xz / (y + 0.06);
    float wisps = noise.sample(tiled, float2(q.x * 0.11 + q.y * 0.03, q.y * 0.55) + 0.37, level(0)).g * 0.7
        + noise.sample(tiled, q * float2(0.6, 1.9), level(0)).b * 0.3;
    float veil = smoothstep(0.62, 0.86, wisps) * 0.22 * smoothstep(0.04, 0.3, y);
    color = mix(color, mix(p.veilAway.rgb, p.veilSun.rgb, facing_sun * facing_sun), veil * 1.5);

    float near = 1500.0 / max(y, 0.035), far = 2700.0 / max(y, 0.035);
    float step = (far - near) / 48.0;
    float jitter = fract(52.9829189 * fract(dot(in.position.xy, float2(0.06711056, 0.00583715))));
    float mu = dot(d, key);
    float phase = 0.75 + 0.9 * pow(saturate(mu), 6.0);
    float through = 1.0;
    float3 gathered = 0.0;
    // Towards the horizon the steps are longer than the edge of a cloud: a
    // sharp edge there bakes into hard blotches.
    float edge = mix(4.0, 11.0, smoothstep(0.05, 0.40, y));
    for (int i = 0; i < 48 && through > 0.02; i++) {
        float3 at = d * (near + step * (float(i) + jitter));
        float density = cloud_density(at, noise, true, edge);
        if (density <= 0.0) { continue; }
        float shade = 0.0;
        for (int j = 1; j <= 5; j++) {
            shade += cloud_density(at + key * float(j * j) * 40.0, noise, false, edge) * float(j) * 80.0;
        }
        float height = saturate((at.y - 1500.0) / 1200.0);
        float3 lit = p.cloudLit.rgb * phase * (exp(-shade * 0.0042) + 0.22 * exp(-shade * 0.0007))
            + mix(p.cloudShade.rgb, zenith * 1.1 + p.cloudShade.rgb + float3(0.05, -0.01, -0.07) * p.sun.w, height * height);
        float kept = exp(-density * step * 0.0065);
        gathered += through * (1.0 - kept) * lit * 0.72;
        through *= kept;
    }
    float fade = smoothstep(0.015, 0.20, y);
    float3 clouded = color * through + gathered;
    color = mix(color, mix(horizon, clouded, 0.25 + 0.75 * fade), smoothstep(0.0, 0.07, y));
    return float4(color, (1.0 - through) * fade);
}

// The shown panorama goes towards the next one: constant-alpha blend.
fragment float4 sky_blend_fragment(ScreenOut in [[stage_in]], texture2d<float> next [[texture(0)]]) {
    return next.read(uint2(in.position.xy));
}

// ---------------------------------------------------------------- to the screen

// The tone curve is a table made once at start-up (`ToneTable.swift`), so the
// choice of curve costs nothing per pixel. Its axes are the logarithm of the
// linear colour; it holds the square root of the result. This pass covers every
// pixel of the screen: it computes in 16 bits.
static half3 develop(half3 c, texture3d<half> table) {
    constexpr sampler grid(filter::linear, address::clamp_to_edge);
    half3 at = saturate((log2(max(c, 1.0h / 4096.0h)) + 12.0h) / 16.0h);
    half size = table.get_width();
    half3 v = table.sample(grid, float3(at * ((size - 1.0h) / size) + 0.5h / size)).rgb;
    return v * v;
}

// Sharpening happens in a bounded space that can be undone exactly.
static half3 squeeze(half3 c) { return c / (1.0h + max(c.r, max(c.g, c.b))); }
static half3 unsqueeze(half3 c) { return c / max(1.0h - max(c.r, max(c.g, c.b)), 1.0h / 64.0h); }

// The picture read and sharpened, still in linear scene light.
static half3 sharpened(float2 uv, float sharpen, texture2d<half> image) {
    constexpr sampler linear(filter::linear, address::clamp_to_edge);
    float2 texel = 1.0 / float2(image.get_width(), image.get_height());
    half3 c = image.sample(linear, uv).rgb;
    if (sharpen > 0) {
        half3 m = squeeze(c);
        half3 a = squeeze(image.sample(linear, uv + float2(texel.x, 0)).rgb);
        half3 b = squeeze(image.sample(linear, uv - float2(texel.x, 0)).rgb);
        half3 d = squeeze(image.sample(linear, uv + float2(0, texel.y)).rgb);
        half3 e = squeeze(image.sample(linear, uv - float2(0, texel.y)).rgb);
        half3 low = min(m, min(min(a, b), min(d, e)));
        half3 high = max(m, max(max(a, b), max(d, e)));
        c = unsqueeze(clamp(m + (m * 4.0h - a - b - d - e) * half(sharpen), low, high));
    }
    return c;
}

fragment half4 screen_fragment(ScreenOut in [[stage_in]], constant float &sharpen [[buffer(0)]],
                               texture2d<half> image [[texture(0)]], texture3d<half> table [[texture(1)]]) {
    half3 c = sharpened(in.uv, sharpen, image);
    c = develop(c, table);
    float2 v = in.uv - 0.5;
    c *= half(1.0 - dot(v, v) * 0.22);
    // Dither against banding in the sky.
    half noise = half(fract(52.9829189 * fract(dot(in.position.xy, float2(0.06711056, 0.00583715)))));
    c = max(c + (noise - 0.5h) / 255.0h * sqrt(max(c, 0.0h)), 0.0h);
    return half4(c, 1);
}

// HDR10 screens (docs/tech/hdr-p3.md): the layer is 10-bit PQ, BT.2020. Same
// table as the SDR pass, so the same colours; lights alone go above SDR white.
fragment float4 screen_hdr_fragment(ScreenOut in [[stage_in]], constant float &sharpen [[buffer(0)]],
                                    constant float &headroom [[buffer(1)]],
                                    texture2d<half> image [[texture(0)]], texture3d<half> table [[texture(1)]]) {
    // Linear, D65, columns.
    const float3x3 to_p3 = float3x3(float3(0.822462, 0.033194, 0.017083), float3(0.177538, 0.966806, 0.072397),
                                    float3(0.0, 0.0, 0.910520));
    const float3x3 to_2020 = float3x3(float3(0.753833, 0.045744, -0.001210), float3(0.198597, 0.941777, 0.017602),
                                      float3(0.047570, 0.012479, 0.983609));
    float3 scene = float3(sharpened(in.uv, sharpen, image));
    // `develop` drops what is negative, outside sRGB: it follows the curve in
    // the same proportion and stays in P3. Nothing of it inside sRGB.
    float peak = max(scene.r, max(scene.g, scene.b));
    float3 inside = float3(develop(half3(scene), table));
    float3 d = saturate(to_p3 * inside + to_p3 * min(scene, 0.0) * (max(inside.r, max(inside.g, inside.b)) / max(peak, 1.0e-6)));
    // Lights only: nothing below 1.5 in scene light, the whole headroom at 5.
    d *= 1.0 + (headroom - 1.0) * smoothstep(0.0, 1.0, (log2(max(peak, 1.0e-6)) - log2(1.5)) / log2(5.0 / 1.5));
    float2 v = in.uv - 0.5;
    d *= 1.0 - dot(v, v) * 0.22;
    // PQ (SMPTE ST 2084): 1.0 here is SDR white, 100 nits of the 10 000 of PQ.
    float3 y = pow(max(to_2020 * d, 0.0) * 0.01, 0.1593017578125);
    float3 e = pow((0.8359375 + 18.8515625 * y) / (1.0 + 18.6875 * y), 78.84375);
    float noise = fract(52.9829189 * fract(dot(in.position.xy, float2(0.06711056, 0.00583715))));
    return float4(e + (noise - 0.5) / 1023.0, 1.0);
}

// ---------------------------------------------------------------- characters
// core/src/character.rs: 24-byte vertices, a palette of 3x4 matrices that
// already place each character in the world. Appended here to use the shared
// lighting; docs/tech/personnages.md.

struct CharacterVertex { packed_ushort3 position; packed_char2 normal; packed_uchar4 joints, weights, color; packed_ushort2 uv; };
struct CharacterDraw {
    uint vertexOffset, indexOffset, indexCount;
    int texture;
    uint flags, palette, previous;   // flags: 1 unlit, 2 cut-out, 4 fur
    float roughness;
    packed_float4 low, size;
    float fade, indoor;
};
struct CharacterOut {
    float4 position [[position]];
    float3 world, current, previous;
    half3 normal;
    half4 color;
    float2 uv;
};

static float3 skinned(const device float4 *palette, uint first, uchar4 joints, float4 weights, float4 p) {
    float4 r0 = 0, r1 = 0, r2 = 0;
    for (int k = 0; k < 4; k++) {
        const device float4 *m = palette + 3 * (first + joints[k]);
        r0 += weights[k] * m[0];
        r1 += weights[k] * m[1];
        r2 += weights[k] * m[2];
    }
    return float3(dot(r0, p), dot(r1, p), dot(r2, p));
}

// Tips of the strands give way to the wind; the roots do not move.
static float3 fur_wind(float2 uv, float time, float strength) {
    float phase = uv.y * 6.2831853;
    return float3(sin(time * 3.1 + phase), 0.3 * sin(time * 4.3 + phase * 2.0), cos(time * 2.6 + phase))
        * (0.006 * strength * uv.x * uv.x);
}

vertex CharacterOut character_vertex(uint id [[vertex_id]], const device CharacterVertex *v [[buffer(0)]],
                                     constant Uniforms &u [[buffer(1)]], const device float4 *palette [[buffer(2)]],
                                     constant CharacterDraw &d [[buffer(4)]]) {
    CharacterVertex in = v[id];
    float4 low = d.low, size = d.size;
    float4 local = float4(low.xyz + float3(ushort3(in.position)) / 65535.0 * size.xyz, 1);
    uchar4 joints = uchar4(in.joints);
    float4 weights = float4(uchar4(in.weights)) / 255.0;
    float2 e = max(float2(char2(in.normal)) / 127.0, float2(-1.0));
    float3 n = float3(e, 1.0 - abs(e.x) - abs(e.y));
    if (n.z < 0) { n.xy = (1.0 - abs(n.yx)) * select(float2(-1), float2(1), n.xy >= 0); }
    float3 world = skinned(palette, d.palette, joints, weights, local);
    float3 before = skinned(palette, d.previous, joints, weights, local);
    float2 uv = float2(ushort2(in.uv)) / 65535.0;
    if (d.flags & 4) {
        world += fur_wind(uv, u.eye.w, u.player.w);
        before += fur_wind(uv, u.previousEye.w, u.player.w);
    }
    CharacterOut o;
    o.world = world;
    o.normal = half3(normalize(skinned(palette, d.palette, joints, weights, float4(n, 0))));
    float4 c = float4(uchar4(in.color)) / 255.0;
    o.color = half4(float4(c.rgb * c.rgb, c.a));
    o.uv = uv;
    o.position = u.viewProjection * float4(world, 1);
    o.current = (u.current * float4(world, 1)).xyw;
    o.previous = (u.previous * float4(before, 1)).xyw;
    return o;
}

static Surface character_surface(CharacterOut in, float3 base, constant Uniforms &u, constant CharacterDraw &d,
                                 depth2d<float> near, depth2d<float> far, texture2d<float> noise,
                                 float4 area, texture2d<float> sky, texture3d<float> volume) {
    float3 color = base;
    if (!(d.flags & 1)) {
        float3 n = normalize(float3(in.normal));
        float3 view = normalize(u.eye.xyz - in.world);
        // Hair and lash cards are seen from both sides.
        if ((d.flags & 2) && dot(n, view) < 0) { n = -n; }
        float lit = 0.0;
        if (d.indoor > 0.5) {
            color = indoor_light(base, n, 1.0, 0.6, u);
        } else {
            float turned = smoothstep(-0.2, 0.05, dot(n, u.sun.xyz));
            if (turned > 0) { lit = sun_through(in.world, n, u, near, far, noise) * turned; }
            float4 gi = indirect(in.world, n, volume, area);
            color = light_in(base, n, lit, 1.0, gi, u) + base * lamp_light(in.world, n, volume, area);
            float rough = max(d.roughness, 0.08);
            float3 h = normalize(u.sun.xyz + view);
            float a2 = rough * rough * rough * rough;
            float nh = saturate(dot(n, h)), lh = saturate(dot(u.sun.xyz, h));
            float spread = nh * nh * (a2 - 1.0) + 1.0;
            float highlight = a2 / (spread * spread * max(lh * lh, 0.1) * (rough * 4.0 + 2.0));
            color += float3(2.60, 1.70, 1.05) * u.tintSun.rgb * 0.04 * min(highlight, 12.0) * saturate(dot(n, u.sun.xyz)) * lit;
            // Glossy parts only (eyes): the sky they mirror.
            if (rough < 0.4) {
                float mirror = 0.03 + (1.0 - rough) * (1.0 - rough) * pow(1.0 - saturate(dot(n, view)), 5.0);
                color += sky_at(reflect(-view, n), sky, 2.0 + rough * 5.0) * mirror * gi.a;
            }
        }
    }
    Surface s;
    s.color = finish(color, in.world, u, sky);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

#define CHARACTER_INPUTS CharacterOut in [[stage_in]], constant Uniforms &u [[buffer(1)]], \
    constant CharacterDraw &d [[buffer(4)]], constant float4 &area [[buffer(5)]], \
    depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]], texture2d<float> noise [[texture(2)]], \
    texture2d<float> sky [[texture(7)]], texture3d<float> volume [[texture(9)]], \
    texture2d_array<float> albedo [[texture(10)]]

// No discard here: hidden surface removal stays on for the common case.
fragment Surface character_fragment(CHARACTER_INPUTS) {
    float3 base = float3(in.color.rgb);
    if (d.texture >= 0) { base *= albedo.sample(aniso, in.uv, 0).rgb; }
    return character_surface(in, base, u, d, near, far, noise, area, sky, volume);
}

// Cut-outs, and the dithered hand-over between two levels of detail.
fragment Surface character_cut_fragment(CHARACTER_INPUTS) {
    float3 base = float3(in.color.rgb);
    float alpha = 1.0;
    if (d.texture >= 0) {
        float4 t = albedo.sample(aniso, in.uv, 0);
        base *= t.rgb;
        alpha = t.a;
    }
    if (((d.flags & 2) && alpha < 0.5) || faded(d.fade, in.position.xy, fract(u.screen.x))) { discard_fragment(); }
    return character_surface(in, base, u, d, near, far, noise, area, sky, volume);
}

// Casters of the moving map: cut-outs and hand-overs of the shown level.
fragment void character_shadow_fragment(CharacterOut in [[stage_in]], constant CharacterDraw &d [[buffer(4)]],
                                        texture2d_array<float> albedo [[texture(10)]]) {
    float alpha = d.texture >= 0 ? albedo.sample(aniso, in.uv, 0).a : 1.0;
    if (((d.flags & 2) && alpha < 0.5) || faded(d.fade, in.position.xy, 0.0)) { discard_fragment(); }
}

struct BlobOut {
    float4 position [[position]];
    float2 at;
    float strength;
};

// Soft shadow under a character: x, y, z, radius.
vertex BlobOut blob_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                           const device float4 *blobs [[buffer(0)]], constant Uniforms &u [[buffer(1)]]) {
    float4 blob = blobs[instance];
    float2 corner = float2(id & 1, id >> 1) * 2.0 - 1.0;
    BlobOut o;
    o.at = corner;
    // Where a real shadow is cast, only the contact is left to darken.
    float4 q = u.shadowCrowd * float4(blob.xyz, 1);
    o.strength = blob.w < 0.0 ? 0.55 : mix(0.32, 0.55, smoothstep(0.85, 0.99, max(abs(q.x), abs(q.y))));
    o.position = u.viewProjection * float4(blob.xyz + float3(corner.x, 0, corner.y) * abs(blob.w) + float3(0, 0.015, 0), 1);
    return o;
}

// Blended as ground * (1 - alpha).
fragment float4 blob_fragment(BlobOut in [[stage_in]]) {
    return float4(0, 0, 0, in.strength * (1.0 - smoothstep(0.25, 1.0, length(in.at))));
}

// ---------------------------------------------------------------- Pompli
// The validated hero (docs/tech/pompli-moteur.md). No skeleton: the rig of
// art/blender/pompli_v10_anim.py is a function of the rest position, evaluated
// here for the skin, the strands and the face. Model frame: Z up, face on -Y.
struct PompliPose {
    float4 root, turn, shape, body, feet[2], arms[6], face, look, props, mouth, light, halo, extra, lod, coat;
};
struct PompliRig {
    float4 eyes[8], mouth, drop, bulge, arms[8];    // eyes: (centre, ew) (right, eh) look up, per eye
};
struct PompliSkin { packed_float3 position; packed_char4 normal; packed_uchar4 color; packed_uchar4 info; };
struct PompliStrand {
    packed_short3 root; ushort part; packed_short3 mid; packed_short3 tip; packed_char2 normal;
    uchar phase; uchar radius; packed_uchar4 color; packed_uchar4 info;
};
struct PompliFace { packed_float3 position; packed_char4 normal; packed_uchar4 info; uint morph; };
struct PompliOut {
    float4 position [[position]];
    float3 current, previous, world;
    half3 normal, albedo, glow;
    half gloss;
    half wet, glint;    // water on him, and the sun mirrored along the strand
    half3 spark;        // lamps and running water, only ever added
};

// Walking posture (docs/tech/posture.md): the middle pulls forward, the top
// trails. A horizontal shear in the rest height, nothing below h = 0.12 (feet).
// BOW, TRAIL and PUSH ride in the free `arms[1..3].w`; -y is forward. PUSH
// carries belly and face forward as one block (flat from h = 0.42 to 0.62, so
// the face stays upright) and half of it fades out towards the crown.
static float pompli_push(float z, constant PompliPose &p, constant PompliRig &g) {
    float h = z / g.bulge.z;
    float rise = saturate((h - 0.12) / 0.30), fall = saturate((h - 0.62) / 0.38);
    return p.arms[3].w * rise * rise * (3.0 - 2.0 * rise) * (1.0 - 0.5 * fall * fall * (3.0 - 2.0 * fall));
}
// The push is whole at the front and a quarter at the back: the belly fills out
// instead of hollowing the back.
static float pompli_front(float y) {
    float b = saturate((y + 0.02) / 0.14);
    return 1.0 - 0.75 * b * b * (3.0 - 2.0 * b);
}
static float pompli_bend(float3 x, constant PompliPose &p, constant PompliRig &g) {
    float u = saturate((x.z / g.bulge.z - 0.12) / 0.88);
    float a = u * (1.0 - u);
    return -p.arms[1].w * 16.0 * a * a + p.arms[2].w * u * u * (3.0 - 2.0 * u)
        - pompli_push(x.z, p, g) * pompli_front(x.y);
}
// For normals and strand tangents: x is dy/dz of the posture on the squashed
// body, y how much the push stretches it front to back.
static float2 pompli_slope(float3 x, constant PompliPose &p, constant PompliRig &g) {
    float h = x.z / g.bulge.z;
    float u = saturate((h - 0.12) / 0.88);
    float rise = saturate((h - 0.12) / 0.30), fall = saturate((h - 0.62) / 0.38);
    float push = rise * (1.0 - rise) * (6.0 / 0.30) * (1.0 - 0.5 * fall * fall * (3.0 - 2.0 * fall))
        - rise * rise * (3.0 - 2.0 * rise) * fall * (1.0 - fall) * (3.0 / 0.38);
    float dz = (u * (1.0 - u) * (6.0 * p.arms[2].w - 32.0 * p.arms[1].w * (1.0 - 2.0 * u)) / 0.88
        - p.arms[3].w * push * pompli_front(x.y)) / (g.bulge.z * p.shape.x);
    float b = saturate((x.y + 0.02) / 0.14);
    return float2(dz, 1.0 + pompli_push(x.z, p, g) * 0.75 * 6.0 * b * (1.0 - b) / 0.14);
}

// Squash and stretch at constant volume, lean, posture, feet, roll, hop.
static float3 pompli_deform(float3 x, constant PompliPose &p, constant PompliRig &g) {
    float height = g.bulge.z, sq = p.shape.x;
    float top = saturate(x.z / height);
    top *= top;
    float low = smoothstep(0.0, 1.0, (0.145 - x.z) / 0.135);
    float left = low * smoothstep(0.0, 1.0, (-x.x + 0.012) / 0.065);
    float right = low * smoothstep(0.0, 1.0, (x.x + 0.012) / 0.065);
    float k = g.bulge.w * (1.0 - sq);
    float wide = (1.0 + k * (sin(M_PI_F * saturate(x.z / height)) - g.bulge.x)) / sqrt(sq * (1.0 + k * k * g.bulge.y));
    float3 y = x * float3(wide, wide, sq);
    y.xy += p.shape.yz * top;
    y.z -= dot(p.shape.yz, p.shape.yz) * top / (2.0 * height);
    y.y += pompli_bend(x, p, g);
    y += p.feet[0].xyz * left + p.feet[1].xyz * right;
    y.x += p.body.y * (right - left);
    float c = cos(p.shape.w), s = sin(p.shape.w);
    y.xz = float2(c * y.x + s * y.z, -s * y.x + c * y.z);
    y.z = max(y.z + p.body.x, 0.0012);
    return y;
}

static float3 pompli_turn(float3 v, constant PompliPose &p) {
    return float3(p.turn.y * v.x - p.turn.x * v.y, v.z, -p.turn.x * v.x - p.turn.y * v.y);
}
static float3 pompli_world(float3 model, constant PompliPose &p) {
    // `arms[0].w`: a little narrower between two walls (core `pompli.rs`).
    model.xy *= p.arms[0].w;
    return p.root.xyz + pompli_turn(model, p) * p.root.w;
}
static float3x3 pompli_arm(constant PompliPose &p, uint arm) {
    return float3x3(p.arms[3 * arm].xyz, p.arms[3 * arm + 1].xyz, p.arms[3 * arm + 2].xyz);
}

// Light from inside (v9), per vertex: what the coat emits towards the eye.
static float3 pompli_glow(float3 at, float3 n, float3 world, constant PompliPose &p, constant PompliRig &g,
                          constant Uniforms &u) {
    float3 centre = pompli_deform(float3(0.0, 0.0, 0.232), p, g) + float3(0.0, 0.0, p.halo.x);
    float3 rel = at - centre;
    float3 to = normalize(u.eye.xyz - world);
    float3 v = float3(p.turn.y * to.x - p.turn.x * to.z, -p.turn.x * to.x - p.turn.y * to.z, to.y);
    float3 squeeze = float3(1.0, 1.0, 1.0 / 1.45);
    float3 re = rel * squeeze, ve = normalize(v * squeeze);
    float b = length(re - ve * dot(re, ve)), d = length(rel), size = p.halo.y;
    float core = exp(-pow(b / (0.170 * size), 2.0)), fall = exp(-pow(d / (0.27 * size), 2.0));
    float rim = pow(saturate(1.0 - abs(dot(n, v))), 2.2) * exp(-pow(d / 0.25, 4.0));
    float e = (0.13 + 0.44 * core + 0.20 * fall + 0.70 * rim) * 1.13 * 1.08 * p.light.w;
    // Full under a roof; by day the sky lights him too, and the sum burnt flat.
    e *= mix(0.72, 1.0, saturate(p.extra.y));
    float3 tint = mix(float3(1.0, 0.80, 0.62), p.light.rgb, core);
    tint = mix(tint, float3(1.0, 0.66, 0.34), saturate(2.0 * rim));
    tint = mix(tint, float3(1.0, 0.90, 0.66), 0.22 * exp(-pow(b / 0.150, 2.0)));
    return tint * e;
}

static PompliOut pompli_out(float3 world, float3 before, constant Uniforms &u) {
    PompliOut o;
    o.world = world;
    o.position = u.viewProjection * float4(world, 1);
    o.current = (u.current * float4(world, 1)).xyw;
    o.previous = (u.previous * float4(before, 1)).xyw;
    o.gloss = 0.0;
    o.wet = 0.0;
    o.glint = 0.0;
    o.spark = half3(0.0);
    return o;
}

// ---- Water on him (docs/tech/eau.md, pass 3). Shading only: nothing below
// moves, thins or tints a strand. `rest` is the root in the rest pose.
static float pompli_noise(float3 rest) {
    return sin(dot(rest, float3(83.0, 51.0, 17.0))) * sin(dot(rest, float3(-37.0, 79.0, 29.0)));
}

// Water held (x) and running (y) where the water touched: below the line, with
// a soft ragged edge, plus the splash marks.
static float2 pompli_water(float3 rest, constant WaterFx &fx) {
    float noise = pompli_noise(rest);
    float t = clamp(saturate(rest.z / 0.482 + 0.05 * noise) * 16.0 - 0.5, 0.0, 15.0);
    int i = int(t), j = min(i + 1, 15);
    float step_ = smoothstep(0.3, 0.7, t - float(i));   // a short edge: the line reads from afar
    float wet = smoothstep(0.02, 0.75, mix(fx.wet[i / 4][i % 4], fx.wet[j / 4][j % 4], step_));
    float run = smoothstep(0.02, 0.35, mix(fx.film[i / 4][i % 4], fx.film[j / 4][j % 4], step_));
    for (int k = 0; k < 8; k++) {
        float4 spot = fx.spots[k];
        if (spot.w > 0.004) {
            float3 d = float3((rest.xy / (length(rest.xy) + 0.0001) - spot.xy) * 0.11, rest.z - spot.z * 0.482);
            float reach = 0.018 + 0.022 * spot.w;
            float mark = 1.0 - smoothstep(0.5 * reach, reach, length(d) * (1.0 + 0.35 * noise));
            wet = max(wet, mark * smoothstep(0.02, 0.4, spot.w));
        }
    }
    return float2(wet, run);
}

struct PompliSheen { float glint; float3 spark; };

static PompliSheen pompli_sheen(float3 rest, float3 world, float3 normal, float tip,
                               float2 water, float3 eye, float3 sun, constant WaterFx &fx) {
    PompliSheen o;
    float look = fx.flow.z;
    o.glint = 0.0;
    float3 spark = float3(0.0);
    // Glint, lamps and horizon are all scaled by the water held: none, nothing to do.
    if (water.x > 0.0) {
        float3 view = normalize(eye - world);
        // Mirrored by the skin under the strands, not by each strand: neighbours
        // light up together, in broad unbroken sheets rather than grains.
        float reach = 0.75 + 0.25 * tip;
        float facing = saturate(dot(normal, view));
        float to_sun = saturate(dot(normal, normalize(view + sun)));
        o.glint = look * water.x * reach * (0.07 * pow(to_sun, 10.0) + 0.15 * pow(to_sun, 48.0));
        for (int k = 0; k < 3; k++) {
            float4 lamp = fx.lamps[k];
            float3 to = lamp.xyz - world;
            float d2 = dot(to, to) + 0.0001;
            to /= sqrt(d2);
            spark += float3(1.0, 0.90, 0.78) * (lamp.w * pow(saturate(dot(normal, normalize(view + to))), 32.0) / (1.0 + 0.6 * d2));
        }
        spark *= 0.30;
        // The horizon mirrored all around him.
        float band = (dot(normal, view) * 2.0) * normal.y - view.y;
        band = exp(-(band - 0.05) * (band - 0.05) * 22.0);
        spark += float3(0.20, 0.25, 0.34) * (band * (1.0 - 0.85 * facing));
        spark *= water.x * reach;
        // The face stays calm: short strands radiating from it would read as frost.
        float face = 1.0 - smoothstep(0.7, 1.15, length(float2(rest.x / 0.15, (rest.z - 0.27) / 0.12))) ;
        float calm = 1.0 - 0.8 * face * step(rest.y, -0.08);
        spark *= look * calm;
        o.glint *= calm;
    }
    // Rivulets: thin meandering lanes, a bright head with its trail above.
    float stream = 0.0;
    if (water.y > 0.0 && rest.z < 0.36) {   // exactly zero above, or with nothing running
        float lane = atan2(rest.y, rest.x) * (24.0 / (2.0 * M_PI_F)) + 0.45 * sin(rest.z * 55.0);
        float column = floor(lane);
        float seed = fract(sin(column * 12.9898) * 43758.5453);
        float across = 1.0 - smoothstep(0.15, 0.5, abs(fract(lane) - 0.5));
        float q = 1.0 - fract(rest.z * 4.5 + fx.flow.x + seed * 7.0);
        stream = water.y * (1.0 - smoothstep(0.24, 0.36, rest.z)) * across * step(seed, 0.5) * q * q * q * q * q;
    }
    o.spark = spark + float3(0.46, 0.58, 0.82) * (stream * look * 0.55);
    return o;
}

#define POMPLI_INPUTS constant Uniforms &u [[buffer(1)]], constant WaterFx &fx [[buffer(9)]], \
    constant PompliPose *p [[buffer(10)]], constant PompliRig &g [[buffer(11)]]

// p[0] is this frame, p[1] the previous one.
vertex PompliOut pompli_skin_vertex(uint id [[vertex_id]], const device PompliSkin *v [[buffer(0)]], POMPLI_INPUTS) {
    PompliSkin in = v[id];
    float3 x = float3(in.position);
    float3 n = float3(char4(in.normal).xyz) / 127.0;
    uchar4 info = uchar4(in.info);
    float4 c = float4(uchar4(in.color)) / 255.0;
    float shadow = float(info.y) / 255.0;
    float fold = p[0].lod.x;
    if (fold > 0.0) {   // slide onto the vertex of the far mesh
        PompliSkin to = v[uint(info.z) | uint(info.w) << 8];
        x = mix(x, float3(to.position), fold);
        n = mix(n, float3(char4(to.normal).xyz) / 127.0, fold);
        c = mix(c, float4(uchar4(to.color)) / 255.0, fold);
        shadow = mix(shadow, float(uchar4(to.info).y) / 255.0, fold);
    }
    float3 at, before, turned;
    float gain = 1.0;
    if (info.x == 0) {
        at = pompli_deform(x, p[0], g);
        before = pompli_deform(x, p[1], g);
        float k = g.bulge.w * (1.0 - p[0].shape.x);
        float wide = (1.0 + k * (sin(M_PI_F * saturate(x.z / g.bulge.z)) - g.bulge.x));
        turned = n / float3(wide, wide, p[0].shape.x);
        float2 slope = pompli_slope(x, p[0], g);
        turned.y /= slope.y;
        turned.z -= turned.y * slope.x;
        turned = normalize(turned);
        float c = cos(p[0].shape.w), s = sin(p[0].shape.w);
        turned.xz = float2(c * turned.x + s * turned.z, -s * turned.x + c * turned.z);
        gain = 1.0 - 0.30 * shadow;
    } else {
        uint arm = info.x - 1;
        float3 shoulder = g.arms[4 * arm].xyz;
        at = pompli_arm(p[0], arm) * x + pompli_deform(shoulder, p[0], g);
        before = pompli_arm(p[1], arm) * x + pompli_deform(shoulder, p[1], g);
        turned = pompli_arm(p[0], arm) * n;
        gain = 1.45;
    }
    float3 world = pompli_world(at, p[0]);
    PompliOut o = pompli_out(world, pompli_world(before, p[1]), u);
    float3 albedo = mix(c.rgb * c.rgb, float3(1.0, 0.238, 0.402), saturate(0.55 * p[0].look.w * c.a * float(info.x == 0)));
    albedo *= p[0].coat.rgb;   // white for the hero
    o.normal = half3(pompli_turn(turned, p[0]));
    o.albedo = half3(albedo);
    o.glow = half3(albedo * pompli_glow(at, turned, world, p[0], g, u) * gain);
    if (fx.flow.y > 0.0) {   // the skin under the strands only mirrors the sky
        float3 rest = info.x == 0 ? x : g.arms[4 * (info.x - 1)].xyz + x;
        o.wet = half(pompli_water(rest, fx).x * fx.flow.z);
    }
    return o;
}

struct PompliCurve { float3 base, before, n, mid, tip, off; };

// Where a strand is this frame: root, posed normal and curve, lag of the tips
// and wind (the roots do not move). The water drops hang from the same curve.
static PompliCurve pompli_curve(float3 root, float3 mid, float3 tip, float3 n, int part, float phase,
                                constant PompliPose &p, constant PompliPose &was, constant PompliRig &g) {
    float3 base, before;
    if (part == 0) {
        base = pompli_deform(root, p, g);
        before = pompli_deform(root, was, g);
        float c = cos(p.shape.w), s = sin(p.shape.w);
        n.z /= p.shape.x;
        float2 slope = pompli_slope(root, p, g);
        n.y /= slope.y;
        n.z -= n.y * slope.x;
        n = normalize(float3(c * n.x + s * n.z, n.y, -s * n.x + c * n.z));
        float3x3 roll = float3x3(float3(c, 0, -s), float3(0, 1, 0), float3(s, 0, c));
        float3 stretch = float3(1.0, 1.0, p.shape.x);
        mid *= stretch;
        tip *= stretch;
        // The strand leans with the skin under it, less as the push grows:
        // the fur of the forehead keeps standing out at a run.
        float lean = slope.x * (1.0 - saturate(p.arms[3].w / 0.07));
        mid.y += lean * mid.z;
        tip.y += lean * tip.z;
        mid = roll * mid;
        tip = roll * tip;
    } else {
        int arm = part - 1;
        float3x3 m = pompli_arm(p, arm);
        float3 shoulder = g.arms[4 * arm].xyz;
        base = m * root + pompli_deform(shoulder, p, g);
        before = pompli_arm(was, arm) * root + pompli_deform(shoulder, was, g);
        mid = m * mid;
        tip = m * tip;
        n = m * n;
    }
    float long_ = length(mid) + length(tip - mid);
    float lag = phase * (2.0 * M_PI_F / 256.0);
    float time = p.turn.z, wind = p.feet[1].w;
    float3 off;
    off.z = clamp(p.body.z * (1.0 + 0.25 * sin(lag)), -0.5 * long_, 0.5 * long_);
    off.x = 0.15 * off.z * sin(lag) - p.body.w * long_;
    off.y = -p.feet[0].w * long_;
    float gust = 0.55 + 0.45 * sin(M_PI_F * time - dot(base, float3(26.0, 9.0, 11.0)) * 0.55);
    off += float3(1.0, 0.25, 0.08) * (wind * gust * long_);
    off.z += 0.3 * wind * sin(5.0 * M_PI_F * time + lag) * long_;
    PompliCurve o;
    o.base = base;
    o.before = before;
    o.n = n;
    o.mid = mid;
    o.tip = tip;
    o.off = off;
    return o;
}

// One instance per strand: a curved ribbon of five corners facing the camera.
vertex PompliOut pompli_strand_vertex(uint id [[vertex_id]], uint iid [[instance_id]],
                                      const device PompliStrand *v [[buffer(0)]], POMPLI_INPUTS) {
    PompliStrand in = v[iid];
    float3 root = float3(short3(in.root)) * (0.6 / 32767.0);
    float3 mid = float3(short3(in.mid)) * (0.15 / 32767.0);
    float3 tip = float3(short3(in.tip)) * (0.15 / 32767.0);
    float2 oct = float2(char2(in.normal)) / 127.0;
    float3 n = float3(oct, 1.0 - abs(oct.x) - abs(oct.y));
    if (n.z < 0.0) { n.xy = (1.0 - abs(n.yx)) * select(float2(-1), float2(1), n.xy >= 0.0); }
    n = normalize(n);

    // `lod.z` (habitants far away): the ribbon flattens onto its chord. At 1 only
    // corners 0, 1 and the tip are sent (3 vertices), which draw the same triangle.
    float thin = p[0].lod.z;
    uint corner = thin >= 1.0 && id == 2 ? 4 : id;
    float at_u = corner < 2 ? 0.0 : (corner < 4 ? 0.5 : 1.0);
    PompliCurve curve = pompli_curve(root, mid, tip, n, int(in.part), float(in.phase), p[0], p[1], g);
    float3 base = curve.base, before = curve.before, off = curve.off;
    n = curve.n;
    mid = curve.mid;
    tip = curve.tip;

    // Curve through root, middle and tip.
    float3 along = mid * (4.0 * at_u * (1.0 - at_u)) + tip * (at_u * (2.0 * at_u - 1.0)) + off * pow(at_u, 1.6);
    float3 tangent = mid * (4.0 - 8.0 * at_u) + tip * (4.0 * at_u - 1.0);
    if (thin > 0.0) {
        float3 chord = tip + off;
        along = mix(along, chord * at_u, thin);
        tangent = mix(tangent, chord, thin);
    }
    float3 at = base + along;
    at.z = max(at.z, 0.0012);
    float3 world = pompli_world(at, p[0]);
    before = pompli_world(before + along, p[1]);

    // Fewer and wider with the distance; the last ones of the prefix shrink to nothing.
    float count = p[0].turn.w, total = p[0].extra.w;
    float edge = min(0.12 * count, total - count) + 1.0;
    float kept = saturate((count - float(iid)) / edge);
    float radius = float(in.radius) / 255.0 * 0.002 * p[0].root.w * p[0].halo.w * kept * (1.0 + 0.16 * thin);   // same area once flat
    float3 side = normalize(cross(pompli_turn(tangent, p[0]), u.eye.xyz - world) + float3(1e-7, 0.0, 0.0));
    float lateral = corner == 4 ? 0.0 : ((corner & 1) ? 1.0 : -1.0);
    float taper = mix(1.0 - 0.9 * pow(at_u, 1.4), 1.0 - at_u, thin);
    float3 offset = side * (radius * lateral * taper);
    world += offset;
    before += offset;

    PompliOut o = pompli_out(world, before, u);
    if (kept <= 0.0) { o.position = float4(0, 0, -1, 1); }
    float4 c = float4(uchar4(in.color)) / 255.0;
    uchar4 info = uchar4(in.info);
    float dark = float(info.y) / 255.0;
    float shade = mix(mix(dark, 1.0, smoothstep(0.0, 1.0, at_u / 0.75)), mix(dark, 1.0, at_u), thin) / mix(dark, 1.0, 0.741);
    float lean = 0.35 * lateral * (1.0 - thin * at_u);
    float3 albedo = c.rgb * c.rgb * shade;
    albedo = mix(albedo, float3(1.0, 0.238, 0.402), clamp(0.62 * p[0].look.w * float(info.x) / 255.0, 0.0, 0.9));
    albedo *= p[0].coat.rgb;   // white for the hero
    // The normal of the skin lights the strand; a little of its own side rounds it.
    float3 normal = pompli_turn(n, p[0]);
    o.normal = half3(normalize(normal + side * lean));
    o.albedo = half3(albedo);
    float gain = 2.0 * c.a * (0.80 + 0.55 * at_u) / 1.075;
    o.glow = half3(albedo * pompli_glow(base + along, n, world, p[0], g, u) * gain);
    if (fx.flow.y > 0.0) {
        float3 rest = in.part == 0 ? root : g.arms[4 * (in.part - 1)].xyz + root;
        float2 water = pompli_water(rest, fx);
        if (water.x + water.y > 0.0) {
            PompliSheen sheen = pompli_sheen(rest, world, normalize(normal), at_u, water, u.eye.xyz, u.sun.xyz, fx);
            o.wet = half(water.x * fx.flow.z);
            o.glint = half(sheen.glint);
            o.spark = half3(sheen.spark);
            // A little light through the wet tips, a cool neutral shade in the hollows.
            float hollow = saturate(fx.flow.z * water.x) * (1.0 - 0.2 * smoothstep(0.0, 0.85, at_u));
            o.glow *= half3(1.0 - float3(0.36, 0.28, 0.16) * hollow);
        }
    }
    return o;
}

// Kinds: 0 eye, 1 glint, 2 lips, 3 tongue, 4 squeezed eye, 5 sweat, 6 star, 7 "Z", 8 glint of a drop.
vertex PompliOut pompli_face_vertex(uint id [[vertex_id]], const device PompliFace *v [[buffer(0)]], POMPLI_INPUTS,
                                    const device packed_float3 *shapes [[buffer(12)]],
                                    constant uint &shape_size [[buffer(13)]]) {
    PompliFace in = v[id];
    float3 x = float3(in.position);
    float3 n = float3(char4(in.normal).xyz) / 127.0;
    uchar4 info = uchar4(in.info);
    uint kind = info.x, index = info.y;
    float fold = p[0].lod.x;
    if (fold > 0.0) {   // the eye domes slide like the skin; the rest points at itself
        PompliFace to = v[uint(info.z) | uint(info.w) << 8];
        x = mix(x, float3(to.position), fold);
        n = mix(n, float3(char4(to.normal).xyz) / 127.0, fold);
    }
    float3 at[2], normal = n;
    bool shown = true;
    for (int f = 0; f < 2; f++) {
        constant PompliPose &q = p[f];
        float3 y = x;
        if (kind <= 1 || kind == 4) {
            float4 centre = g.eyes[4 * index], right = g.eyes[4 * index + 1];
            float3 look = g.eyes[4 * index + 2].xyz, up = g.eyes[4 * index + 3].xyz;
            float side = index == 0 ? -1.0 : 1.0;
            float3 c = pompli_deform(centre.xyz + right.xyz * q.look.x + up * q.look.y, q, g);
            if (kind != 4) {
                float e = clamp(x.x / centre.w, -1.0, 1.0);
                y.z = x.z * (1.0 - 0.86 * q.face.x) + q.face.y * right.w * (0.55 - e * e) * q.face.x
                    - q.face.z * side * x.x;
                y *= q.face.w * (1.0 + side * q.look.z);
            }
            float3x3 m = float3x3(right.xyz, look, up);
            at[f] = m * y + c;
            if (f == 0) {
                normal = m * n;
                bool squeezed = q.props.w > 0.5;
                shown = kind == 4 ? squeezed : !squeezed && !(kind == 1 && q.face.x > 0.45);
            }
        } else if (kind <= 3) {
            uint a = uint(q.mouth.x) * shape_size + in.morph, b = uint(q.mouth.y) * shape_size + in.morph;
            y = mix(float3(shapes[a]), float3(shapes[b]), q.mouth.z);
            y = g.mouth.xyz + (y - g.mouth.xyz) * q.mouth.w;
            at[f] = pompli_deform(y, q, g);
        } else if (kind == 5 || kind == 8) {
            const float off[3] = { 0.0, 0.5, 0.27 }, sizes[3] = { 1.15, 0.85, 0.7 }, angles[3] = { 48.0, 20.0, 72.0 };
            float ph = fract(q.turn.z * 1.6 + off[index]);
            float angle = angles[index] * (M_PI_F / 180.0);
            float3 d = float3(cos(angle), 0.0, sin(angle));
            float3 fly = d * (0.045 + 0.075 * ph) + float3(0.012, -0.02, 0.0);
            float k = q.props.x * sizes[index] * min(1.0, 0.45 + 3.0 * ph) * (1.0 - 0.5 * max(ph - 0.7, 0.0) / 0.3);
            float3 temple = pompli_deform(g.drop.xyz, q, g) + fly;
            if (kind == 5) {
                float tilt = atan2(-d.x, -d.z), c = cos(tilt), s = sin(tilt);
                float3 w = x * float3(1.0, 1.0, 1.25) * k;
                at[f] = float3(c * w.x + s * w.z, w.y, -s * w.x + c * w.z) + temple;
            } else {
                at[f] = x * k + temple + float3(-0.004, -0.0125, 0.004) * k;
            }
            if (f == 0) { shown = q.props.x >= 0.05; }
        } else if (kind == 6) {
            const float3 where[3] = { float3(-0.235, -0.10, 0.43), float3(0.245, -0.10, 0.47), float3(0.205, -0.12, 0.30) };
            const float sizes[3] = { 2.0, 1.5, 1.1 };
            float twinkle = 0.65 + 0.35 * sin(2.0 * M_PI_F * (1.6 * q.turn.z + float(index) / 3.0));
            at[f] = x * (sizes[index] * twinkle * q.props.z) + where[index];
            if (f == 0) { shown = q.props.z >= 0.05; }
        } else {
            float ph = fract(q.turn.z / 3.0 + float(index) / 3.0);
            at[f] = x * ((0.012 + 0.024 * ph) * q.props.y / 0.02)
                  + float3(0.15 + 0.09 * ph + 0.012 * sin(6.0 * ph), -0.10, 0.40 + 0.17 * ph);
            if (f == 0) { shown = q.props.y >= 0.05; }
        }
    }
    float3 world = pompli_world(at[0], p[0]);
    PompliOut o = pompli_out(world, pompli_world(at[1], p[1]), u);
    if (!shown) { o.position = float4(0, 0, -1, 1); }
    // Linear albedo, gloss, own light.
    const float3 albedos[9] = { float3(0.0037, 0.0024, 0.006), float3(0.0), float3(0.042, 0.0048, 0.013),
        float3(0.871, 0.162, 0.262), float3(0.0037, 0.0024, 0.006), float3(0.275, 0.658, 1.0),
        float3(0.0), float3(0.0), float3(0.0) };
    const float3 emits[9] = { float3(0.0), float3(1.5), float3(0.0), float3(0.19, 0.036, 0.058), float3(0.0),
        float3(0.033, 0.079, 0.12), float3(1.6, 1.31, 0.64), float3(1.1, 1.02, 0.88), float3(1.5) };
    o.albedo = half3(albedos[kind]);
    o.glow = half3(emits[kind]);
    o.normal = half3(pompli_turn(normal, p[0]));
    o.gloss = (kind == 0 || kind == 4 || kind == 5) ? 1.0h : 0.0h;
    return o;
}

// What a villager wears (core `accessories.rs`): rigid, bent with his body.
struct PompliAccessory { packed_float3 position; packed_char4 normal; packed_uchar4 color; };

vertex PompliOut pompli_accessory_vertex(uint id [[vertex_id]], const device PompliAccessory *v [[buffer(0)]],
                                         POMPLI_INPUTS) {
    PompliAccessory in = v[id];
    float3 x = float3(in.position);
    float3 world = pompli_world(pompli_deform(x, p[0], g), p[0]);
    PompliOut o = pompli_out(world, pompli_world(pompli_deform(x, p[1], g), p[1]), u);
    float3 c = float3(uchar3(uchar4(in.color).xyz)) / 255.0;
    o.albedo = half3(c * c);
    o.glow = half3(c * c * (float(uchar4(in.color).w) / 255.0));   // the whites' own light
    o.normal = half3(pompli_turn(float3(char4(in.normal).xyz) / 127.0, p[0]));
    o.gloss = 0.0h;
    return o;
}

// Villagers only (`coat.w` 1): one gain on the three channels, so the hue
// stays. It fades as the brightest channel nears `KNEE`: this grade alone
// crosses nothing (`pompli_final` adds the chosen 30 % on top).
static float3 pompli_brighter(float3 color) {
    const float GAIN = 0.40, KNEE = 0.95;
    float peak = max(max(color.r, color.g), color.b);
    return color * (1.0 + GAIN * max(0.0, 1.0 - peak / KNEE));
}

// The neutral curve of `ToneTable.swift` and its exact inverse, for the villagers
// only: a gain chosen on the picture must be applied to what the screen shows.
static float3 neutral_shown(float3 x) {
    float low = min(x.r, min(x.g, x.b));
    float3 c = (x - 0.6 * (low < 0.08 ? low - 6.25 * low * low : 0.04)) * 1.05;
    float peak = max(c.r, max(c.g, c.b));
    if (peak < 0.76) { return c; }
    float top = 1.0 - 0.0576 / (peak - 0.52);
    return mix(c * (top / peak), float3(top), 1.0 - 1.0 / (0.15 * (peak - top) + 1.0));
}

static float3 neutral_scene(float3 y) {
    float top = max(y.r, max(y.g, y.b));
    if (top >= 0.76) {
        float peak = 0.0576 / (1.0 - top) + 0.52;
        float grey = 1.0 - 1.0 / (0.15 * (peak - top) + 1.0);
        y = max((y - grey * top) / (1.0 - grey), 0.0) * (peak / top);
    }
    float3 c = y / 1.05;
    float low = min(c.r, min(c.g, c.b));
    float was = low < 0.056 ? (sqrt(0.16 + 15.0 * low) - 0.4) / 7.5 : low + 0.024;
    return c + (was - low);
}

// Villagers' final light: the grade above, then +30 % of the light on screen
// (chosen on 02/01 on a picture), one factor on the three displayed channels, so
// hue and saturation stay. The factor stops where the brightest one reaches
// 0.94: nothing burns, and the scene value stays under the HDR lights (1.5).
// `coat.w` is 0 for the hero, who keeps his own. His halo and pool do not change.
constant float VILLAGER_LIGHT = 1.30;

static float3 pompli_final(float3 color, float villager) {
    if (villager <= 0.5) { return color; }
    float3 lit = pompli_brighter(color), shown = neutral_shown(lit);
    float gain = min(VILLAGER_LIGHT, 0.94 / max(max(shown.r, max(shown.g, shown.b)), 1.0e-4));
    return gain > 1.0 ? neutral_scene(shown * gain) : lit;
}

// For RenderTests: rgb is a graded colour, w is `coat.w`.
kernel void pompli_final_probe(const device float4 *in [[buffer(0)]], device float4 *out [[buffer(1)]],
                               uint i [[thread_position_in_grid]]) {
    out[i] = float4(pompli_final(in[i].rgb, in[i].w), 1);
}

static Surface pompli_surface(PompliOut in, constant Uniforms &u, constant PompliPose *p,
                              depth2d<float> near, depth2d<float> far, texture2d<float> noise, float4 area,
                              texture2d<float> sky, texture3d<float> volume) {
    float3 n = normalize(float3(in.normal)), albedo = float3(in.albedo);
    float3 color;
    // `extra.y` ramps across a doorway (0 to 1 over 0.65 m): the two lights are
    // mixed there, and only there are both computed.
    float inside = saturate(p->extra.y);
    float through = -1.0;   // the sun's shadow here, read at most once
    if (inside < 1.0) {
        float turned = smoothstep(-0.2, 0.05, dot(n, u.sun.xyz));
        if (turned > 0) { through = sun_through(in.world, n, u, near, far, noise); }
        float lit = turned > 0 ? through * turned : 0.0;
        // A third of the scene's light: with half, white fur burnt flat in
        // daylight (red at 250 top to bottom) and hid its own light.
        float3 half_ = albedo * 0.34;
        color = light_in(half_, n, lit, 1.0, indirect(in.world, n, volume, area), u)
              + half_ * lamp_light(in.world, n, volume, area);
    }
    if (inside > 0.0) {
        float3 room = indoor_light(albedo * 0.34, n, 1.0, 0.6, u);
        color = inside < 1.0 ? mix(color, room, inside) : room;
    }
    color += float3(in.glow);
    if (in.wet > 0.0h || any(in.spark > 0.0h)) {
        color += float3(in.spark);
        if (inside < 1.0) {
            float3 view = normalize(u.eye.xyz - in.world);
            float facing = saturate(dot(n, view));
            float mirror = 0.02 + 0.30 * pow(1.0 - facing, 4.0);
            float3 up = reflect(-view, n);
            color += sky_at(float3(up.x, abs(up.y), up.z), sky, 2.0) * (mirror * float(in.wet) * (1.0 - inside));
            if (in.glint > 0.0h) {
                if (through < 0.0) { through = sun_through(in.world, n, u, near, far, noise); }
                color += float3(2.20, 2.30, 2.50) * u.tintSun.rgb * (float(in.glint) * through * (1.0 - inside));
            }
        }
    }
    if (in.gloss > 0.0h) {
        float3 view = normalize(u.eye.xyz - in.world);
        float mirror = 0.03 + 0.8 * pow(1.0 - saturate(dot(n, view)), 5.0);
        color += sky_at(reflect(-view, n), sky, 2.0) * mirror;
    }
    Surface s;
    // His own grade, fitted on the Metal pictures of 0.18.0 against the v9
    // render: less red where he is brightest (the crown burnt), less orange
    // below. Held under 0.7 so that shade is not tinted further.
    float3 lit3 = finish(color, in.world, u, sky).rgb;
    s.color = float4(lit3 * float3(1.11, 1.33, 1.66) / (1.0 + 0.43 * max(lit3.r, 0.7)), 1);
    s.color.rgb = pompli_final(s.color.rgb, p->coat.w);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

#define POMPLI_PIXEL PompliOut in [[stage_in]], constant Uniforms &u [[buffer(1)]], \
    constant PompliPose *p [[buffer(10)]], constant float4 &area [[buffer(5)]], \
    depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]], depth2d<float> moving [[texture(16)]], texture2d<float> noise [[texture(2)]], \
    texture2d<float> sky [[texture(7)]], texture3d<float> volume [[texture(9)]]

// No discard here: hidden surface removal stays on for the common case.
fragment Surface pompli_fragment(POMPLI_PIXEL) {
    return pompli_surface(in, u, p, near, far, noise, area, sky, volume);
}

// Close to the eye he is dithered away.
fragment Surface pompli_fade_fragment(POMPLI_PIXEL) {
    if (faded(p->extra.x, in.position.xy, fract(u.screen.x))) { discard_fragment(); }
    return pompli_surface(in, u, p, near, far, noise, area, sky, volume);
}

struct PompliQuad {
    float4 position [[position]];
    float2 at;
    float4 color [[flat]];
};

// ---- Casters of the moving map: depth only.
// The far skin, grown by the length of the coat; no strands, no face.
vertex float4 pompli_cast_vertex(uint id [[vertex_id]], const device PompliSkin *v [[buffer(0)]],
                                 constant float4x4 &light [[buffer(1)]], constant PompliPose *p [[buffer(10)]],
                                 constant PompliRig &g [[buffer(11)]]) {
    PompliSkin in = v[id];
    float3 n = float3(char4(in.normal).xyz) / 127.0;
    float3 x = float3(in.position);
    uint limb = uchar4(in.info).x;
    float3 at;
    if (limb == 0) {
        at = pompli_deform(x + n * 0.016, p[0], g);
    } else {
        at = pompli_arm(p[0], limb - 1) * (x + n * 0.016) + pompli_deform(g.arms[4 * (limb - 1)].xyz, p[0], g);
    }
    return light * float4(pompli_world(at, p[0]), 1);
}

vertex float4 pompli_cast_accessory_vertex(uint id [[vertex_id]], const device PompliAccessory *v [[buffer(0)]],
                                           constant float4x4 &light [[buffer(1)]], constant PompliPose *p [[buffer(10)]],
                                           constant PompliRig &g [[buffer(11)]]) {
    return light * float4(pompli_world(pompli_deform(float3(v[id].position), p[0], g), p[0]), 1);
}

// 0: halo behind him, 1: warm pool on the ground (both added); 2: contact shadow (multiplied).
vertex PompliQuad pompli_quad_vertex(uint id [[vertex_id]], uint kind [[instance_id]],
                                     constant Uniforms &u [[buffer(1)]], constant PompliPose *p [[buffer(10)]]) {
    float2 corner = float2(id & 1, id >> 1) * 2.0 - 1.0;
    float height = p->extra.z, scale = p->root.w;
    float near = saturate(1.0 - height / (0.9 * scale));
    float3 ground = float3(p->root.x, p->halo.z, p->root.z);
    // The hero's orange; warm white for a villager (`village-pomplis.json`, `lueur`).
    float3 tone = mix(float3(1.0, 0.62, 0.32), float3(1.0, 0.93, 0.85), p->coat.w);
    float3 world;
    PompliQuad o;
    if (kind == 0) {
        float3 middle = p->root.xyz + float3(0.0, 0.25 * scale, 0.0);
        float3 away = normalize(middle - u.eye.xyz);
        float3 right = normalize(cross(float3(0, 1, 0), away));
        float3 up = cross(away, right);
        world = middle + away * (0.25 * scale) + (right * corner.x + up * corner.y) * (0.55 * scale);
        o.color = float4(tone * (0.22 * p->light.w * p->extra.x), 0.55 / 0.245);
    } else {
        float radius = (kind == 1 ? 0.60 : 0.30 * (0.65 + 0.35 * near)) * scale;
        world = ground + float3(corner.x, 0.0, corner.y) * radius + float3(0.0, kind == 1 ? 0.012 : 0.018, 0.0);
        // A villager beyond the shadow map keeps the darker contact.
        float4 q = u.shadowCrowd * float4(ground, 1);
        float far = p->lod.w > 0.5 ? smoothstep(0.85, 0.99, max(abs(q.x), abs(q.y))) : 0.0;
        o.color = kind == 1 ? float4(tone * (0.10 * p->light.w * near), 2.2)
                            : float4(0.0, 0.0, 0.0, mix(0.32, 0.55, max(saturate(p->extra.y), far)) * near * p->extra.x);
    }
    o.at = corner;
    o.position = u.viewProjection * float4(world, 1);
    return o;
}

fragment float4 pompli_light_fragment(PompliQuad in [[stage_in]]) {
    float r = length(in.at) * in.color.w;
    return float4(in.color.rgb * (exp(-r * r) * saturate(4.0 * (1.0 - length(in.at)))), 0.0);
}

fragment float4 pompli_shadow_fragment(PompliQuad in [[stage_in]]) {
    return float4(0, 0, 0, in.color.a * (1.0 - smoothstep(0.25, 1.0, length(in.at))));
}

// Half width and half depth of the coat every 6 cm of the rest model, from 0.06.
static float2 pompli_girth(float z) {
    const float2 girth[8] = { float2(0.206, 0.163), float2(0.209, 0.171), float2(0.205, 0.168), float2(0.206, 0.164),
                              float2(0.195, 0.159), float2(0.171, 0.143), float2(0.135, 0.117), float2(0.010, 0.010) };
    float t = clamp((z - 0.06) / 0.06, 0.0, 6.99);
    int i = int(t);
    return mix(girth[i], girth[i + 1], t - float(i));
}

// Clear drops at the tips of one strand in 24 (the strands are shuffled at cook,
// so they cover him evenly); one in four lets go and falls while water runs.
// One bead in seven instead runs down the coat, stretched along its way.
struct PompliBead {
    float4 position [[position]];
    float2 at;
    float shine [[flat]];
};

vertex PompliBead pompli_bead_vertex(uint id [[vertex_id]], uint iid [[instance_id]],
                                     const device PompliStrand *v [[buffer(0)]], POMPLI_INPUTS) {
    uint strand = iid * 24;
    PompliStrand in = v[strand];
    float3 root = float3(short3(in.root)) * (0.6 / 32767.0);
    float3 rest = in.part == 0 ? root : g.arms[4 * (in.part - 1)].xyz + root;
    float2 water = pompli_water(rest, fx);
    float hang = fract(float(iid) * 0.7548777), falls = fract(float(iid) * 0.5698403);
    bool runs = iid % 7 == 0;
    float cycle = 0.0, z = 0.0;
    float3 path = float3(0.0);
    if (runs) {   // from a wet height down to the belly, faster and faster
        float angle = fract(float(iid) * 0.1381966) * 2.0 * M_PI_F;
        float from = 0.10 + 0.30 * hang;
        cycle = fract(fx.state.z * (0.35 + 0.25 * falls) + falls * 7.0);
        z = from - (from - 0.045) * cycle * cycle;
        angle += 0.07 * sin(z * 70.0 + falls * 6.0);
        path = float3(float2(cos(angle), sin(angle)) * pompli_girth(z) * 1.045, z);
        water = pompli_water(float3(path.xy, from), fx);
    }
    float kept = saturate((0.65 * water.x - hang) * 5.0) * step(float(strand), p[0].turn.w - 1.0);
    // Most drops gather low; none on the face.
    float3 where = runs ? path : rest;
    kept *= saturate(1.0 - 4.0 * (where.z - 0.14) * step(0.45, hang * 1.6));
    if (runs) { kept = saturate(water.y * 3.0) * smoothstep(0.0, 0.12, cycle) * (1.0 - smoothstep(0.85, 1.0, cycle)); }
    if (where.y < -0.09 && abs(where.x) < 0.14 && where.z > 0.17 && where.z < 0.36) { kept = 0.0; }
    PompliBead o;
    o.at = float2(float(id & 1), float(id >> 1)) * 2.0 - 1.0;
    o.shine = u.sun.w;
    if (kept <= 0.0) {
        o.position = float4(0, 0, -1, 1);
        return o;
    }
    float3 mid = float3(short3(in.mid)) * (0.15 / 32767.0);
    float3 tip = float3(short3(in.tip)) * (0.15 / 32767.0);
    float2 oct = float2(char2(in.normal)) / 127.0;
    PompliCurve curve = pompli_curve(root, mid, tip, normalize(float3(oct, 1.0 - abs(oct.x) - abs(oct.y))), int(in.part),
                                     float(in.phase), p[0], p[1], g);
    float3 at = curve.base + curve.tip + curve.off;
    at.z = max(at.z, 0.0012);
    float3 world = pompli_world(at, p[0]);
    float stretch = 1.25, size = 0.45 + 1.55 * falls * falls * falls;
    if (runs) {
        world = pompli_world(pompli_deform(path, p[0], g), p[0]);
        stretch = 1.8 + 1.6 * cycle;
        size = 0.7 + 0.8 * hang;
    } else if (falls < 0.25 && water.y > 0.0) {
        float c = fract(fx.state.z * 0.6 + hang * 5.0);
        float drop = max(c - 0.35, 0.0) / 0.65;    // swells first, then lets go
        world.y = max(world.y - 0.55 * drop * drop, fx.body.y);
        kept *= mix(1.0, smoothstep(0.0, 0.3, c) * (1.0 - smoothstep(0.85, 1.0, c)), water.y);
        stretch += 1.6 * drop;
    }
    if (fx.state.x > 0.0 && world.y < fx.state.w) { kept = 0.0; }   // under water
    float radius = 0.0050 * p[0].root.w / 1.5 * size * kept * min(fx.flow.z, 1.5);
    if (!runs) { world.y -= 0.8 * radius * stretch; }   // hangs under the tip
    float3 view = normalize(u.eye.xyz - world);
    float3 right = normalize(cross(float3(0, 1, 0), view));
    float3 up = cross(view, right);
    world += view * (1.6 * radius) + (right * o.at.x + up * (o.at.y * stretch)) * radius;
    o.position = kept > 0.0 ? u.viewProjection * float4(world, 1) : float4(0, 0, -1, 1);
    return o;
}

// A bead of clear water: a thin bright rim, the light gathered low, one glint.
static float4 pompli_bead_color(float2 at) {
    at.x *= 1.0 + 0.55 * max(at.y, 0.0);    // a drop: narrower at the top
    float r = length(at);
    float inside = 1.0 - smoothstep(0.8, 1.0, r);
    float rim = smoothstep(0.45, 0.95, r);
    float glint = 1.0 - smoothstep(0.08, 0.34, length(at - float2(-0.3, 0.35)));
    float low = 1.0 - smoothstep(0.1, 0.6, length(at - float2(0.15, -0.45)));
    float alpha = (0.05 + 0.34 * rim * rim) * inside;
    float3 color = float3(0.40, 0.52, 0.76) * alpha + float3(0.30, 0.33, 0.38) * (low * inside)
                 + float3(1.3, 1.28, 1.22) * (glint * inside);
    return float4(color, alpha);
}

fragment float4 pompli_bead_fragment(PompliBead in [[stage_in]]) {
    float4 c = pompli_bead_color(in.at);
    return float4(c.rgb * in.shine, c.a);
}
