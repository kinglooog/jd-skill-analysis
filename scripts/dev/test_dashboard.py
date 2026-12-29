import os
from streamlit.testing.v1 import AppTest

at = AppTest.from_file(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "app", "dashboard.py"), default_timeout=180)
at.run()
print("initial exceptions:", [str(e.value)[:300] for e in at.exception])
pages = ["概览", "技能需求", "技能组合", "薪资", "城市", "抽取质量与成本", "个性化查询"]
for p in pages:
    at.sidebar.radio[0].set_value(p).run()
    print(f"[{p}] exceptions={len(at.exception)} warnings={len(at.warning)} errors={len(at.error)}")
    if at.exception:
        print("   ", str(at.exception[0].value)[:400])
# 测试个性化查询表单提交
at.sidebar.radio[0].set_value("个性化查询").run()
# 选择岗位族 Data Analytics / BI, 城市 New York
for sb in at.selectbox:
    opts = sb.options
    if "Data Analytics / BI" in opts:
        sb.set_value("Data Analytics / BI")
    if "New York" in opts:
        sb.set_value("New York")
for b in at.button:
    if "查询" in b.label:
        b.click().run()
        break
print("after query: exceptions=", len(at.exception), "errors=", len(at.error), "warnings=", len(at.warning))
if at.exception:
    print(str(at.exception[0].value)[:400])
print("metrics:", [(m.label, m.value) for m in at.metric][:5])
