// Wheel mount for N20 micro gearmotor + 48mm omni wheel
// Sized for the hybrid ESP32-S3 build.

wheel_dia = 48;       // mm omni wheel diameter
wheel_width = 20;     // mm
motor_dia = 12;       // mm N20 motor body
motor_len = 30;       // mm N20 motor length (excluding shaft)
shaft_len = 10;       // mm
mount_thick = 5;      // mm
wall = 3;             // mm

$fn = 64;

module wheel_mount() {
  difference() {
    // Mount plate: U-shaped bracket around the motor
    translate([0, 0, mount_thick/2])
      cube([wheel_dia + 20, motor_dia + 2*wall + 10, mount_thick], center = true);

    // Motor body slot (open toward the wheel side)
    translate([wheel_dia/2 + 2, 0, 0])
      rotate([0, 90, 0])
        cylinder(r = motor_dia/2 + 0.3, h = motor_len + 10, center = true);

    // Shaft hole
    translate([wheel_dia/2 + motor_len/2 + shaft_len/2, 0, mount_thick/2])
      rotate([0, 90, 0])
        cylinder(r = 1.6, h = shaft_len + 6, center = true);

    // Base mounting holes (2x M3)
    for (dy = [-8, 8])
      translate([-wheel_dia/2, dy, mount_thick/2])
        cylinder(r = 1.6, h = mount_thick + 2, center = true);
  }

  // Motor clamp strap
  translate([wheel_dia/2 - 2, -motor_dia/2 - wall, mount_thick + 1])
    cube([motor_len + 4, wall, 3]);
}

wheel_mount();
