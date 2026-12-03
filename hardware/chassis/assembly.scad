// Full chassis assembly preview (hybrid ESP32-S3 build)
// 3-wheel kiwi base, N20 motors + 48mm omni wheels, power bank, camera tilt.

include <base.scad>
include <wheel_mount.scad>

// Base plate with power bank holder + camera bracket
color("gray") base();

// Three wheel mounts at 120° (flat edge forward, single wheel at back)
// Wheels at 90° (front-left), 210° (front-right), 330° (back) for flat-front orientation
for (a = [90:120:330]) {
  color("silver")
  translate([78 * cos(a), 78 * sin(a), 6])
    rotate(a + 90)
      wheel_mount();
}

// ESP32-S3 board on top
color("black") translate([0, 0, 16])
  cube([45, 45, 8], center = true);

// Power bank in holder
color("dimgray") translate([0, 10, 16])
  cube([70, 110, 18], center = true);

// Camera at front, tilted up
color("black") translate([0, -95, 22])
  rotate([18, 0, 0])
    cube([32, 4, 28], center = true);
