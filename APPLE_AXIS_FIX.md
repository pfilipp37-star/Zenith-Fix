# iPhone 16 Pro Max nominal axis correction

The previous estimate replaced measured gravity with the optical axis. The new implementation uses Apple's documented native landscape camera axes, ExifTool's left-handed MakerNote acceleration axes and the EXIF display rotation. Native image right/down/forward is mapped from MakerNote Y/X/Z. This is a nominal coordinate convention, not a measured per-device optical/IMU calibration.

Sources

- https://developer.apple.com/documentation/arkit/arcamera/transform
- https://developer.apple.com/documentation/imageio/cgimagepropertyorientation
- https://github.com/exiftool/exiftool/blob/master/lib/Image/ExifTool/Apple.pm

The published test image has SHA-256 d9b20d3d13c03c86688a690ab1bbf03092a28e3a4a806273430fd4486e1818ba and capture UTC 2024-11-03T02:47:39.636Z. Predictions use only catalogue rays, UTC and MakerNote acceleration. GPS comparison runs separately after saving predictions.

Before correction the point was 41.9816341796, -76.9014676930, with 284.454 km error against published photo EXIF. After nominal axis correction it is 40.5792886603, -74.4320325914, with 25.922 km error. Reference point 40.4524916667, -74.1747138889. 21 catalogue stars remain matched.

This already-inspected image is a regression example, not an independent evaluation set. No measured improvement on other photos has been established. The remaining error cannot be uniquely assigned from this photo. Missing measurements include per-device camera/IMU alignment, acceleration bias and exposure synchronization, effective night-mode projection/stabilization and verified absolute clock time. Error bounds shown by the app are assumptions and are not calibrated confidence intervals. No correction is fitted to reference GPS.

19 focused tests pass and one real-photo fixture is skipped. Original detector weights are unchanged.
