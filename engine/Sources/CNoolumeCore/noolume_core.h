// C ABI of core/ffi. Keep in sync with core/ffi/src/lib.rs.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define NOOLUME_SEED 7
#define NOOLUME_NODE_VERTICES 1221

typedef struct NoolumeGame NoolumeGame;
typedef struct NoolumePlant NoolumePlant;

// Column-major matrices and float4 only: same layout in Rust, C and MSL.
typedef struct {
    float view_projection[16], current[16], previous[16], inverse[16], shadow_near[16], shadow_far[16];
    float eye[4], previous_eye[4], sun[4], screen[4], player[4], detail[4], cut[4], room[4][4];
    float tint_sun[4], tint_sky[4], disc[4];
    float shadow_hero[16], shadow_crowd[16];
    float sea[4];  // water level over the eye, 1 when under, 1 while swimming
} NoolumeUniforms;

typedef struct {
    float sun[4], key[4], band_sun[4], band_away[4], zenith[4], veil_away[4], veil_sun[4];
    float cloud_lit[4], cloud_shade[4], floor[4];
} NoolumeSkyParams;

typedef struct {
    float dt;
    float stick[2];
    float look[2];
    uint32_t width, height, thermal, touched, temporal_supported;
    uint32_t spatial_supported;
    uint32_t jump; // the jump finger is down
    float dive;    // dive buttons: -1 down, 1 up
} NoolumeInput;

typedef struct { float x, z, size; uint32_t quads; } NoolumeNode;
typedef struct { int32_t cx, cz; uint32_t level, count, segments; float width; } NoolumeGrass;
typedef struct { float rows[12]; float info[4]; } NoolumeProp;
typedef struct { uint32_t species, lod, first, count; } NoolumeDraw;
typedef struct { float position[3]; uint8_t shape[4]; uint8_t tone[4]; } NoolumeBlade;
typedef struct { float position[3]; int8_t normal[4]; uint8_t cover[4];
                 float coarse_height; int8_t coarse_normal[4]; uint8_t coarse_cover[4]; } NoolumeGround;
typedef struct { float position[3]; float normal[3]; uint8_t color[4]; uint8_t extra[4]; } NoolumeVertex;

// flags: material (0 opaque, 1 foliage, 2 water) | fading << 2.
typedef struct { uint32_t mesh, flags, first, count, index_first, index_count; } NoolumeVillageDraw;

// Water on the character, core/src/water.rs. Feet first in wet and film.
typedef struct {
    float body[4], state[4], wet[4][4], film[4][4], ripples[16][4], lamps[6][4];
    float flow[4], spots[8][4];
} NoolumeWaterFx;
typedef struct { float at[4], look[4]; } NoolumePrint;
typedef struct { float at[4], motion[4]; } NoolumeDrop;

typedef struct {
    NoolumeUniforms uniforms;
    uint32_t sky_slot;
    float sky_phase;
    NoolumeSkyParams sky[3];
    uint32_t mode, tier, render_width, render_height, msaa, fps, update_far_shadow, update_near_shadow, reset_history, level;
    const NoolumeNode *nodes; uint32_t node_count;
    const NoolumeGrass *grass; uint32_t grass_count;
    const NoolumeProp *instances; uint32_t instance_count;
    const NoolumeDraw *props; uint32_t prop_count;
    const NoolumeDraw *near_shadow; uint32_t near_shadow_count;
    const NoolumeDraw *far_shadow; uint32_t far_shadow_count;
    const NoolumeVillageDraw *village; uint32_t village_count;
    const NoolumeVillageDraw *village_shadow; uint32_t village_shadow_count;
    const NoolumeVillageDraw *village_far; uint32_t village_far_count;
    const NoolumeProp *village_instances; uint32_t village_instance_count;
    uint32_t triangles, shadow_triangles, cells_built;
    NoolumeWaterFx water;
    const NoolumePrint *prints; uint32_t print_count;
    const NoolumeDrop *drops; uint32_t drop_count;
} NoolumeFrame;

