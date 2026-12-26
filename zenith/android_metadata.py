"""Read Open Camera angle metadata without reading GPS or magnetic heading."""
import re,math

def read_opencamera_angles(value):
    if isinstance(value,bytes):
        if value.startswith(b'ASCII\0\0\0'):value=value[8:].decode('ascii',errors='replace')
        else:return {}
    if not isinstance(value,str):return {}
    if value.startswith('ASCII\0\0\0'):value=value[8:]
    number=r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'
    pattern=r'\s*Yaw:('+number+r'),Pitch:('+number+r'),Roll:('+number+r')\s*\x00*'
    m=re.fullmatch(pattern,value)
    if m is None:return {}
    pitch,roll=map(float,m.group(2,3))
    if not math.isfinite(pitch) or not math.isfinite(roll) or abs(pitch)>90 or abs(roll)>180:return {}
    return {'embedded_pitch_deg':pitch,'embedded_roll_deg':roll,
            'embedded_orientation_format':'OpenCamera_UserComment_YPR',
            'embedded_orientation_alignment_verified':False}
