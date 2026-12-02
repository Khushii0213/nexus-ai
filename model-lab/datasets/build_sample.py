"""Original robotics lab sentences, released under CC0-1.0."""

from pathlib import Path

subjects = [
    "The robot",
    "The rover",
    "The controller",
    "The simulator",
    "The test rig",
    "The mobile platform",
]
actions = [
    "records the wheel speed",
    "reads the encoder",
    "estimates its position",
    "checks the sensor offset",
    "follows the marked path",
    "stores a reference reading",
    "measures the turning angle",
    "samples the distance",
    "compares both measurements",
    "updates the local map",
    "logs the calibration error",
    "tracks the target",
    "reduces the motor speed",
    "waits for a stable reading",
    "counts the wheel rotations",
    "checks the battery voltage",
]
conditions = [
    "during calibration",
    "before each trial",
    "at the next waypoint",
    "after the wheels stop",
]
rows = [f"{s} {a} {c}." for s in subjects for a in actions for c in conditions]
Path(__file__).with_name("robotics.txt").write_text("\n".join(rows) + "\n")
