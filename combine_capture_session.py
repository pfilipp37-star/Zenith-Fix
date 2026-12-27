"""Combine same-site GPS-free results. References are prohibited in input records."""
import argparse,json,os,tempfile
from pathlib import Path
from zenith.session_fix import combine_session


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest',type=Path);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--stationary-site-confirmed',action='store_true')
    p.add_argument('--diagnostic-allow-unverified',action='store_true')
    a=p.parse_args()
    try:
        records=json.loads(a.manifest.read_text(encoding='utf-8'))
        result=combine_session(records,stationary_site_confirmed=a.stationary_site_confirmed,allow_unverified=a.diagnostic_allow_unverified)
    except (ValueError,KeyError,TypeError,OSError) as error:p.error(str(error))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=a.output.parent,delete=False) as f:
        json.dump(result,f,indent=2);temporary=f.name
    os.replace(temporary,a.output)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
