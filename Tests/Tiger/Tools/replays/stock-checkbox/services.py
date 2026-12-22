"""Execute Intel Tiger's stock checkbox accessibility service selectors."""
import json
from pathlib import Path
import sys

EVIDENCE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(EVIDENCE/'ordinary-push-button-services'))
from replay import Services
from appkit import dvd_inputs,switch_cells


def verify():
    machine=Services()
    machine.keys=[];machine.versions=None;machine.bezel_calls=[]
    pointer=machine.reserve(4)
    machine.write(pointer,'I',machine.string('AXCheckBox'))
    machine.global_pointer('_NSAccessibilityCheckBoxRole',pointer)
    _,_,fields=switch_cells(dvd_inputs()['find'])[1]
    machine.configure(fields,state=1,enabled=True)
    def query(name):
        return machine.invoke(f'-[NSButtonCell(NSButtonCellAccessibility) {name}]',machine.cell)
    report={
        'role':machine.string_value(query('accessibilityRoleAttribute')),
        'value_settable':bool(query('accessibilityIsValueAttributeSettable')),
        'title':machine.string_value(query('accessibilityTitleAttribute')),
        'attributes':machine.strings(query('accessibilityAttributeNames')),
        'actions':machine.strings(query('accessibilityActionNames')),
    }
    assert report=={'role':'AXCheckBox','value_settable':False,'title':'Ignore Case',
                    'attributes':['AXValue','AXEnabled','AXTitle'],'actions':['AXPress']},report
    print(json.dumps(report,indent=2))

if __name__=='__main__':verify()
