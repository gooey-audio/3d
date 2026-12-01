//! Silicone pour frames (`"method": "silicone"`): a bottomless frame round a
//! printed master, split into two bolted halves when it is too wide for the bed.

use castkit_core::api::{self, Request, Response, Spec};
use castkit_core::mould::{Axis, rod};
use castkit_core::{Material, Mesh, Solid, check};

fn build(master: &Solid, extra: &str) -> Result<Response, api::Error> {
    let spec: Spec = serde_json::from_str(&format!(
        r#"{{ "castkit": 1, "part": "master.stl", "method": "silicone", "material": "pla"{extra} }}"#
    ))
    .unwrap();
    api::build(&Request {
        spec,
        part: master.to_mesh(),
        cast: None,
    })
}

fn solid(res: &Response, name: &str) -> Solid {
    let p = res.parts.iter().find(|p| p.name == name).unwrap();
    api::import("built", &Mesh::from_stl(&p.stl).unwrap()).unwrap()
}

fn size(s: &Solid) -> [f64; 3] {
    let (lo, hi) = s.bounds();
    [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]]
}

#[test]
fn a_small_master_gets_a_one_piece_frame() {
    // Ø60 x 20 puck: cavity radius 38, filled to 28 mm.
    let puck = Solid::cylinder(20.0, 30.0, 30.0, 128);
    let res = build(&puck, "").unwrap();
    assert!(res.report.ok, "{:#?}", res.report.parts);
    assert_eq!(res.parts.len(), 1);
    assert_eq!(res.parts[0].name, "frame");
    let s = res.report.silicone.as_ref().unwrap();
    assert!(!s.split && !s.turned_90 && res.report.bolts.is_none());
    assert_eq!(s.height_mm, 30.0); // 20 + 8 cover + 2 freeboard
    assert_eq!(res.report.pour.fill_height_mm, 28.0);
    let pi = std::f64::consts::PI;
    let want = (pi * 38.0 * 38.0 * 28.0 - pi * 30.0 * 30.0 * 20.0) / 1000.0;
    assert!(
        (s.silicone_cm3 - want).abs() < 0.01 * want,
        "{} vs {want}",
        s.silicone_cm3
    );
    assert_eq!(s.sealed_cm3, 0.0);
    assert_eq!(s.silicone_cm3, res.report.pour.cast_volume_cm3);
    // 60 + 2 x (8 gap + 3.2 wall + 6 foot), standing on the foot.
    let f = size(&solid(&res, "frame"));
    assert!(
        (f[0] - 94.4).abs() < 0.2 && (f[1] - 94.4).abs() < 0.2 && f[2] == 30.0,
        "{f:?}"
    );
    assert_eq!(res.report.parts[0].genus, 1);
}

#[test]
fn a_wide_master_gets_two_identical_bolted_halves() {
    let slab = Solid::cuboid(-120.0, 120.0, -50.0, 50.0, 0.0, 20.0);
    let res = build(&slab, "").unwrap();
    assert!(res.report.ok, "{:#?}", res.report.parts);
    let names: Vec<&str> = res.parts.iter().map(|p| p.name.as_str()).collect();
    assert_eq!(names, ["frame-a", "frame-b"]);
    let s = res.report.silicone.as_ref().unwrap();
    assert!(s.split && s.identical_halves && !s.turned_90);
    assert_eq!(s.assembled_mm, [274.4, 134.4]);
    let b = res.report.bolts.as_ref().unwrap();
    assert_eq!((b.seam, b.clearance_mm, b.seam_z_mm.clone()), (2, 4.5, vec![15.0]));
    // Wall face at 50 + 8 + 3.2, bolt half an ear (12 mm) further out.
    assert!((b.seam_y_mm - 67.2).abs() < 1e-6, "{}", b.seam_y_mm);

    let (a, bb) = (solid(&res, "frame-a"), solid(&res, "frame-b"));
    for (half, rep) in [&a, &bb].iter().zip(&res.report.parts) {
        let f = size(half);
        // Half the frame plus the ridge; the ears add to y.
        assert!(f[0] < 139.0 && f[0] > 137.0 && (f[1] - 146.4).abs() < 0.2, "{f:?}");
        assert_eq!(rep.genus, 2, "two bolt holes"); // an open U has none of its own
        assert!(!rep.release.locked);
        assert!(rep.printability.ok, "{:?}", rep.printability.fails);
    }
    // Both are written in the same print pose, so identical halves coincide.
    let diff = a.difference(&bb).volume() + bb.difference(&a).volume();
    assert!(diff < 1e-3 * a.volume(), "{diff}");
    // Put back round the master (b turned 180°) they meet without overlapping.
    // The outer face of the foot goes back to x = -137.2, the seam face to x = 0.
    let (lo, _) = a.bounds();
    let a_placed = a.translate([-137.2 - lo[0], 0.0, 0.0]);
    let b_placed = a_placed.rotate([0.0, 0.0, 180.0]);
    assert!(a_placed.intersection(&b_placed).volume() < 1e-3);
    assert!(a_placed.union(&b_placed).intersection(&slab).volume() < 1e-6);
    // The seam faces touch: the ridge reaches 1.2 mm past them, and closing up by
    // 0.05 mm overlaps both faces (2 x 15.2 mm x 30 mm, less the keys and bolts).
    assert!((a_placed.bounds().1[0] - 1.2).abs() < 1e-3);
    let squeeze = a_placed.translate([0.05, 0.0, 0.0]).intersection(&b_placed).volume();
    assert!(squeeze > 30.0 && squeeze < 0.05 * 2.0 * 15.2 * 30.0, "{squeeze}");
    // Each ridge sits in its groove with clearance: sliding along the seam jams within 1 mm.
    assert!(a_placed.translate([0.0, 1.0, 0.0]).intersection(&b_placed).volume() > 1.0);
}

