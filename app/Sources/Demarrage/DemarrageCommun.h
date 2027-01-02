// Toute l'image du démarrage. Compilé par Metal (Demarrage.metal) ET par g++ (banc/rendu.cpp) :
// le banc mesure donc ce code, pas une réécriture. `Tex` fournit net/flou/halo/couleur.
// Longueurs en pixels de la référence (2532 x 1170).
#ifndef DEMARRAGE_COMMUN_H
#define DEMARRAGE_COMMUN_H

struct DemarrageEntree {
    float largeur, hauteur;   // drawable, pixels
    float rayon;              // coins de l'écran, pixels du drawable
    float temps;              // secondes d'animation, 0 ... 2.4
    float grain;              // 1 ; 0 pour les mesures
    float pad0, pad1, pad2;
};

struct DemarrageImage {       // calculé au sommet, identique pour tous les pixels
    float E, f, retrait, S, op, R, z, eclat, ob, q, kl, kw, temps, grain, rayon, L, H;
};

// Bézier cubique (0,0) (x1,y1) (x2,y2) (1,1) : y pour x = t.
inline float dm_courbe(float x1, float y1, float x2, float y2, float a, float b, float temps) {
    float t = clamp((temps - a) / (b - a), 0.0f, 1.0f);
    if (t <= 0.0f || t >= 1.0f) return t;
    float lo = 0.0f, hi = 1.0f, s = 0.5f;
    for (int i = 0; i < 24; i++) {
        s = 0.5f * (lo + hi);
        float u = 1.0f - s;
        if (3.0f*u*u*s*x1 + 3.0f*u*s*s*x2 + s*s*s < t) lo = s; else hi = s;
    }
    float u = 1.0f - s;
    return 3.0f*u*u*s*y1 + 3.0f*u*s*s*y2 + s*s*s;
}

// -110 log(somme des 4 exp) : distance douce aux bords.
inline float dm_doux(float x, float y, float L, float H) {
    float s = exp(-x/110.0f) + exp(-(L-x)/110.0f) + exp(-y/110.0f) + exp(-(H-y)/110.0f);
    return max(-110.0f * log(s), 0.0f);
}

inline DemarrageImage dm_preparer(DemarrageEntree e) {
    DemarrageImage o;
    float t = e.temps;
    o.kw = e.largeur / 2532.0f;
    o.kl = min(o.kw, e.hauteur / 1170.0f);
    o.L = e.largeur / o.kl; o.H = e.hauteur / o.kl; o.rayon = e.rayon / o.kl;
    float allume = dm_courbe(.45f,0.f,.25f,1.f, .03f, .46f, t);
    float eteint = dm_courbe(.45f,0.f,.30f,1.f, .58f, 1.58f, t);
    o.f = dm_courbe(.55f,0.f,.30f,1.f, .28f, 1.15f, t);
    float bokeh = dm_courbe(.45f,0.f,.35f,1.f, .30f, .66f, t);
    o.q = dm_courbe(.60f,0.f,.22f,1.f, .30f, 1.18f, t);
    float mot = dm_courbe(.45f,0.f,.35f,1.f, .30f, .74f, t);
    float net = dm_courbe(.50f,0.f,.20f,1.f, .34f, 1.34f, t);
    o.S = dm_courbe(.60f,0.f,.35f,1.f, 2.05f, 2.40f, t);
    o.E = allume * (1.0f - eteint);
    o.retrait = 1.0f - 0.6f * eteint;
    o.op = mot * (1.0f - o.S);
    o.ob = bokeh * (1.0f - o.S);
    o.R = 19.0f * pow(max(1.0f - net, 0.0f), 1.2f) + 26.0f * o.S;
    o.z = 1.0f + .035f * (1.0f - net) - .012f * o.S;
    if (abs(o.z - 1.0f) <= 1e-4f) o.z = 1.0f;   // la référence ne zoome pas en deçà
    float s = sin(3.14159265f * clamp((t - .62f) / 1.05f, 0.0f, 1.0f));
    o.eclat = s * s;
    o.temps = t; o.grain = e.grain;
    return o;
}

inline float dm_hasard(uint x, uint y, uint n) {
    uint h = x * 1664525u + y * 1013904223u + n * 374761393u;
    h = (h ^ (h >> 15)) * 2246822519u;
    h = (h ^ (h >> 13)) * 3266489917u;
    h ^= h >> 16;
    return float(h >> 8) * (1.0f / 16777216.0f);
}

