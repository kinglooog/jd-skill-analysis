"""查看一对高相似 JD 的描述，判断是真重复还是同模板的不同岗位。"""
import sys

import pandas as pd

df = pd.read_parquet("data/processed/jobs_sample.parquet").set_index("job_id")
for a, b in [("3884435925", "3884820752"), ("3795149962", "3884438231"), ("3884437919", "3884440801")]:
    for j in (a, b):
        r = df.loc[j]
        print(f"--- {j} | {r['title']} | {r['company_name']} | len={r['desc_len']}")
        print("   ", r["description_clean"][:400].replace("\n", " "))
    print()
