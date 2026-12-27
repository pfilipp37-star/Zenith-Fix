# Submission update: capture-time interpretation and session diagnostics

## Shipped behavior

Capture time without an EXIF offset is no longer silently interpreted in the
viewer's current time zone. The English form requires an explicit capture-time
zone and shows the exact UTC sent to the solver. Known EXIF/sensor UTC is shown
in UTC, with the original fractional second preserved when unchanged.

Fixed offsets support quarter-hour increments from UTC-12:00 to UTC+14:00.
Choosing the current device zone is explicit. Skipped and repeated local times
at daylight-saving transitions are rejected and require a fixed offset. This
fix prevents a potentially large longitude error; it does not recalibrate the
camera or improve already correct timestamps.

Catalogue and detector code were deliberately left unchanged by this update.
It can be combined with the separate catalogue-recognition work.

## Checked locally

- 91 Python geometry, calibration, capture-input and session tests passed.
- 8 JavaScript time-conversion tests passed, including multiple viewer zones,
  date boundaries, invalid dates, DST transitions and fractional seconds.
- The live form refuses analysis with no capture-time zone selected.
- Restoring UTC re-enables analysis and preserves `2024-11-04T04:26:09.653Z`.
- The open saved iPhone result contains 408 verified star matches. It was not
  re-detected as part of this update; its existing error remains about 19 km.
- The server serves the exact updated HTML and scripts. Dependencies, frozen
  detector hash and restored catalogue were checked by `check_submission.py`.

The machine-readable local report is `release/submission_readiness.json`.
Run `python check_submission.py` with the local app already running to repeat
the checks. Node.js is needed only for development-time JavaScript tests.

## Separate experimental session tool

See [SESSION_FIX.md](SESSION_FIX.md). Saved iPhone 17 Pro results with individual
errors of 4.70, 17.07 and 48.78 km combine to 4.70 km diagnostically. This is a
previously inspected series and repeats the best single input. Strict mode
refuses its unverified timing/alignment. This does not establish accuracy on
new phones and is not deployed as a production calibration.

## Remaining limits for the demonstration

There is no established universal geographic accuracy and no promise that all
photos can be matched. The remaining camera/IMU and lens-model ambiguity is not
resolved by the time-zone fix. Do not claim sub-19-km general accuracy, use GPS
to tune a prediction, or present the known examples as independent validation.
On catalogue failure, preserve the photo and report failure; do not generate a
location without reliable matched stars and independent vertical evidence.

Launch the local app with `START_ZENITH_FIX.cmd`. The original photos and frozen
detector weights remain unchanged by this update. No training process is stopped.