typedef struct { float frame_ms, gpu_ms, cpu_ms; uint32_t thermal, triangles; } NoolumeSample;
typedef struct { float at_s, frame_ms, gpu_ms, cpu_ms; uint32_t built; } NoolumeHitch;

typedef struct {
    const NoolumeVertex *vertices; uint32_t vertex_count;
    const uint32_t *indices; uint32_t index_count;
    NoolumePlant *owner;
} NoolumePlantData;

// Packed cooked files (scripts/pack_assets.py): decoded length (0 when the file
// is not packed), then the decoding itself, on every core (0 when damaged).
size_t noolume_unpacked_length(const uint8_t *data, size_t length);
uint32_t noolume_unpack(const uint8_t *data, size_t length, uint8_t *out, size_t capacity);
// Only the wanted pieces of a cooked file, packed or not: written to `into`, or
// handed to `sink` (from several threads) when `into` is NULL. Pieces sorted by
// offset, not overlapping. 0 when the file is damaged or a piece is wrong.
typedef struct { size_t offset; size_t length; uint8_t *into; } NoolumePiece;
typedef void (*NoolumeSink)(void *context, size_t index, const uint8_t *bytes, size_t length);
uint32_t noolume_unpack_pieces(const uint8_t *data, size_t length, const NoolumePiece *pieces, size_t count,
                               NoolumeSink sink, void *context);
// Before noolume_new. 0 when the cooked file cannot be read.
uint32_t noolume_load_village(const uint8_t *data, size_t length);
void noolume_village_anchor(float *xyz);
// Mode, render width, render height, MSAA samples of the first frame.
void noolume_first_targets(const char *settings, uint32_t width, uint32_t height, uint32_t temporal,
                           uint32_t spatial, uint32_t *out);
NoolumeGame *noolume_new(const char *settings);
void noolume_free(NoolumeGame *game);
const char *noolume_settings_template(void);
const char *noolume_errors(NoolumeGame *game);
float noolume_look_speed(const NoolumeGame *game);
// The fingers (core/src/touch.rs). phase: 0 began, 1 moved, 2 ended, else cancelled.
typedef struct { float stick[2], drag[2]; uint32_t jump, touched; } NoolumeTouchRead;
void noolume_touch(NoolumeGame *game, uint64_t id, uint32_t phase, float x, float y, float width, double time);
void noolume_touch_clear(NoolumeGame *game);
NoolumeTouchRead noolume_touch_read(NoolumeGame *game, double time);
NoolumeFrame noolume_frame(NoolumeGame *game, const NoolumeInput *input);
void noolume_record_sown(NoolumeGame *game, int32_t cx, int32_t cz, uint32_t level, uint32_t count);
uint32_t noolume_sample(NoolumeGame *game, NoolumeSample sample, NoolumeHitch hitch);
// 0 ten-minute trial, 1 mode comparison, 2 tier comparison, other: stop.
void noolume_run(NoolumeGame *game, uint32_t kind);
typedef struct {
    uint32_t cls, meshes, impostor, triangles[3], vertices[3];
    float distances[2], far_end, height, radius, reach, low[3], high[3];
} NoolumeKit;
void noolume_set_kits(NoolumeGame *game, const NoolumeKit *kits, uint32_t count);
void noolume_set_nature(NoolumeGame *game, uint32_t on);
uint32_t noolume_nature_triangles(const NoolumeGame *game);
uint32_t noolume_green_vertices(const NoolumeGame *game);
void noolume_forget_shadows(NoolumeGame *game);
// Tests: keeps choosing levels of detail from where the camera was.
void noolume_hold_detail(NoolumeGame *game, bool hold);
void noolume_place(NoolumeGame *game, float x, float z, float yaw, float pitch);
// 0 next display mode, 1 next triangle tier, 2 village full or lean.
void noolume_cycle(NoolumeGame *game, uint32_t what);
void noolume_demo_report(NoolumeGame *game);
// Lamps the water may mirror, four floats each. At load only.
void noolume_set_lamps(NoolumeGame *game, const float *lamps, uint32_t count);
// 0 live, 1 progress, 2 report, 3 CSV, 4 worst frames, 5 slow frame journal, 6 mode and tier.
const char *noolume_text(NoolumeGame *game, uint32_t what);

