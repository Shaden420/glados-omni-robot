// GLaDOS robot base - 3-wheel omni chassis (hybrid ESP32-S3 version)
// Sized for N20 micro gearmotors + 48mm omni wheels, ~12-15 cm wide.
// Includes: Pi/ESP32 mount, power bank holder, camera tilt bracket.
//
// Parameters
wheel_base_radius = 75;    // mm, center to wheel contact (N20 + 48mm wheels)
wheel_width = 20;          // mm (48mm omni wheel width)
base_thickness = 6;        // mm
wall = 3;                  // mm
motor_dia = 12;            // mm N20 motor body
motor_len = 30;            // mm N20 motor length
powerbank_w = 70;          // mm power bank width
powerbank_l = 110;         // mm power bank length
powerbank_h = 18;          // mm power bank thickness
camera_tilt_deg = 18;      // camera tilt upward

$fn = 64;

// --- Main base plate (rounded triangle for 3 wheels) ---
module base_plate() {
  hull() {
    for (a = [0:120:360]) {
      translate([wheel_base_radius * cos(a), wheel_base_radius * sin(a), 0])
        cylinder(r = 18, h = base_thickness, center = true);
    }
    cylinder(r = 12, h = base_thickness, center = true);
  }
}

// --- Power bank holder (open-top tray) ---
module powerbank_holder() {
  translate([0, 0, base_thickness/2 + wall/2])
  difference() {
    cube([powerbank_w + 2*wall, powerbank_l + 2*wall, powerbank_h + wall], center = true);
    translate([0, 0, wall])
      cube([powerbank_w, powerbank_l, powerbank_h + 2], center = true);
  }
}

// --- Camera tilt bracket ---
module camera_tilt() {
  translate([0, -wheel_base_radius - 20, base_thickness/2 + 10])
  rotate([camera_tilt_deg, 0, 0])
  difference() {
    cube([32, 3, 28], center = true);
    // camera lens hole
    translate([0, 0, 4])
      cylinder(r = 6, h = 4, center = true);
    // mounting holes
    for (dx = [-11, 11])
      translate([dx, 0, -8])
        cylinder(r = 1.6, h = 4, center = true);
  }
}

// --- Assembly ---
difference() {
  base_plate();

  // Wheel cutouts so wheels don't hit the base
  for (a = [0:120:360]) {
    translate([wheel_base_radius * cos(a), wheel_base_radius * sin(a), 0])
      rotate(a + 90)
        cube([wheel_width + 8, 50, base_thickness + 2], center = true);
  }

  // Motor mount holes
  for (a = [0:120:360]) {
    translate([wheel_base_radius * cos(a) * 0.75, wheel_base_radius * sin(a) * 0.75, 0])
      rotate(a + 90)
        cylinder(r = motor_dia/2 + 1, h = base_thickness + 2, center = true);
  }

  // ESP32-S3 mounting holes (4x, 45mm square)
  for (dx = [-22.5, 22.5])
    for (dy = [-22.5, 22.5])
      translate([dx, dy, 0])
        cylinder(r = 1.6, h = base_thickness + 2, center = true);
}

// Add power bank holder
translate([0, 10, 0]) powerbank_holder();

// Add camera tilt bracket
camera_tilt();
