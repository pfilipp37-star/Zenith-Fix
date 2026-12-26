import requests,re
from pathlib import Path
out=Path('android_metadata_research');out.mkdir(exist_ok=True)
for name in ['Samsung','Google','XMP','Exif']:
    r=requests.get('https://raw.githubusercontent.com/exiftool/exiftool/master/lib/Image/ExifTool/'+name+'.pm',timeout=20)
    (out/(name+'.pm')).write_text(r.text,encoding='utf8')
    print(name,r.status_code,flush=True)
    print('\n'.join(str(i)+': '+line for i,line in enumerate(r.text.splitlines()) if re.search('(?i)gravity|accel|pitch|roll|orientationinfo',line))[:5500],flush=True)