uint32_t noolume_blade_capacity(uint32_t level);
uint32_t noolume_blades(uint32_t seed, int32_t cx, int32_t cz, uint32_t level, NoolumeBlade *out);
// The same sowing from candidate `from` on, `from` being the capacity of a
// coarser level: that level followed by this is the whole of this one.
uint32_t noolume_blades_from(uint32_t seed, int32_t cx, int32_t cz, uint32_t level, uint32_t from, NoolumeBlade *out);
void noolume_node(uint32_t seed, float x, float z, float size, NoolumeGround *out, float *low);
uint32_t noolume_node_indices(uint16_t *out);
// The quads of a node where water can show; UINT32_MAX when over `room`.
uint32_t noolume_node_water(const NoolumeGround *vertices, uint16_t *out, uint32_t room);
NoolumePlantData noolume_plant(uint32_t species, uint32_t lod);
void noolume_plant_free(NoolumePlant *owner);
void noolume_contact(uint32_t seed, float x, float z, float size, uint32_t n, uint8_t *out);
void noolume_noise(uint32_t size, uint32_t seed, uint8_t *out);

// Characters (core/ffi/src/cast.rs).
typedef struct {
    uint32_t vertex_offset, index_offset, index_count; // bytes in the geometry, 16-bit indices
    int32_t texture;                                   // -1: vertex colours only
    uint32_t flags, palette, previous;                 // 1 unlit, 2 cut-out, 4 fur
    float roughness;
    float low[4], size[4];
    float fade, indoor;
} NoolumeCastDraw;

typedef struct {
    const float *palette; // 3 rows of 4 floats per bone, this frame then the previous one
    uint32_t palette_floats;
    const NoolumeCastDraw *draws;
    uint32_t draw_count;
    const float *blobs;   // x, y, z, radius per shadow
    uint32_t blob_count;
} NoolumeCastFrame;

typedef struct {
    uint32_t geometry_offset, geometry_size, texture_count;
    uint32_t texture_offsets[64];
} NoolumeCastAssets;

// `data`: the header and models (decoded) of a file of `file_length` bytes.
uint32_t noolume_load_characters(const uint8_t *data, size_t length, size_t file_length, NoolumeCastAssets *out);
NoolumeCastFrame noolume_cast(NoolumeGame *game, float dt, const float *view_projection, const float *eye);
// What should be heard this frame, core/src/sound.rs. Call after noolume_cast.
typedef struct { uint32_t kind, variant; float at[3]; float gain; } NoolumeSoundEvent;
typedef struct {
    NoolumeSoundEvent events[6]; uint32_t event_count;
    float music[4] /* village, forest, water, night */, ambience[5] /* wind, stream, fire, crickets, leaves */, stream_at[3], fire_at[3], listener[3], listener_yaw;
} NoolumeSound;
NoolumeSound noolume_sound(NoolumeGame *game, float dt);

// Pompli (core/ffi/src/pompli.rs): `PompliPose` of Scene.metal. All float4.
typedef struct {
    float root[4], turn[4], shape[4], body[4], feet[2][4], arms[2][3][4];
    float face[4], look[4], props[4], mouth[4], light[4], halo[4], extra[4], lod[4], coat[4];
} NoolumePompli;

// The villagers' accessories: 20-byte vertices and 16-bit indices; ranges[18]: first index, count per villager.
const void *noolume_accessories(uint32_t *vertex_count, const uint16_t **indices, uint32_t *index_count,
                                uint32_t *ranges);
// Writes this frame's pose to out[0] and the previous one to out[1].
void noolume_pompli(NoolumeGame *game, float dt, const float *eye, uint32_t strands, NoolumePompli *out);
// The villagers (core villagers.rs): two poses for each one in view, nearest
// first; returns how many (at most `capacity`). Call before noolume_cast.
uint32_t noolume_villagers(NoolumeGame *game, float dt, const float *view_projection, const float *eye,
                           uint32_t strands, NoolumePompli *out, uint32_t capacity);
