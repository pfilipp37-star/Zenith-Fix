"""Experimental mean of two same-site photos taken half a turn apart.

Usage: python combine_flip_pair.py first/solution.json second/solution.json
No real capture pair has validated this method. No accuracy radius is reported.
"""
import argparse
import json
from pathlib import Path
from zenith.navigation import combine_opposed_pointings


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('first',type=Path)
    parser.add_argument('second',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    first,second=(json.loads(p.read_text(encoding='utf-8')) for p in (args.first,args.second))
    try:
        result=combine_opposed_pointings(first,second)
    except ValueError as error:
        parser.error(str(error))
    text=json.dumps(result,indent=2)
    if args.output:args.output.write_text(text+'\n',encoding='utf-8')
    print(text)


if __name__=='__main__':main()
