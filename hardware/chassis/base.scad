// GLaDOS robot base - 3-wheel omni chassis
// Parameters
wheel_base_radius = 150;   // mm, center to wheel contact
wheel_width = 40;          // mm
base_thickness = 8;        // mm
pi_diameter = 90;          // mm Pi footprint
wall = 3;                  // mm wall thickness
motor_dia = 36;            // mm motor body
motor_len = 45;            // mm motor length

$fn = 64;

// Main base plate
difference() {
  cylinder(r = wheel_base_radius + wheel_width + 10, h = base_thickness);

  // Mount holes for Pi (4 corners, ~56mm square on Pi 5)
  for (a = [0:90:270]) {
    translate([28*cos(a), 28*sin(a), 0])
      cylinder(r = 2.2, h = base_thickness + 2);
  }

  // Camera mount hole
  translate([0, -wheel_base_radius - 15, 0])
    cylinder(r = 6, h = base_thickness + 2);
}

// Wheel cutouts so wheels don't hit the base
for (a = [0:120:360]) {
  translate([wheel_base_radius*cos(a), wheel_base_radius*sin(a), 0])
    rotate(a + 90)
      cube([wheel_width + 10, 80, base_thickness], center = true);
}
