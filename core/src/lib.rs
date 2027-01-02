//! Pure game logic, free of any engine or GPU dependency.

pub mod accessories;
mod accessories_data;
pub mod character;
pub mod contact;
pub mod daytime;
mod gait;
pub mod pompli;
pub mod reactions;
pub mod villagers;
pub mod game;
pub mod math;
pub mod pack;
pub mod planner;
pub mod player;
pub mod residents;
pub mod routines;
pub mod settings;
pub mod sound;
pub mod swim;
pub mod touch;
pub mod trial;
pub mod village;
pub mod water;
pub mod wildlife;
pub mod world;

/// FSRS-4.5 forgetting curve constants.
const DECAY: f64 = -0.5;
const FACTOR: f64 = 19.0 / 81.0;

/// Recall probability after `elapsed_days` for a memory of `stability_days`
/// (the delay at which recall drops to 90 %). Invalid input yields 0.
pub fn retrievability(elapsed_days: f64, stability_days: f64) -> f64 {
    if !elapsed_days.is_finite() || !stability_days.is_finite() || stability_days <= 0.0 {
        return 0.0;
    }
    (1.0 + FACTOR * elapsed_days.max(0.0) / stability_days).powf(DECAY)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn full_recall_at_review_time() {
        assert_eq!(retrievability(0.0, 3.0), 1.0);
    }

    #[test]
    fn ninety_percent_at_stability() {
        assert!((retrievability(3.0, 3.0) - 0.9).abs() < 1e-12);
    }

    #[test]
    fn decreases_with_time() {
        assert!(retrievability(10.0, 3.0) < retrievability(5.0, 3.0));
    }

    #[test]
    fn invalid_input_is_dark() {
        assert_eq!(retrievability(1.0, 0.0), 0.0);
        assert_eq!(retrievability(f64::NAN, 1.0), 0.0);
    }
}
