# Martian Greenhouse Control System
## Project Overview
Designed and tested an autonomous environmental control system for a simulated Martian greenhouse in a group of 3 other engineers. The system regulates temperature, lighting, CO₂ concentration, and soil moisture to support lettuce crops during a 30-sol Martian mission. The controller was developed to address failures in an earlier greenhouse design, including inadequate environmental regulation and unreliable CO₂ sensor measurements.

## Objectives
- Maintain temperature within specified day and night ranges.
- Regulate CO₂ concentration between 800 and 1,000 ppm.
- Maintain soil moisture within acceptable operating limits.
- Detect and compensate for CO₂ sensor faults.
- Survive dust storms reducing sunlight by up to 97%.
- Remain below a 600 kg launch-mass constraint.
- Maintain crop survival throughout a 30-sol simulation.

## System Architecture
The system contains four independently controlled actuators. The heater actuator regulates greenhouse temperature through proportional-integral control. The LED actuator maintains PAR through proportional control. The CO₂ actuator is a one-way valve that regulates CO₂ based on two sensors, _____ for faults. The irrigation pump regulates soil moisture using threshold-based control.

## Results
| **Metric** | **Result** |
|:--------:|:--------:|
| Mission duration | 30 sols |
| Crop survival | Full mission |
| Launch mass | 561 kg |
| Launch-mass limit | 600 kg |
| Battery capacity | 20.9 kWh |
| Heater capacity | 2,000 W |
| Test seeds | 7, 42, 1234 |
| Final acceptance testing | Passed |