// Bicubique (a = -1, celle de Pillow) d'une couche nette, au point p en pixels.
template <typename Tex>
inline float dm_bicubique(thread const Tex& tex, float2 p, uint couche) {
    float x = p.x - 0.5f, y = p.y - 0.5f;
    float i = floor(x), j = floor(y);
    float u = x - i, v = y - j;
    float wx[4] = { u*(u*(2.0f-u)-1.0f), u*u*(u-2.0f)+1.0f, u*(u*(1.0f-u)+1.0f), u*u*(u-1.0f) };
    float wy[4] = { v*(v*(2.0f-v)-1.0f), v*v*(v-2.0f)+1.0f, v*(v*(1.0f-v)+1.0f), v*v*(v-1.0f) };
    float somme = 0.0f;
    for (int m = 0; m < 4; m++) {
        float ligne = 0.0f;
        for (int n = 0; n < 4; n++) ligne += wx[n] * tex.texel(int(i) + n - 1, int(j) + m - 1, couche);
        somme += wy[m] * ligne;
    }
    return somme;
}

// Mot flouté de rayon R, au point p de la boîte 1425 x 579 (pixels).
template <typename Tex>
inline float dm_mot(thread const Tex& tex, float2 p, float R) {
    const float r[12] = {3.f, 4.f, 5.f, 6.5f, 8.f, 10.f, 12.f, 14.f, 16.5f, 19.f, 22.5f, 26.f};
    float2 uv = float2(p.x / 1426.0f, p.y / 580.0f);   // 713 x 290 texels de 2 px
    uint i = 0u;
    while (i < 10u && R > r[i+1u]) i++;
    float k = clamp((R - r[i]) / (r[i+1u] - r[i]), 0.0f, 1.0f);
    if (R > 12.0f) return mix(tex.flou(uv, i), tex.flou(uv, i + 1u), k);
    // Jusqu'à 12, la demi-résolution s'écarte de la référence sur les bords (14 niveaux au rayon 3,4) :
    // couches pleines. La demi ne sert qu'à écarter les pixels tout vides ou tout pleins.
    float large = R < 3.0f ? tex.flou(uv, 0u) : mix(tex.flou(uv, i), tex.flou(uv, i + 1u), k);
    if (large <= 0.0f || large >= 1.0f) return large;
    // Rayons des couches pleines ; à 0,5 le disque ne floute pas encore.
    const float rn[12] = {0.5f, 0.9142136f, 1.0f, 1.5f, 2.0f, 3.0f, 4.0f, 5.0f, 6.5f, 8.0f, 10.0f, 12.0f};
    uint n = 0u;
    while (n < 10u && R > rn[n+1u]) n++;
    float m = clamp((R - rn[n]) / (rn[n+1u] - rn[n]), 0.0f, 1.0f);
    if (n == 0u) {   // jusqu'à 0,914 le noyau est 1 + 4 voisins de poids R - 0,5 : le mélange n'est pas linéaire en R
        float w = max(R - 0.5f, 0.0f);
        m = min(6.4142136f * w / (1.0f + 4.0f * w), 1.0f);
    }
    float a = dm_bicubique(tex, p, n);
    return m > 0.0f ? mix(a, dm_bicubique(tex, p, n + 1u), m) : a;
}

