# Zenith Fix — Navigate by the stars

## Track
Open Innovation

## Inspiration and problem
Can an original phone photograph of the night sky provide a useful position estimate without reading GPS? Zenith Fix explores this through learned star detection and astronomical geometry. It targets astronomy enthusiasts and GPS-independent navigation research.

## What it does
Upload an original HEIC or JPEG, verify UTC and camera orientation, and identify stars against Hipparcos. The application estimates Earth position when orientation evidence is available. Without that evidence it returns sky identification. Processing runs locally; photo GPS is not a solver input.

## How we built it
A compact PyTorch StarNet trained from scratch proposes stars. Tetra3 verifies catalogue geometry. Full-resolution overlapping regions preserve source positions. Adaptive optical refinement uses withheld-star checks and preserves the seed when unstable. UTC and a camera-frame vertical connect the sky attitude to Earth coordinates. The English Flask interface includes catalogue overlays and an interactive map with an offline fallback.

## Measured results
In an eight-image development evaluation across Galaxy S24 Ultra, OnePlus 12 and Pixel 9 Pro XL, catalogue identification improved from four to six images. These samples were used during development and are not a blind final benchmark. Catalogue counts are not detector recall or a false-positive measurement.

Two previously inspected iPhone reference images have EXIF-reference location errors of 25.96 and 19.005 km. Compared with the previous published version, the first is 39 m worse and the second improves by 2.34 km. Nominal refraction is corrected using assumed weather; lens/IMU calibration remains uncertain. GPS references were read only after predictions were saved. These examples do not establish accuracy on unseen phones. Android geographic accuracy was not scored because independent capture-time verticals were unavailable.

## Challenges
Camera-to-sensor alignment, night-mode stabilization and timestamp reliability dominate remaining location uncertainty. We rejected unstable calibration and atmospheric candidates rather than publish unsupported accuracy claims.

## Accomplishments
A reproducible local application, own trained detector, bundled catalogue and weights, English interface, measured cross-camera recognition improvements and transparent failure handling.

## What is next
Capture-synchronized gravity, device-specific optical/IMU calibration and a geographically independent multi-phone evaluation. This prototype is not validated for safety navigation.

## Development disclosure
AI coding assistance was used. The runtime ML component is the trained StarNet, combined with catalogue matching and geometry. Describe the actual event-period changes using repository history; do not claim pre-existing work was created during the event.

## Links
Repository: https://github.com/pfilipp37-star/Zenith-Fix
Demo video: ADD THE PUBLIC VIDEO URL AFTER UPLOAD