#[test]
fn the_seam_crosses_the_long_side() {
    let slab = Solid::cuboid(-50.0, 50.0, -120.0, 120.0, 0.0, 20.0);
    let res = build(&slab, "").unwrap();
    assert!(res.report.ok, "{:#?}", res.report.parts);
    let s = res.report.silicone.as_ref().unwrap();
    assert!(s.split && s.turned_90);
    assert_eq!(s.assembled_mm, [274.4, 134.4]);
}

#[test]
fn an_uneven_master_gets_two_different_halves() {
    // A wedge in plan: wide at -x, narrow at +x.
    let wedge = Solid::hull_points(&[
        [-120.0, -60.0, 0.0],
        [-120.0, 60.0, 0.0],
        [120.0, -15.0, 0.0],
        [120.0, 15.0, 0.0],
        [-120.0, -60.0, 20.0],
        [-120.0, 60.0, 20.0],
        [120.0, -15.0, 20.0],
        [120.0, 15.0, 20.0],
    ]);
    let res = build(&wedge, "").unwrap();
    assert!(res.report.ok, "{:#?}", res.report.parts);
    let s = res.report.silicone.as_ref().unwrap();
    assert!(s.split && !s.identical_halves);
}

#[test]
fn air_sealed_under_the_master_is_not_silicone() {
    // A 30 x 30 x 10 pocket in the underside, closed by the sheet.
    let block = Solid::cuboid(-40.0, 40.0, -40.0, 40.0, 0.0, 20.0);
    let hollow = block.difference(&Solid::cuboid(-15.0, 15.0, -15.0, 15.0, -1.0, 10.0));
    let (full, open) = (build(&block, "").unwrap(), build(&hollow, "").unwrap());
    let (f, o) = (full.report.silicone.unwrap(), open.report.silicone.unwrap());
    assert!((o.sealed_cm3 - 9.0).abs() < 1e-3, "{}", o.sealed_cm3);
    assert!((o.silicone_cm3 - f.silicone_cm3).abs() < 1e-3);
    // A vent through the roof lets the silicone in.
    let vented = hollow.difference(&rod(Axis::Z, [0.0, 0.0, 5.0], 20.0, 6.0, 32));
    let v = build(&vented, "").unwrap().report.silicone.unwrap();
    assert_eq!(v.sealed_cm3, 0.0);
    assert!(v.silicone_cm3 > f.silicone_cm3 + 9.0);
}

#[test]
fn spec_overrides_and_rejections() {
    let slab = Solid::cuboid(-120.0, 120.0, -50.0, 50.0, 0.0, 20.0);
    let res = build(
        &slab,
        r#", "bolts": "M5", "k": { "gap": 10, "cover": 5, "wall": 4, "foot": 0 }"#,
    )
    .unwrap();
    assert!(res.report.ok, "{:#?}", res.report.parts);
    let s = res.report.silicone.as_ref().unwrap();
    assert_eq!((s.gap_mm, s.cover_mm, s.wall_mm, s.foot_mm), (10.0, 5.0, 4.0, 0.0));
    assert_eq!(s.height_mm, 27.0);
    assert_eq!(s.inner_mm, [260.0, 120.0]);
    assert_eq!(s.assembled_mm, [268.0, 128.0]);
    assert_eq!(res.report.bolts.as_ref().unwrap().clearance_mm, 5.5);
    assert_eq!(res.report.k.wall, 4.0);

    // A bigger bed takes it in one piece.
    let one = build(&slab, r#", "bed": 300"#).unwrap();
    assert_eq!(one.parts.len(), 1);

    for bad in [
        r#", "nut_trap": true"#,
        r#", "z_part": 10"#,
        r#", "k": { "gap": 0.5 }"#,
        r#", "k": { "ear": 6 }"#,
    ] {
        assert!(build(&slab, bad).is_err(), "{bad}");
    }
}

#[test]
fn an_open_frame_standing_on_its_underside_is_flat_bottom_down() {
    // The checker's footprint is the part's shadow, not its bounding rectangle.
    let ring = Solid::cuboid(-60.0, 60.0, -60.0, 60.0, 0.0, 20.0)
        .difference(&Solid::cuboid(-57.0, 57.0, -57.0, 57.0, -1.0, 21.0));
    let rep = check(&ring.to_mesh(), Material::Pla, 256.0);
    assert!(rep.ok, "{:?}", rep.fails);
    // A table still fails: four small feet under a wide top.
    let mut table = Solid::cuboid(-60.0, 60.0, -60.0, 60.0, 18.0, 20.0);
    for (x, y) in [(-55.0, -55.0), (55.0, -55.0), (-55.0, 55.0), (55.0, 55.0)] {
        table = table.union(&Solid::cuboid(x - 4.0, x + 4.0, y - 4.0, y + 4.0, 0.0, 18.5));
    }
    let rep = check(&table.to_mesh(), Material::Pla, 256.0);
    assert!(rep.fails.iter().any(|f| f.contains("footprint")), "{:?}", rep.fails);
}
