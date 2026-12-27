"""抽样数据质检：各岗位族标题样例、描述长度、地点格式。"""
import pandas as pd

df = pd.read_parquet(r"data\processed\jobs_sample.parquet")
print("rows", len(df), "| desc_len median", int(df.desc_len.median()), "p90", int(df.desc_len.quantile(.9)),
      "| est prompt tokens mean", int(df.desc_len.mean() / 4))
for r, g in df.groupby("role_family_rule"):
    print(f"\n[{r}] n={len(g)}")
    print("  titles:", " | ".join(g["title"].head(10).str.slice(0,30)))
print("\nlocation examples:", " | ".join(df["location"].dropna().head(8)))
print("country/state top:", df["state_or_country"].value_counts().head(8).to_dict())
