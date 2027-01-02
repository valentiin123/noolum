//! Settings read from a text file of the app (`key = value`, `#` comments), so
//! that a value can be changed on the device without a new build.

/// How the 3D image reaches the screen.
#[repr(u32)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    /// MetalFX temporal upscaling (falls back to MSAA if unsupported).
    Temporal = 0,
    /// MSAA, then bilinear upscaling.
    Msaa = 1,
    /// MSAA, then MetalFX spatial upscaling.
    Spatial = 2,
}

impl Mode {
    pub fn from_index(i: u32) -> Self {
        match i {
            0 => Self::Temporal,
            1 => Self::Msaa,
            _ => Self::Spatial,
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Temporal => "MetalFX temporel",
            Self::Msaa => "MSAA",
            Self::Spatial => "MSAA + MetalFX spatial",
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct Settings {
    /// 0, 1, 2: 0.5, 1, 1.5 million triangles.
    pub tier: u32,
    pub mode: Mode,
    /// Sober level of the village (`village = lean`).
    pub lean_village: bool,
    pub render_scale: f32,
    pub msaa_samples: u32,
    /// Lower the quality when the device heats up.
    pub adaptive: bool,
    pub fps: u32,
    pub idle_fps: u32,
    pub idle_after_s: f32,
    pub fov_degrees: f32,
    pub move_speed: f32,
    pub look_speed: f32,
    pub jitter_sign_x: f32,
    pub jitter_sign_y: f32,
    pub wind: f32,
    pub exposure: f32,
    /// Hour the day starts at (negative: the dusk) and minutes a day lasts (0
    /// stops the time).
    pub start_hour: f32,
    pub day_minutes: f32,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            tier: 1,
            mode: Mode::Temporal,
            lean_village: false,
            render_scale: 0.67,
            msaa_samples: 4,
            adaptive: true,
            fps: 60,
            idle_fps: 30,
            idle_after_s: 30.0,
            fov_degrees: 52.0,
            move_speed: 4.2,
            look_speed: 1.0,
            jitter_sign_x: 1.0,
            jitter_sign_y: 1.0,
            wind: 1.0,
            exposure: 1.15,
            start_hour: -1.0,
            day_minutes: 24.0,
        }
    }
}

impl Settings {
    /// Unknown keys and unreadable values are reported and ignored: a typo
    /// must never prevent the app from starting.
    pub fn parse(text: &str) -> (Self, Vec<String>) {
        let mut s = Self::default();
        let mut errors = Vec::new();
        for line in text.lines() {
            let line = line.split('#').next().unwrap_or("").trim();
            if line.is_empty() {
                continue;
            }
            let Some((key, value)) = line.split_once('=') else {
                errors.push(format!("ligne ignorée : {line}"));
                continue;
            };
            let (key, value) = (key.trim(), value.trim());
            let number = value.replace(',', ".").parse::<f32>().ok().filter(|v| v.is_finite());
            let ok = match (key, number) {
                ("mode", _) => match value {
                    "temporal" => {
                        s.mode = Mode::Temporal;
                        true
                    }
                    "msaa" => {
                        s.mode = Mode::Msaa;
                        true
                    }
                    "spatial" => {
                        s.mode = Mode::Spatial;
                        true
                    }
                    _ => false,
                },
                ("village", _) => {
                    s.lean_village = value == "lean";
                    s.lean_village || value == "full"
                }
                (_, None) => false,
                ("triangles", Some(v)) => {
                    s.tier = if v < 0.75 { 0 } else if v < 1.25 { 1 } else { 2 };
                    true
                }
                (_, Some(v)) => {
                    let target: Option<(&mut f32, f32, f32)> = match key {
                        "render_scale" => Some((&mut s.render_scale, 0.5, 1.0)),
                        "idle_after_s" => Some((&mut s.idle_after_s, 5.0, 3600.0)),
                        "fov" => Some((&mut s.fov_degrees, 30.0, 80.0)),
                        "move_speed" => Some((&mut s.move_speed, 0.5, 20.0)),
                        "look_speed" => Some((&mut s.look_speed, 0.2, 4.0)),
                        "jitter_sign_x" => Some((&mut s.jitter_sign_x, -1.0, 1.0)),
                        "jitter_sign_y" => Some((&mut s.jitter_sign_y, -1.0, 1.0)),
                        "wind" => Some((&mut s.wind, 0.0, 3.0)),
                        "exposure" => Some((&mut s.exposure, 0.3, 3.0)),
                        "start_hour" => Some((&mut s.start_hour, -1.0, 24.0)),
                        "day_minutes" => Some((&mut s.day_minutes, 0.0, 1440.0)),
                        _ => None,
                    };
                    if let Some((field, lo, hi)) = target {
                        *field = v.clamp(lo, hi);
                        true
                    } else {
                        match key {
                            "msaa_samples" => s.msaa_samples = if v < 3.0 { 2 } else { 4 },
                            "adaptive" => s.adaptive = v != 0.0,
                            "fps" => s.fps = (v as u32).clamp(30, 60),
                            "idle_fps" => s.idle_fps = (v as u32).clamp(10, 60),
                            _ => {}
                        }
                        matches!(key, "msaa_samples" | "adaptive" | "fps" | "idle_fps")
                    }
                }
            };
            if !ok {
                errors.push(format!("réglage ignoré : {line}"));
            }
        }
        (s, errors)
    }

    /// The file written on first launch.
    pub fn template() -> &'static str {
        "# Réglages de noolum, lus au lancement. Effacer ce fichier les remet par défaut.\n\
         triangles = 1        # palier : 0.5 sobre, 1 moyen, 1.5 riche (pas un compte réel)\n\
         mode = temporal      # temporal, msaa ou spatial\n\
         village = full       # full ou lean (sobre)\n\
         render_scale = 0.67  # résolution 3D, 0.5 à 1\n\
         msaa_samples = 4     # 2 ou 4 (modes msaa et spatial)\n\
         adaptive = 1         # passe à 30 i/s si le téléphone chauffe trop\n\
         fps = 60             # 30 à 60\n\
         idle_fps = 30        # cadence à l'arrêt prolongé\n\
         idle_after_s = 30\n\
         fov = 52             # champ vertical, degrés\n\
         move_speed = 4.2     # m/s\n\
         look_speed = 1\n\
         wind = 1             # 0 à 3\n\
         exposure = 1.15\n\
         jitter_sign_x = 1    # essai si l'image temporelle tremble : -1\n\
         jitter_sign_y = 1\n"
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_template_is_the_default() {
        let (s, e) = Settings::parse(Settings::template());
        assert_eq!(s, Settings::default());
        assert!(e.is_empty(), "{e:?}");
    }

    #[test]
    fn values_are_read_clamped_and_errors_reported() {
        let (s, e) = Settings::parse("triangles=1,5\nmode = msaa\nrender_scale=9\nfoo=1\nwind=abc\nnothing");
        assert_eq!((s.tier, s.mode, s.render_scale), (2, Mode::Msaa, 1.0));
        assert_eq!(e.len(), 3, "{e:?}");
    }
}