// pix : centre du pixel, origine en haut à gauche. Rend la couleur sRGB ; `couvert` reçoit la part
// du mot et des reflets dans ce pixel.
template <typename Tex>
inline float3 dm_pixel(thread const Tex& tex, DemarrageImage o, float2 pix, thread float& couvert) {
    couvert = 0.0f;
    const float3 nuit = float3(16.f/255.f, 14.f/255.f, 34.f/255.f);
    const float3 lait = float3(255.f/255.f, 247.f/255.f, 234.f/255.f);
    const float3 blanc = float3(1.f, 1.f, 1.f);
    float3 c = nuit;

    if (o.E > 1e-4f) {                                          // la lumière des bords
        float2 p = float2(pix.x / o.kl, pix.y / o.kl);
        float rc = o.rayon;
        float qx = abs(p.x - o.L*0.5f) - (o.L*0.5f - rc);
        float qy = abs(p.y - o.H*0.5f) - (o.H*0.5f - rc);
        float ax = max(qx, 0.0f), ay = max(qy, 0.0f);
        float bord = max(-(sqrt(ax*ax + ay*ay) + min(max(qx, qy), 0.0f) - rc), 0.0f);
        float doux = dm_doux(p.x, p.y, o.L, o.H);
        float ang = atan2((p.y - o.H*0.5f) / o.H, (p.x - o.L*0.5f) / o.L);
        float flux = 1.0f + .24f*sin(2.0f*ang + 3.1f*o.temps) + .12f*sin(3.0f*ang - 4.3f*o.temps);
        float halo = exp(-(doux / ((62.0f + 190.0f*o.f) * o.retrait * flux)));
        float x = bord / (12.0f + 90.0f*o.f);
        float fil = exp(-x*x) * (1.0f - .9f*o.f);
        float a = clamp(o.E * (1.0f - (1.0f - .90f*halo) * (1.0f - fil)), 0.0f, 1.0f);
        if (a >= 1e-4f) c = tex.couleur(((a + .12f) / 1.24f * 1240.0f + .5f) / 1241.0f);
    }

    // position par rapport au centre, à l'échelle du mot
    float2 d = float2((pix.x - o.L*o.kl*0.5f) / o.kw, (pix.y - o.H*o.kl*0.5f) / o.kw);

    if (o.op > 1e-4f) {
        float2 b = float2(d.x + 713.0f, d.y + 296.0f);          // dans la boîte du mot
        if (b.x > -30.0f && b.x < 1455.0f && b.y > -30.0f && b.y < 609.0f) {
            float2 s = float2((b.x - 712.5f) / o.z + 712.5f, (b.y - 289.5f) / o.z + 289.5f);
            float a = clamp(dm_mot(tex, s, o.R), 0.0f, 1.0f) * o.op;
            if (o.eclat > 1e-3f) {                              // la lumière arrive dans le nom
                float h = tex.halo(float2(s.x / 1425.0f, s.y / 579.0f)) * o.op * .34f * o.eclat;
                c = c + (float3(.62f, .62f, 1.0f) - c) * h;
            }
            float3 coul = lait + (blanc - lait) * o.eclat;
            c = c + (coul - c) * a;
            couvert = a;
        }
    }

    if (o.ob > 1e-4f) {                                         // reflets : bokeh -> points nets
        const float ECH = 0.44f * 2532.0f / 623.0f;
        const float sx[4] = {163.f, 147.5f, 277.f, 261.5f};
        const float sy[4] = {43.f, 59.f, 43.f, 59.f};
        const float sr[4] = {8.5f, 4.f, 8.5f, 4.f};
        float3 coul = lait + (blanc - lait) * (1.0f - o.q);
        float plein = .30f + .70f*o.q*o.q;
        for (int i = 0; i < 4; i++) {
            float r = sr[i] * ECH;
            float R = r + (r*1.5f + 8.0f) * (1.0f - o.q);
            float dx = d.x - ((sx[i] + 20.0f)*ECH + 120.0f - 713.0f);
            float dy = d.y - ((sy[i] + 60.0f)*ECH + 120.0f - 296.0f);
            float rho = sqrt(dx*dx + dy*dy);
            if (rho > R * 1.3f + 4.0f) continue;
            float e = 1.2f + R*.22f*(1.0f - o.q);
            float disque = clamp((R - rho) / e + .5f, 0.0f, 1.0f);
            float y = (rho - R*.9f) / (R*.09f + 1.0f);
            float anneau = .14f * (1.0f - o.q) * exp(-y*y);
            float a = disque * clamp(plein + anneau, 0.0f, 1.0f) * o.ob;
            c = c + (coul - c) * a;
            couvert = couvert + (1.0f - couvert) * a;
        }
    }

    uint n = uint(o.temps * 6000.0f) + 1u;
    float g = (dm_hasard(uint(pix.x), uint(pix.y), n) - dm_hasard(uint(pix.x), uint(pix.y), n + 7919u)) * o.grain / 255.0f;
    return float3(clamp(c.x + g, 0.0f, 1.0f), clamp(c.y + g, 0.0f, 1.0f), clamp(c.z + g, 0.0f, 1.0f));
}

// Ce qui part à l'écran, en alpha prémultiplié. Pendant la sortie (S > 0) seule la nuit autour du mot
// devient transparente et découvre le jeu ; posé sur la nuit, le résultat est exactement dm_pixel.
// Avant la sortie : alpha 1, mêmes bits que dm_pixel.
template <typename Tex>
inline float4 dm_sortie(thread const Tex& tex, DemarrageImage o, float2 pix) {
    float couvert;
    float3 c = dm_pixel(tex, o, pix, couvert);
    float T = o.S * (1.0f - couvert);
    float a = 1.0f - T;
    return float4(clamp(c.x - (16.f/255.f) * T, 0.0f, a), clamp(c.y - (14.f/255.f) * T, 0.0f, a),
                  clamp(c.z - (34.f/255.f) * T, 0.0f, a), a);
}
#endif
