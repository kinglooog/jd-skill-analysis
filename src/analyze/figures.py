"""图表：matplotlib 静态图 + pyvis 技能共现网络。"""
import os

import numpy as np
import pandas as pd

from ..common import abspath, get_logger
from .common import skill_matrix, weighted_rate

log = get_logger(__name__)


def _setup_matplotlib():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    candidates = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "WenQuanYi Micro Hei", "Arial Unicode MS"]
    available = {f.name for f in font_manager.fontManager.ttflist}
    chosen = next((c for c in candidates if c in available), None)
    if chosen:
        plt.rcParams["font.sans-serif"] = [chosen, "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    return plt


def make_figures(df: pd.DataFrame, tables: dict, cfg: dict) -> dict[str, str]:
    plt = _setup_matplotlib()
    fig_dir = os.path.join(abspath(cfg["paths"]["outputs"]), "figures")
    os.makedirs(fig_dir, exist_ok=True)
    out: dict[str, str] = {}

    # 1. 技能 Top 25
    top = tables.get("skill_top")
    if top is not None and len(top):
        t = top.head(25).iloc[::-1]
        fig, ax = plt.subplots(figsize=(9, max(5, len(t) * 0.32)))
        ax.barh(t["skill"], t["weighted_share"] * 100, color="#4c78a8")
        for i, v in enumerate(t["weighted_share"] * 100):
            ax.text(v + 0.3, i, f"{v:.1f}%", va="center", fontsize=8)
        ax.set_xlabel("岗位占比（加权，%）")
        ax.set_title("技能需求 Top 25（全行业加权渗透率）")
        ax.set_xlim(0, (t["weighted_share"].max() * 100) * 1.15)
        fig.tight_layout()
        p = os.path.join(fig_dir, "fig_skill_top.png")
        fig.savefig(p, dpi=150)
        plt.close(fig)
        out["fig_skill_top"] = p

    # 2. 技能 × 岗位族热力图
    if top is not None and len(top) and "role_family_rule" in df:
        skills = top.head(18)["skill"].tolist()
        X = skill_matrix(df)[skills]
        roles = [r for r, g in df.groupby("role_family_rule") if len(g) >= 50]
        mat = np.zeros((len(skills), len(roles)))
        for j, role in enumerate(roles):
            g = df[df["role_family_rule"] == role]
            mat[:, j] = X.loc[g.index].mean(axis=0).values * 100
        fig, ax = plt.subplots(figsize=(max(8, len(roles) * 1.1), max(6, len(skills) * 0.4)))
        im = ax.imshow(mat, aspect="auto", cmap="YlOrRd", vmin=0, vmax=max(30, float(np.nanmax(mat))))
        ax.set_xticks(range(len(roles)))
        ax.set_xticklabels([r.replace(" / ", "/\n") for r in roles], fontsize=8)
        ax.set_yticks(range(len(skills)))
        ax.set_yticklabels(skills, fontsize=8)
        for i in range(len(skills)):
            for j in range(len(roles)):
                if mat[i, j] >= 5:
                    ax.text(j, i, f"{mat[i, j]:.0f}", ha="center", va="center", fontsize=7)
        ax.set_title("技能 × 岗位族 渗透率热力图（%，组内岗位数≥50）")
        fig.colorbar(im, ax=ax, label="岗位占比 %")
        fig.tight_layout()
        p = os.path.join(fig_dir, "fig_skill_heatmap_role.png")
        fig.savefig(p, dpi=150)
        plt.close(fig)
        out["fig_skill_heatmap_role"] = p

    # 3. 薪资按岗位族
    sal_df = df[df["salary"].notna() & (df["salary"] > 1000)]
    if len(sal_df) and "role_family_rule" in sal_df:
        groups = [(r, g["salary"].to_numpy()) for r, g in sal_df.groupby("role_family_rule") if len(g) >= 20]
        groups.sort(key=lambda x: np.median(x[1]), reverse=True)
        if groups:
            fig, ax = plt.subplots(figsize=(9, 5))
            ax.boxplot([g[1] for g in groups], tick_labels=[f"{r}\n(n={len(g)})" for r, g in groups],
                       showfliers=False, patch_artist=True, boxprops=dict(facecolor="#a0cbe8"))
            ax.set_ylabel("年薪（normalized_salary, USD）")
            ax.set_title("薪资分布（按岗位族，仅含公开薪资岗位）")
            ax.tick_params(axis="x", labelsize=8)
            fig.tight_layout()
            p = os.path.join(fig_dir, "fig_salary_by_role.png")
            fig.savefig(p, dpi=150)
            plt.close(fig)
            out["fig_salary_by_role"] = p

    # 4. 城市薪资
    bc = tables.get("salary_by_city")
    if bc is not None and len(bc):
        b = bc[bc["salary_n"] >= 20].sort_values("median", ascending=False).head(12).iloc[::-1]
        if len(b):
            fig, ax = plt.subplots(figsize=(8, max(4, len(b) * 0.38)))
            ax.barh(b["city"], b["median"] / 1000, color="#54a24b")
            for i, (v, n) in enumerate(zip(b["median"] / 1000, b["salary_n"])):
                ax.text(v + 1, i, f"{v:.0f}k (n={int(n)})", va="center", fontsize=8)
            ax.set_xlabel("薪资中位数（千美元/年）")
            ax.set_title("城市薪资中位数 Top 12（有薪资样本≥20）")
            fig.tight_layout()
            p = os.path.join(fig_dir, "fig_salary_by_city.png")
            fig.savefig(p, dpi=150)
            plt.close(fig)
            out["fig_salary_by_city"] = p

    # 5. 学历分布
    if "education" in df:
        vc = df["education"].fillna("未提及").value_counts()
        order = ["high_school", "associate", "bachelor", "master", "phd", "未提及"]
        vc = vc.reindex([o for o in order if o in vc.index])
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.bar(vc.index, vc.values, color="#f58518")
        for i, v in enumerate(vc.values):
            ax.text(i, v + max(vc.values) * 0.01, str(int(v)), ha="center", fontsize=8)
        ax.set_title("抽取到的学历要求分布")
        ax.set_ylabel("岗位数")
        plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
        fig.tight_layout()
        p = os.path.join(fig_dir, "fig_education_dist.png")
        fig.savefig(p, dpi=150)
        plt.close(fig)
        out["fig_education_dist"] = p

    # 6. 远程分布
    if "remote" in df:
        vc = df["remote"].fillna("未提及").value_counts()
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.bar(vc.index, vc.values, color="#72b7b2")
        for i, v in enumerate(vc.values):
            ax.text(i, v + max(vc.values) * 0.01, str(int(v)), ha="center", fontsize=8)
        ax.set_title("抽取到的办公形式分布")
        ax.set_ylabel("岗位数")
        fig.tight_layout()
        p = os.path.join(fig_dir, "fig_remote_dist.png")
        fig.savefig(p, dpi=150)
        plt.close(fig)
        out["fig_remote_dist"] = p

    # 7. 延迟分布
    if "latency_ms" in df and df["latency_ms"].notna().any():
        lat = df["latency_ms"].astype(float) / 1000
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.hist(lat.clip(upper=lat.quantile(0.99)), bins=40, color="#e45756")
        ax.axvline(lat.median(), color="black", ls="--", lw=1)
        ax.set_xlabel("单条请求延迟（秒，8 路并发下）")
        ax.set_ylabel("岗位数")
        ax.set_title(f"抽取延迟分布（中位数 {lat.median():.2f}s）")
        fig.tight_layout()
        p = os.path.join(fig_dir, "fig_quality_cost.png")
        fig.savefig(p, dpi=150)
        plt.close(fig)
        out["fig_quality_cost"] = p

    # 8. 技能共现网络（pyvis）
    pairs = tables.get("skill_pairs")
    if pairs is not None and len(pairs) and top is not None and len(top):
        try:
            from pyvis.network import Network

            share = dict(zip(top["skill"], top["weighted_share"]))
            p2 = pairs.sort_values("support", ascending=False).head(60)
            nodes = sorted(set(p2["skill_a"]) | set(p2["skill_b"]))
            net = Network(height="620px", width="100%", bgcolor="#ffffff", font_color="#222222", cdn_resources="in_line")
            for n in nodes:
                s = float(share.get(n, 0.01))
                net.add_node(n, label=n, size=10 + s * 120, title=f"{n}: {s * 100:.1f}%")
            for _, r in p2.iterrows():
                net.add_edge(r["skill_a"], r["skill_b"], value=float(r["support"]), title=f"support={r['support']:.3f}, lift={r['lift']:.1f}")
            p = os.path.join(fig_dir, "fig_cooccur_network.html")
            net.write_html(p, notebook=False)
            out["fig_cooccur_network"] = p
        except Exception as exc:  # noqa: BLE001
            log.warning("pyvis 网络图生成失败: %s", exc)

    log.info("生成图表 %d 张: %s", len(out), ", ".join(sorted(out)))
    return out
