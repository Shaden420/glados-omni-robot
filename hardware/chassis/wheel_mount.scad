// Wheel mount for 3-wheel omni base
// Holds motor + omni wheel, mounts to base plate

wheel_dia = 80;        // mm omni wheel diameter
wheel_width = 30;      // mm
motor_dia = 36;        // mm
motor_len = 50;        // mm
mount_thick = 8;       // mm
wall = 3;              // mm

$fn = 64;

module wheel_mount() {
  difference() {
    // Mount plate
    translate([0, 0, mount_thick/2])
      cube([wheel_dia + 40, wheel_dia + 40, mount_thick], center = true);

    // Motor hole
    translate([wheel_dia/2 + 10, 0, 0])
      rotate([0, 90, 0])
        cylinder(r = motor_dia/2 + 1, h = wheel_dia + 40 + 4);

    // Wheel shaft hole
    translate([wheel_dia/2 + 10, 0, mount_thick/2])
      cylinder(r = 3, h = mount_thick + 4);
  }

  // Motor clamp
  translate([wheel_dia/2 + 10, -motor_dia/2 - 2, mount_thick + 2])
    cube([motor_len + 10, motor_dia + 4, 6]);
}

wheel_mount();
