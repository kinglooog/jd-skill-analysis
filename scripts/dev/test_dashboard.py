import os
from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "app", "dashboard.py")

at = AppTest.from_file(APP, default_timeout=180)
at.run()
print("initial exceptions:", [str(e.value)[:300] for e in at.exception])
pages = ["🎯 个性化查询", "📋 概览", "🧠 技能需求", "🔗 技能组合", "💰 薪资分析", "📍 城市洞察", "✅ 抽取质量与成本"]
for p in pages:
    at.sidebar.radio[0].set_value(p).run()
    print(f"[{p}] exceptions={len(at.exception)} warnings={len(at.warning)} errors={len(at.error)}")
    if at.exception:
        print("   ", str(at.exception[0].value)[:500])
# 个性化查询：默认表单直接提交
at.sidebar.radio[0].set_value(pages[0]).run()
clicked = False
for b in at.button:
    if "开始分析" in b.label:
        b.click().run(); clicked = True; break
print("query clicked:", clicked, "exceptions:", len(at.exception), "errors:", len(at.error))
if at.exception:
    print(str(at.exception[0].value)[:500])
print("metrics:", [(m.label, m.value) for m in at.metric][:6])
print("dataframes:", len(at.dataframe))
