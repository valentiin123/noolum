//! Poses and the cast, on a small library written here in the cooked format.
//! One test only: the allocation counter is global.

use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

use lueur_core::character::{Anim, Animator, Cast, HeroState, Library};

struct Counting;
static ALLOCATIONS: AtomicUsize = AtomicUsize::new(0);

// Only the test's own thread: the harness allocates on its thread at any time.
thread_local!(static COUNTED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) });

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        if COUNTED.get() {
            ALLOCATIONS.fetch_add(1, Ordering::Relaxed);
        }
        unsafe { System.alloc(l) }
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        unsafe { System.dealloc(p, l) }
    }
}

#[global_allocator]
static GLOBAL: Counting = Counting;

fn name(out: &mut Vec<u8>, text: &str, size: usize) {
    let at = out.len();
    out.extend_from_slice(text.as_bytes());
    out.resize(at + size, 0);
}

fn words(out: &mut Vec<u8>, v: &[u32]) {
    v.iter().for_each(|w| out.extend_from_slice(&w.to_le_bytes()));
}

fn floats(out: &mut Vec<u8>, v: &[f32]) {
    v.iter().for_each(|w| out.extend_from_slice(&w.to_le_bytes()));
}

/// Two bones: root at the feet, head 1 m up. In "walk" the head turns a
/// quarter turn about Z; in "jump" the root rises.
fn model(out: &mut Vec<u8>, id: &str, role: u32, clips: &[&str], lods: u32) {
    name(out, id, 16);
    words(out, &[role]);
    floats(out, &[1.0, 1.0, 2.0, /* box */ 0.0, 0.0, 0.0, 1.0, 1.0, 1.0]);
    words(out, &[2]);
    for (bone, parent, y) in [("root", -1i32, 0.0), ("head", 0, 1.0)] {
        name(out, bone, 32);
        words(out, &[parent as u32]);
        floats(out, &[0.0, y, 0.0, 0.0, y, 0.0]);
    }
    words(out, &[clips.len() as u32]);
    for &clip in clips {
        name(out, clip, 16);
        words(out, &[31, u32::from(clip == "jump")]);
        floats(out, &[1.0]);
        if clip == "jump" {
            words(out, &[0]);
        }
        for _ in 0..31 {
            let head = if clip == "walk" { [0i16, 0, 23170, 23170] } else { [0, 0, 0, 32767] };
            for v in [[0i16, 0, 0, 32767], head].concat() {
                out.extend_from_slice(&v.to_le_bytes());
            }
        }
        if clip == "jump" {
            (0..31).for_each(|_| floats(out, &[0.0, 5.0, 0.0]));
        }
    }
    words(out, &[lods]);
    for level in 0..lods {
        words(out, &[1, 0, 0, 3 * (level + 1), u32::MAX, 0]);
        floats(out, &[1.0]);
    }
}

fn library() -> Vec<u8> {
    let mut out = b"NCHR".to_vec();
    let mut body = Vec::new();
    model(&mut body, "hero", 0, &["idle", "walk", "run", "jump"], 2);
    model(&mut body, "pli", 1, &["idle", "walk", "work", "tend"], 2);
    model(&mut body, "cat", 2, &["idle", "sit"], 1);
    model(&mut body, "rabbit", 2, &["idle", "walk", "run", "peck"], 2);
    words(&mut out, &[1, 4, 0, 24 + body.len() as u32, 64]);
    out.extend(body);
    out.extend([0; 64]);
    out
}

fn apply(m: &[f32], p: [f32; 3]) -> [f32; 3] {
    std::array::from_fn(|r| m[r * 4] * p[0] + m[r * 4 + 1] * p[1] + m[r * 4 + 2] * p[2] + m[r * 4 + 3])
}

fn close(a: [f32; 3], b: [f32; 3]) -> bool {
    (0..3).all(|i| (a[i] - b[i]).abs() < 1e-3)
}

/// Sees everything: no side plane ever rejects.
const ALL: [f32; 16] = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0];

