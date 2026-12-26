# Android angles embedded in original photos

Open Camera supports Settings / Location settings / Store yaw, pitch and roll. Its official help says values are written into EXIF UserComment, independently of the Store location data setting. Keep geotagging and Require location data disabled. Angle storage is not supported for DNG or video. Use original JPEG, disable auto-level and editing to preserve the image-to-sensor convention.

Official reference https://opencamera.org.uk/help.html

An original public example was downloaded from https://github.com/alicevision/meshroom/files/5219043/IMG_20200913_142816.zip linked at https://github.com/alicevision/Meshroom/issues/1060 . It is a Huawei CLT-L29 photo, 2736x3648, SHA-256 c21fd72d16fc6a8189eb97235cb74035f2a8ef3584287958a4b9b485b15d425e. The EXIF UserComment contains pitch -50.860384571572325 and roll -0.8683256611851107. GPS was not read. This image is a metadata example and is not a star-navigation validation image. No redistribution licence is assumed.

`zenith/android_metadata.py` reads these pitch/roll fields into normalized photo metadata. It ignores heading and does not infer a calibrated vertical yet. The device-angle convention, photo rotation, front/back camera choice and processing must be verified before geolocation uses these angles automatically. Tests verify extraction on this real photo and rejection of missing/malformed angles.

The Samsung pitch/roll MakerNote described in ExifTool belongs to Gear 360 SM-C200, not a universal Galaxy camera tag. Google GPano angles describe panoramas and are not accepted as ordinary single-frame camera orientation. EXIF Orientation is only a display rotation and cannot replace pitch/roll.
