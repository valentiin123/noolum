use lueur_core::pompli::{Input, Pompli, Reaction};
use lueur_core::reactions::{Director, Situation};

const DT: f32 = 1.0 / 60.0;

fn input() -> Input {
    Input { at: [0.0, 5.0, 0.0], view_yaw: 0.0, airborne: false, swim: 0.0, ground: 5.0, pushing: false, indoor: 0.0, bump: false, resident: None, room: [0.0, 0.0, 1.0] }
}

fn run(p: &mut Pompli, i: Input, seconds: f32) {
    for _ in 0..(seconds / DT).ceil() as u32 {
        p.update(DT, &i, [0.0, 6.0, -3.0], 24_000);
    }
}

fn fresh() -> Pompli {
    let mut p = Pompli::default();
    run(&mut p, input(), 0.5);
    p
}

/// Every reaction started by a director within `seconds`.
fn wait(d: &mut Director, seconds: f32, playing: Option<u8>) -> Option<Reaction> {
    (0..(seconds / DT).ceil() as u32).find_map(|_| d.step(DT, false, playing)).map(|r| r.reaction)
}

#[test]
fn standing_still_causes_nothing_until_the_long_doze() {
    let mut p = fresh();
    for _ in 0..(44.0 / DT) as u32 {
        p.update(DT, &input(), [0.0, 6.0, -3.0], 24_000);
        assert_eq!(p.reaction(), None);
    }
    run(&mut p, input(), 2.0);
    assert_eq!(p.reaction(), Some(Reaction::Sleep));
}

#[test]
fn moving_wakes_him_with_a_start() {
    let mut p = fresh();
    run(&mut p, input(), 46.0);
    let mut i = input();
    i.pushing = true;
    run(&mut p, i, DT);
    assert_eq!(p.reaction(), Some(Reaction::Surprise));
}

#[test]
fn each_place_has_its_reaction_once() {
    let cases: [(fn(&mut Input), Reaction); 4] = [
        (|i| i.at[1] = -0.3, Reaction::Laugh),
        (|i| i.indoor = 1.0, Reaction::Curious),
        (|i| i.resident = Some(3), Reaction::Shy),
        (|i| i.bump = true, Reaction::Sad),
    ];
    for (change, want) in cases {
        let mut p = fresh();
        let mut i = input();
        change(&mut i);
        run(&mut p, i, DT);
        i.bump = false;
        run(&mut p, i, 0.6);
        assert_eq!(p.reaction(), Some(want));
        // Staying there does not start it again.
        run(&mut p, i, 5.0);
        assert_eq!(p.reaction(), None, "{want:?}");
    }
}

#[test]
fn a_fall_and_a_high_jump_are_told_apart() {
    for (top, end, want) in [(6.1, 5.0, Some(Reaction::Joy)), (5.5, 5.0, None), (5.0, 3.5, Some(Reaction::Surprise)), (5.0, 2.0, Some(Reaction::Fear))] {
        let mut p = fresh();
        let mut i = input();
        i.airborne = true;
        i.at[1] = top;
        run(&mut p, i, 0.3);
        (i.airborne, i.at[1]) = (false, end);
        // A landing below the water line is no business of this test.
        run(&mut p, i, 0.3);
        assert_eq!(p.reaction(), want, "{top} -> {end}");
    }
}

#[test]
fn pushing_a_wall_strains_until_he_stops() {
    let mut p = fresh();
    let mut i = input();
    i.pushing = true;
    run(&mut p, i, 0.5);
    assert_eq!(p.reaction(), Some(Reaction::Effort));
    run(&mut p, input(), DT);
    assert_eq!(p.reaction(), None);
}

#[test]
fn a_high_jump_noticed_on_the_run_keeps_the_feet_walking() {
    let (mut a, mut b) = (fresh(), fresh());
    let mut i = input();
    for frame in 0..120 {
        i.at[2] += 4.2 * DT;
        if frame == 60 {
            a.notice(Situation::HighJump);
        }
        for p in [&mut a, &mut b] {
            p.update(DT, &i, [0.0, 6.0, i.at[2] - 3.0], 24_000);
        }
        if frame == 90 {
            assert_eq!(a.reaction(), Some(Reaction::Joy));
            assert_eq!(a.uniform.feet, b.uniform.feet);
            assert_eq!(a.uniform.body, b.uniform.body);
            assert_ne!(a.uniform.mouth, b.uniform.mouth);
        }
    }
}

#[test]
fn priority_interrupts_and_the_rest_waits_or_is_dropped() {
    let mut d = Director::default();
    d.notice(Situation::Door);
    d.notice(Situation::HardFall);
    d.notice(Situation::HighJump);
    assert_eq!(wait(&mut d, 1.0, Some(5)), Some(Reaction::Fear));
    // A lower one waits for the end, then is forgotten.
    d.notice(Situation::Door);
    assert_eq!(wait(&mut d, 3.0, Some(9)), None);
    assert_eq!(wait(&mut d, 1.0, None), None);
}

#[test]
fn nothing_repeats_before_its_cooldown() {
    let mut d = Director::default();
    d.notice(Situation::HighJump);
    assert_eq!(wait(&mut d, 0.2, None), Some(Reaction::Joy));
    d.notice(Situation::HighJump);
    assert_eq!(wait(&mut d, 1.0, None), None);
    wait(&mut d, 20.0, None);
    d.notice(Situation::HighJump);
    assert_eq!(wait(&mut d, 0.2, None), Some(Reaction::Joy));
    // One inhabitant after another, not at once; the same one much later.
    d.notice(Situation::Resident(1));
    assert_eq!(wait(&mut d, 1.0, None), Some(Reaction::Shy));
    d.notice(Situation::Resident(2));
    assert_eq!(wait(&mut d, 1.0, None), None);
    wait(&mut d, 12.0, None);
    d.notice(Situation::Resident(1));
    assert_eq!(wait(&mut d, 1.0, None), None);
    d.notice(Situation::Resident(2));
    assert_eq!(wait(&mut d, 1.0, None), Some(Reaction::Shy));
    d.notice(Situation::Night);
    assert_eq!(wait(&mut d, 1.5, None), Some(Reaction::Curious));
}
