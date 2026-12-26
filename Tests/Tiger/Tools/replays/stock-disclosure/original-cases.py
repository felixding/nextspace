#!/usr/bin/env python3
"""Generate the original AppKit carrier's declarative disclosure fixtures."""
import argparse
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[5]
PRIVATE=(ROOT/'.build/tiger').resolve()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recipe',type=Path,default=ROOT/'Tests/Tiger/Fitting/disclosure.json')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    output=args.output.resolve()
    if not output.is_relative_to(PRIVATE):raise ValueError('Original fixture output belongs below .build/tiger')
    data=json.loads(args.recipe.read_text())
    cases=[dict(case['reference'],id=case['id']) for case in data['cases']]
    by={case['id']:case for case in cases}
    for state in data['installed_layer']['states']:
        if state['id']!=state['case']:
            cases.append(dict(by[state['case']],**state.get('arguments',{}),id=state['id']))
    keys=('style','width','height','size','tint','cell_tint','enabled','active','expanded','held','focused','selected')
    lines=['/* Private declarative original AppKit fixture cases. */','static const DisclosureCase cases[]={']
    for row in cases:
        fields=[json.dumps(row['id'])]+[str(int(row[key])) for key in keys]
        fields.extend(str(channel) for channel in row.get('paper_background',row['background']))
        lines.append('    {'+','.join(fields)+'},')
    lines.append('};')
    output.mkdir(parents=True,exist_ok=True)
    (output/'disclosure-original-cases.h').write_text('\n'.join(lines)+'\n')
    (output/'plan.json').write_text(json.dumps(cases,indent=2)+'\n')
    print(f'{len(cases)} original optical and native size routes')


if __name__=='__main__':
    main()
