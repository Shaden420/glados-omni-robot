// Full chassis assembly preview
// Place three wheel mounts at 120° on the base

include <base.scad>
include <wheel_mount.scad>

// Base
color("gray") base();

// Three wheel mounts at 120°
for (a = [0:120:360]) {
  color("silver")
  translate([160*cos(a), 160*sin(a), 8])
    rotate(a + 90)
      wheel_mount();
}

// Pi on top
color("black") translate([0, 0, 16])
  cylinder(r = 45, h = 20);

// Camera front
color("black") translate([0, -175, 10])
  cylinder(r = 8, h = 12);