#[test]
fn poses_fades_routines_and_no_allocation() {
    let data = library();
    for cut in [3, 30, 200, data.len() - 70] {
        assert!(Library::parse(&data[..cut]).is_none(), "truncated at {cut}");
    }
    let lib = Arc::new(Library::parse(&data).expect("library"));
    let hero = &lib.models[0];

    // Bind pose, placed and turned: a point at +Z of the head goes to +X.
    let mut out = [0.0; 24];
    let mut a = Animator::new(Anim::Idle);
    a.pose(hero, [10.0, 0.0, 0.0], std::f32::consts::FRAC_PI_2, 2.0, &mut out);
    assert!(close(apply(&out[12..], [0.0, 1.0, 0.5]), [11.0, 2.0, 0.0]), "{out:?}");

    // Half way through a fade, the head is turned an eighth of a turn.
    let rate = [1.0; 8];
    a.advance(hero, Anim::Walk, 0.075, &rate);
    assert!((a.weight(Anim::Walk) - 0.5).abs() < 1e-3 && (a.weight(Anim::Idle) - 0.5).abs() < 1e-3);
    a.pose(hero, [0.0; 3], 0.0, 1.0, &mut out);
    let s = std::f32::consts::FRAC_1_SQRT_2 * 0.5;
    assert!(close(apply(&out[12..], [0.0, 1.5, 0.0]), [-s, 1.0 + s, 0.0]), "{out:?}");

    // The jump clip does not move the root: the game does.
    a.advance(hero, Anim::Jump, 1.0, &rate);
    a.pose(hero, [0.0; 3], 0.0, 1.0, &mut out);
    assert!(close(apply(&out[..12], [0.0; 3]), [0.0; 3]), "{out:?}");

    // The cast (hero, cat, then pli, in the routines' order): the inhabitant follows its routine, whatever the hero does.
    let mut cast = Cast::new(lib.clone(), Some([0.0, 0.0]));
    let mut alone = Cast::new(lib.clone(), Some([0.0, 0.0]));
    let mut state = HeroState { at: [-20.0, 0.0, 0.0], view_yaw: 0.0, airborne: false, ground: 0.0 };
    let far = state;
    let flat = |_: f32, _: f32| 0.0;
    let eye = [-20.0, 1.0, 10.0];
    let pli = |c: &Cast| c.positions().find(|p| p.0 == "pli").map(|p| (p.1, p.2)).unwrap();
    cast.update(1.0 / 60.0, &state, eye, &ALL, &flat, &flat);
    alone.update(1.0 / 60.0, &far, eye, &ALL, &flat, &flat);
    COUNTED.set(true);
    let before = ALLOCATIONS.load(Ordering::Relaxed);
    let (mut walked, mut worked) = (0.0f32, 0.0f32);
    for _ in 0..7200 {
        // The hero stands right next to it.
        let ((at, _), was) = (pli(&cast), pli(&cast).0);
        state.at = [at[0] + 0.5, 0.0, at[2]];
        cast.update(1.0 / 60.0, &state, eye, &ALL, &flat, &flat);
        alone.update(1.0 / 60.0, &far, eye, &ALL, &flat, &flat);
        assert_eq!(pli(&cast), pli(&alone), "the hero changes nothing");
        let step = (pli(&cast).0[0] - was[0]).hypot(pli(&cast).0[2] - was[2]);
        assert!(step <= 1.0 / 60.0 + 1e-4, "jumped {step}");
        walked = walked.max(cast.animator(2).weight(Anim::Walk));
        worked = worked.max(cast.animator(2).weight(Anim::Work));
    }
    assert_eq!(ALLOCATIONS.load(Ordering::Relaxed), before, "allocation during a frame");
    assert_eq!((walked, worked), (1.0, 1.0));
    let at = pli(&cast).0;
    let (x, z) = cast.push(at[0] + 0.1, 0.0, at[2]);
    assert!((x - at[0]).hypot(z - at[2]) > 0.39, "pushed aside");
    assert_eq!(cast.push(at[0] + 2.0, 0.0, at[2]), (at[0] + 2.0, at[2]));

    // Each character keeps its own level: full near the eye, light far away.
    let second = |c: &Cast| c.draws.iter().filter(|d| d.palette == 4).map(|d| d.index_count).collect::<Vec<_>>();
    (0..30).for_each(|_| cast.update(1.0 / 60.0, &state, at, &ALL, &flat, &flat));
    assert_eq!(second(&cast), [3]);
    (0..30).for_each(|_| cast.update(1.0 / 60.0, &state, [at[0] + 40.0, 0.0, at[2]], &ALL, &flat, &flat));
    assert_eq!(second(&cast), [6]);

    // Running, then a jump.
    for i in 0..60 {
        state.at[0] = i as f32 * 0.07;
        cast.update(1.0 / 60.0, &state, eye, &ALL, &flat, &flat);
    }
    assert_eq!(cast.animator(0).weight(Anim::Run), 1.0);
    state.airborne = true;
    (0..20).for_each(|_| cast.update(1.0 / 60.0, &state, eye, &ALL, &flat, &flat));
    assert_eq!(cast.animator(0).weight(Anim::Jump), 1.0);

    // Near the camera the full model, far the light one, both while handing over:
    // the share follows the distance alone, at once and without time.
    let lod = |c: &Cast| c.draws.iter().filter(|d| d.palette == 0).map(|d| (d.index_count, d.fade)).collect::<Vec<_>>();
    assert_eq!(lod(&cast), [(6, 1.0)]);
    let middle = [state.at[0], state.at[1], state.at[2] + 3.2];
    cast.update(1.0 / 60.0, &state, middle, &ALL, &flat, &flat);
    let both = lod(&cast);
    assert!(both.len() == 2 && both[0].1 == -both[1].1, "{both:?}");
    cast.update(1.0 / 60.0, &state, state.at, &ALL, &flat, &flat);
    assert_eq!(lod(&cast), [(3, 1.0)]);

    // Behind the eye: nothing posed, nothing drawn.
    let mut away = ALL;
    away[12] = -1000.0;
    away[15] = 1.0;
    cast.update(1.0 / 60.0, &state, eye, &away, &flat, &flat);
    assert!(cast.draws.is_empty() && cast.blobs.is_empty());

    // The wild rabbits of the wood stand there from the start; far from the
    // eye they dissolve, then nothing of them is drawn.
    let rabbits: Vec<_> = cast.positions().filter(|p| p.0 == "rabbit").map(|p| p.1).collect();
    assert_eq!(rabbits.len(), 5);
    let [x, y, z] = rabbits[0];
    // Actors: hero, cat, pli, then the rabbits, two bones each.
    let first = |c: &Cast| c.draws.iter().filter(|d| d.palette == 6).map(|d| d.fade).collect::<Vec<_>>();
    cast.update(0.0, &state, [x + 20.0, y, z], &ALL, &flat, &flat);
    assert_eq!(first(&cast), [1.0]);
    cast.update(0.0, &state, [x + 41.0, y, z], &ALL, &flat, &flat);
    assert!(matches!(first(&cast)[..], [f] if f > 0.2 && f < 0.8), "{:?}", first(&cast));
    cast.update(0.0, &state, [x + 200.0, y, z], &ALL, &flat, &flat);
    assert!(first(&cast).is_empty());
}
