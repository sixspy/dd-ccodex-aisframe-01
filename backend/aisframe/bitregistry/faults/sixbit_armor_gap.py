"""切口 01 · 比特场登记 0x5201。

aisframe-01 已按乙路径接线：缺填充位的六比特装甲在 ``fill_policy.assess_fill``
统一判定，摄入时剥离进装甲草稿廊（armor_drafts）持久化计数，禁升时隙航迹册；
VDM 预览与雷达绘图面共用同一判定源，三面色态同源。
"""

from aisframe.armoring.fill_policy import ARMOR_GAP_POLICY_LOCKED

CUT_ID = 1
FIELD_REG_ID = 0x5201
SLUG = 'sixbit_armor_gap'
TITLE = '装甲填充缺失'
SYMPTOM = '六比特装甲缺填充仍解包'
H3_AXIS = '拒帧 vs 装甲草稿廊'


def wired() -> bool:
    return ARMOR_GAP_POLICY_LOCKED
