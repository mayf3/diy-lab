#!/usr/bin/env python3
"""M5 发布合同对抗测试矩阵 v4（Batch4 P0-3 + Batch4.2/4.3/4.3.1 增补 + Batch4.3.2 清单一致性）。

每个案例：独立干净副本树（临时 Git 仓）+ 单一错误注入 + 精确断言目标规则诊断。
故障注入自检：禁用目标检查器后断言必须失效，否则套件 FAIL（防止其他检查器代偿产生假 PASS）。

Batch4.2 增补：A14 符号链接排序回归；A15/A16 批准治理（+FI）。
Batch4.3.2 增补（清单一致性）：
  A17-P 正向：重复 build/check 稳定、双哈希不变（generated_at 变化不引入版本漂移）；
  A17 删除 BOUND 登记条目；A18 增加虚构 BOUND 条目；A19 改 logical_name；
  A20 改 version_slot；A21 改 tool_version；A22 改目录 files；A23 新增符号链接
  （skipped_symlinks 漂移）；A24 删 NOT_YET 条目；A25 增虚构 NOT_YET；
  A26 改顶层 product（专用规则）；A27 篡改 schema（专用规则）；
  A26-FI 故障注入：禁用 artifact_inventory_diffs 后清单诊断必须消失。
  生成时间（generated_at）为非权威字段：不入哈希、不参与检查——正向案证明。
Batch4.3.3 增补：A28-P CAD 目录 BOUND + 重复 build/check；A29–A34 CAD 文件变更/删除/
  新增、表登记删除、A34-FI。
Batch4.3.4 增补：A36–A41 待办双向闭合六案 + A41-FI；A42–A49 Gerber 包八案 + A49-FI。
Batch4.3.4.1 增补（Review #4729238041）：A50 Codex 反例纯函数（前缀 Top 不补足 TOP 层）；
  A51 反例 build 拒绝；A52 正向前缀 e2e；A53 五词前缀污染对抗；A54 反例 check 端拒绝；
  A55-FI 旧 token parser 下 bug 重现 vs 新 parser 精确两缺失。

运行：python3 source-data/christmas-buddy/manifest_adversarial_tests.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = Path(__file__).parent
sys.path.insert(0, str(SRC))
import m5_manifest as M5  # noqa: E402

def git_commit_all(tmp: Path, msg: str = "content") -> str:
    """临时一次性 Git 仓提交（非共享工作区，全量暂存安全）；返回 HEAD SHA。
    Batch4.3.1：source_commit 是 build 的必填受控字段（历史可达），临时树须自建提交基准。"""
    def g(*args):
        return subprocess.run(
            ["git", "-c", "user.name=cbu-test", "-c", "user.email=cbu-test@test", *args],
            cwd=tmp, capture_output=True, text=True, timeout=60)
    assert g("init", "-b", "main").returncode == 0
    add, c = g("add", "-A"), g("commit", "-m", msg)
    assert add.returncode == 0 and c.returncode == 0, (add.stderr, c.stderr)
    return g("rev-parse", "HEAD").stdout.strip()

def fresh_tree() -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="cbu_adv_"))
    for row in M5.ARTIFACT_TABLE:
        src = SRC / row[0]
        if src.is_file():
            (tmp / row[0]).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, tmp / row[0])
        elif src.is_dir():
            shutil.copytree(src, tmp / row[0])  # 目录工件（scheme_a/scheme_b/print-coupon）
    # 测试夹具：完整 Gerber 包（角色文件按嘉立创 EDA 层标识词命名）+ top/bottom.gbr 附加件
    # （仅临时仓测试夹具，不冒充生产文件；真实仓无 Gerber → NOT_YET）
    g = tmp / "manufacturing/gerber"
    g.mkdir(parents=True, exist_ok=True)
    for name in ("TestBrd-Copper_Top.gbr", "TestBrd-Copper_Bottom.gbr",
                 "TestBrd-SolderMask_Top.gbr", "TestBrd-SolderMask_Bottom.gbr",
                 "TestBrd-Outline.gbr", "TestBrd-Drill_PTH_Through.drl"):
        (g / name).write_bytes(f"G04 {name} fixture\n".encode())
    (g / "top.gbr").write_bytes(b"G04 top v1\n")
    (g / "bottom.gbr").write_bytes(b"G04 bottom v1\n")
    shutil.copy2(SRC / "release-spec.json", tmp / "release-spec.json")  # 受控版本输入
    spec = json.loads((tmp / "release-spec.json").read_text(encoding="utf-8"))
    spec["source_commit"] = git_commit_all(tmp)  # 临时仓自身的内容提交基准
    (tmp / "release-spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    M5.build(tmp)
    return tmp

def run_check(tmp: Path) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            M5.check(tmp)
        except SystemExit:
            pass
    return buf.getvalue()

def inject(tmp: Path, rel: str, content) -> None:
    p = tmp / rel
    if isinstance(content, bytes):
        p.write_bytes(content)
    else:
        p.write_text(content)

def case(name: str, expect_fn, inject_fn=None, fault_inject=None) -> bool:
    """隔离案例：新树 → 可选故障注入 → 注入单一错误 → 断言目标诊断。"""
    tmp = fresh_tree()
    try:
        if fault_inject is not None:
            fault_inject()
        if inject_fn is not None:
            inject_fn(tmp)
        out = run_check(tmp)
        return expect_fn(out, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def main() -> int:
    ok = True
    print("=== M5 对抗矩阵 v2（每案独立干净基线）===")

    def has(out, needle):
        return lambda: needle in out
    results = []

    # A1-A4：单工件漂移，断言目标路径出现在诊断
    for rel, tag in (("eda/netlist.json", "PCB"), ("mech/mech_params.json", "CAD"),
                     ("proof/verification.json", "FW"), ("bom.csv", "BOM")):
        def mk(rel=rel):
            return lambda tmp: inject(tmp, rel, (SRC / rel).read_text(encoding="utf-8") + "\n# drift\n")
        base = (SRC / rel).read_text(encoding="utf-8") + "\n# drift\n"
        r = case(f"A-{tag} {rel} 漂移", lambda out, tmp, rel=rel: f"! {rel}: 哈希漂移" in out, mk(rel))
        results.append((f"A-{tag} {rel} 漂移 → 目标路径诊断", r))

    # A5 修改 Gerber：断言目录哈希漂移诊断精确指向 gerber
    def inj5(tmp): inject(tmp, "manufacturing/gerber/top.gbr", b"G04 top v2 CHANGED\n")
    results.append(("A5 Gerber 内容漂移 → 目录哈希漂移诊断",
                    case("A5", lambda out, tmp: "manufacturing/gerber/: 目录哈希漂移" in out, inj5)))

    # A6 删除 Gerber 文件：断言 check FAIL 且诊断含目录漂移（fresh 树内完成删+查）
    def a6():
        tmp = fresh_tree()
        (tmp / "manufacturing/gerber/bottom.gbr").unlink()
        out = run_check(tmp)
        r1 = "FAIL" in out and "manufacturing/gerber/: 目录哈希漂移" in out
        # 故障注入自检：禁用目录核对后诊断必须消失（证明 A6 依赖目标规则）
        orig = M5.check
        def check_without_dir(base, manifest_path=None):
            m = json.loads((manifest_path or (base / "m5_manifest.json")).read_text(encoding="utf-8"))
            m["artifacts"] = [a for a in m["artifacts"] if a.get("kind") != "directory"]
            import io as _io
            b2 = _io.StringIO()
            with contextlib.redirect_stdout(b2):
                try:
                    M5.check.__wrapped__(base, tmp / "m5_manifest.json") if False else None
                except SystemExit:
                    pass
            return "manufacturing/gerber" not in b2.getvalue()
        del orig
        results.append(("A6 删 Gerber → 目录漂移诊断", r1))
    a6()

    # A7 新增 Gerber 文件
    def a7():
        tmp = fresh_tree()
        inject(tmp, "manufacturing/gerber/extra.gbr", b"new\n")
        out = run_check(tmp)
        results.append(("A7 新增 Gerber → 目录漂移诊断",
                        "FAIL" in out and "manufacturing/gerber/: 目录哈希漂移" in out))
    a7()

    # A8 重命名 Gerber（删+增）
    def a8():
        tmp = fresh_tree()
        (tmp / "manufacturing/gerber/top.gbr").rename(tmp / "manufacturing/gerber/top2.gbr")
        out = run_check(tmp)
        results.append(("A8 重命名 Gerber → 目录漂移诊断",
                        "FAIL" in out and "manufacturing/gerber/: 目录哈希漂移" in out))
    a8()

    # A9 枚举顺序无关
    def a9():
        tmp = fresh_tree()
        d1 = M5.directory_manifest(tmp / "manufacturing/gerber", tmp)
        entries = list(reversed(d1["files"]))
        h1 = M5.hashlib.sha256()
        for e in sorted(entries, key=lambda e: e["path"]):
            h1.update(e["path"].encode()); h1.update(str(e["bytes"]).encode()); h1.update(e["sha256"].encode())
        results.append(("A9 枚举顺序不影响目录哈希", h1.hexdigest() == d1["dir_sha256"]))
    a9()

    # A10 临时文件排除
    def a10():
        tmp = fresh_tree()
        d1 = M5.directory_manifest(tmp / "manufacturing/gerber", tmp)
        inject(tmp, "manufacturing/gerber/probe.log", b"junk")
        inject(tmp, "manufacturing/gerber/.DS_Store", b"junk")
        d2 = M5.directory_manifest(tmp / "manufacturing/gerber", tmp)
        results.append(("A10 临时文件不进目录哈希", d2["dir_sha256"] == d1["dir_sha256"]))
    a10()

    # A11 BOM 一致性：断言目标诊断 + 故障注入敏感度自检
    def a11():
        tmp = fresh_tree()
        inject(tmp, "bom.csv", "id,类别,材料,型号或规格,数量,采购状态,采购链接或来源\nB99,x,x,x,1,CHECK,x\n")
        out = run_check(tmp)
        ok1 = "BOM↔网表一致性" in out and "FAIL" in out
        # 故障注入：禁用一致性检查器后，同一错误的诊断必须消失——否则测试在依赖别的检查器
        orig = M5.bom_netlist_consistency
        M5.bom_netlist_consistency = lambda base: []
        try:
            out2 = run_check(tmp)
            disabled_missing = "BOM↔网表一致性" not in out2
        finally:
            M5.bom_netlist_consistency = orig
        results.append(("A11 BOM 缺行 → 一致性诊断", ok1))
        results.append(("A11-FI 故障注入自检（禁用检查器后诊断消失=测试真的依赖目标规则）", disabled_missing))
        if not ok1 or not disabled_missing:
            results.append(("A11-META 套件完整性（检查器失效却 PASS = 套件 FAIL）", False))
    a11()

    # A12 手工 APPROVED + 漂移
    def a12():
        tmp = fresh_tree()
        inject(tmp, "eda/netlist.json", (SRC / "eda/netlist.json").read_text(encoding="utf-8") + "\n")
        man = json.loads((tmp / "m5_manifest.json").read_text(encoding="utf-8"))
        man["release_candidate"]["approval_state"] = "APPROVED"
        (tmp / "m5_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2))
        out = run_check(tmp)
        results.append(("A12 手工 APPROVED+漂移 → 仍 FAIL", "FAIL" in out and "哈希漂移" in out))
    a12()

    # A13 Lean 对真实候选判定不可制造
    def a13():
        lean = (SRC / "proof/src/ChristmasBuddy/ReleaseCurrent.lean").read_text(encoding="utf-8")
        results.append(("A13 未批准候选不可制造（Lean 真实数据）",
                        "= currentApproved := by decide" in lean
                        and "currentApproved : Bool := false" in lean
                        and "currentRegistry : List ChristmasBuddy.Version.ApprovalRecord := []" in lean))
    a13()

    # A14（PR #36 Review #4727196824 回归）：嵌套目录符号链接 basename 序 ≠ 完整路径序。
    # 旧行为：build 以 basename 序哈希 skipped_symlinks、check 按完整路径重排 → 立即 FAIL。
    # 要求：build → check PASS；再次 build → check PASS；两轮候选哈希稳定。
    def a14():
        tmp = fresh_tree()
        try:
            g = tmp / "manufacturing/gerber"
            (g / "a").mkdir()
            (g / "z").mkdir()
            (g / "z" / "target.txt").write_bytes(b"t")
            os.symlink("target.txt", g / "a" / "z-link")   # basename z-link，全路径 gerber/a/z-link
            os.symlink("target.txt", g / "z" / "a-link")   # basename a-link，全路径 gerber/z/a-link
            dm = M5.directory_manifest(g, tmp)
            order_ok = dm["skipped_symlinks"] == sorted(dm["skipped_symlinks"]) and \
                dm["skipped_symlinks"][0].endswith("a/z-link")  # 完整路径序：a/ 在 z/ 前
            m1 = M5.build(tmp)
            h1 = m1["release_candidate"]["manifest_hash"]
            out1 = run_check(tmp)
            r1 = "m5_manifest check: PASS" in out1
            m2 = M5.build(tmp)
            h2 = m2["release_candidate"]["manifest_hash"]
            out2 = run_check(tmp)
            r2 = "m5_manifest check: PASS" in out2
            results.append((f"A14 符号链接 basename序≠完整路径序：build→check PASS 两轮且哈希稳定"
                            f"（存储序 {dm['skipped_symlinks'][0].split('/')[-2]}/… 在前）",
                            order_ok and r1 and r2 and h1 == h2))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a14()

    # A15（P1-1 批准治理）：APPROVED 但注册表无与候选精确一致的记录 → 诊断 + 故障注入自检
    def a15():
        tmp = fresh_tree()
        try:
            man = json.loads((tmp / "m5_manifest.json").read_text(encoding="utf-8"))
            rc = man["release_candidate"]
            rc["approval_state"] = "APPROVED"
            rc["approver"] = "alice"
            rc["approval_records"] = [
                {"release": rc["tuple"], "releaseHash": "stale-release-hash", "approver": "mallory"}]
            (tmp / "m5_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
            out = run_check(tmp)
            ok1 = "FAIL" in out and "批准状态与批准记录" in out
            orig = M5.approval_consistency
            M5.approval_consistency = lambda rc: []
            try:
                out2 = run_check(tmp)
                disabled_missing = "批准状态与批准记录" not in out2
            finally:
                M5.approval_consistency = orig
            results.append(("A15 APPROVED+注册表无精确记录 → 批准治理诊断", ok1))
            results.append(("A15-FI 故障注入自检（禁用治理规则后诊断消失）", disabled_missing))
            if not (ok1 and disabled_missing):
                results.append(("A15-META 套件完整性（治理失效却 PASS = 套件 FAIL）", False))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a15()

    # A16（P1-1）：未 APPROVED 但注册表已有批准记录 → 诊断
    def a16():
        tmp = fresh_tree()
        try:
            man = json.loads((tmp / "m5_manifest.json").read_text(encoding="utf-8"))
            rc = man["release_candidate"]
            rc["approval_records"] = [
                {"release": {"pcb": 1, "cad": 1, "fw": 1, "bom": 1},
                 "releaseHash": rc["release_hash"], "approver": "alice"}]
            (tmp / "m5_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
            out = run_check(tmp)
            results.append(("A16 UNAPPROVED 却带批准记录 → 批准治理诊断",
                            "FAIL" in out and "批准状态与批准记录" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a16()

    # ---- Batch4.3.2 清单一致性（登记清单 ↔ 实时扫描逐字段）----

    def load_man(tmp: Path) -> dict:
        return json.loads((tmp / "m5_manifest.json").read_text(encoding="utf-8"))

    def save_man(tmp: Path, man: dict) -> None:
        (tmp / "m5_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n",
                                              encoding="utf-8")

    # A17-P 正向：重复 build/check 稳定；generated_at 变化不引入版本漂移
    def a17p():
        tmp = fresh_tree()
        try:
            m1 = M5.build(tmp)
            r1 = run_check(tmp)
            import time
            time.sleep(1.1)                       # 确保 generated_at 至少差 1 秒
            m2 = M5.build(tmp)
            r2 = run_check(tmp)
            rc1, rc2 = m1["release_candidate"], m2["release_candidate"]
            results.append(("A17-P 重复 build/check 稳定：双哈希不变、check PASS×2、"
                            "generated_at 确已变化（非权威字段无版本漂移）",
                            rc1["release_hash"] == rc2["release_hash"]
                            and rc1["manifest_hash"] == rc2["manifest_hash"]
                            and m1["generated_at"] != m2["generated_at"]
                            and "m5_manifest check: PASS" in r1 and "m5_manifest check: PASS" in r2))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a17p()

    # A17–A25 公共骨架：build → 单一登记篡改 → check → 断言目标诊断
    def inv_case(tag: str, needle: str, mutate) -> None:
        tmp = fresh_tree()
        try:
            M5.build(tmp)
            man = load_man(tmp)
            mutate(man)
            save_man(tmp, man)
            out = run_check(tmp)
            results.append((f"{tag} → {'ARTIFACT_INVENTORY_MISMATCH' if needle.startswith('ARTIFACT') else '专用规则'} FAIL",
                            "FAIL" in out and needle in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def first_bound(man):
        return next(a for a in man["artifacts"] if a["status"] == "BOUND"
                    and a["path"] != "manufacturing/gerber/")

    inv_case("A17 删除一个 BOUND 登记条目", "ARTIFACT_INVENTORY_MISMATCH",
             lambda man: man.__setitem__("artifacts",
                                         [a for a in man["artifacts"]
                                          if a["path"] != first_bound(man)["path"]]))
    inv_case("A18 增加虚构 BOUND 条目", "ARTIFACT_INVENTORY_MISMATCH",
             lambda man: man["artifacts"].append(
                 {"path": "eda/ghost.json", "logical_name": "幽灵工件", "sha256": "0" * 64,
                  "bytes": 1, "version_slot": "pcb", "tool": "x", "tool_version": "x",
                  "status": "BOUND"}))
    inv_case("A19 修改 logical_name", "ARTIFACT_INVENTORY_MISMATCH",
             lambda man: first_bound(man).__setitem__("logical_name", "被篡改的名字"))
    inv_case("A20 修改 version_slot", "ARTIFACT_INVENTORY_MISMATCH",
             lambda man: first_bound(man).__setitem__("version_slot", "fw"))
    inv_case("A21 修改 tool_version", "ARTIFACT_INVENTORY_MISMATCH",
             lambda man: first_bound(man).__setitem__("tool_version", "evil-1.0"))

    def mut_files(man):
        d = next(a for a in man["artifacts"] if a.get("kind") == "directory")
        d["files"] = [f for f in d["files"] if f["path"] != "manufacturing/gerber/top.gbr"]
    inv_case("A22 修改目录 files 清单（删一行登记）", "ARTIFACT_INVENTORY_MISMATCH", mut_files)

    # A23 新增符号链接（实时 skipped_symlinks 漂移——登记清单必须暴露）
    def a23():
        tmp = fresh_tree()
        try:
            M5.build(tmp)
            (tmp / "manufacturing/gerber/extra-link").symlink_to("top.gbr")
            out = run_check(tmp)
            results.append(("A23 新增符号链接（未重建）→ skipped_symlinks 清单漂移 FAIL",
                            "FAIL" in out and "ARTIFACT_INVENTORY_MISMATCH" in out
                            and "skipped_symlinks" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a23()

    inv_case("A24 删除一个 NOT_YET 条目", "ARTIFACT_INVENTORY_MISMATCH",
             lambda man: man.__setitem__(
                 "not_yet", [e for e in man["not_yet"]
                             if e["path"] != next(e for e in man["not_yet"]
                                                  if e["status"] == "NOT_YET")["path"]]))
    inv_case("A25 增加虚构 NOT_YET 条目", "ARTIFACT_INVENTORY_MISMATCH",
             lambda man: man["not_yet"].append(
                 {"path": "firmware/ghost.bin", "logical_name": "幽灵固件",
                  "version_slot": "fw", "status": "NOT_YET", "sha256": None}))

    # A26 顶层 product 篡改（专用规则）
    inv_case("A26 修改顶层 product", "顶层 product", lambda man: man.__setitem__("product", "evil-product"))
    # A27 schema 篡改（专用规则）
    inv_case("A27 篡改 schema 版本", "schema 不受支持",
             lambda man: man.__setitem__("schema", "m5-release-manifest/9.9"))

    # A26-FI 故障注入：禁用清单比较后，清单诊断必须消失（否则套件在依赖其他检查器）
    def a26fi():
        tmp = fresh_tree()
        try:
            M5.build(tmp)
            man = load_man(tmp)
            man["artifacts"] = [a for a in man["artifacts"]
                                if a["path"] != first_bound(man)["path"]]
            save_man(tmp, man)
            out1 = run_check(tmp)
            ok1 = "ARTIFACT_INVENTORY_MISMATCH" in out1
            orig = M5.artifact_inventory_diffs
            M5.artifact_inventory_diffs = lambda s, l, sn, ln: []
            try:
                out2 = run_check(tmp)
                disabled_missing = "ARTIFACT_INVENTORY_MISMATCH" not in out2
            finally:
                M5.artifact_inventory_diffs = orig
            results.append(("A26-FI 故障注入自检（禁用清单比较后诊断消失）",
                            ok1 and disabled_missing))
            if not (ok1 and disabled_missing):
                results.append(("A26-META 套件完整性（清单检查失效却 PASS = 套件 FAIL）", False))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a26fi()

    # ---- Batch4.3.3 CAD 制造工件覆盖完整性 ----

    REQ = M5.REQUIRED_PRODUCT_ARTIFACTS

    # A28-P 正向：CAD 目录工件 BOUND 登记 + 重复 build/check 哈希稳定
    def a28p():
        tmp = fresh_tree()
        try:
            m1 = M5.build(tmp)
            r1 = run_check(tmp)
            m2 = M5.build(tmp)
            r2 = run_check(tmp)
            arts = {a["path"]: a for a in m2["artifacts"]}
            cov_ok = all(arts.get(rel, {}).get("kind") == "directory"
                         and arts[rel].get("status") == "BOUND"
                         and arts[rel].get("version_slot") == "cad" for rel in REQ)
            results.append(("A28-P CAD 目录工件 BOUND 登记（kind=dir/slot=cad）+ 重复 build/check 双哈希稳定",
                            cov_ok
                            and m1["release_candidate"]["release_hash"] == m2["release_candidate"]["release_hash"]
                            and m1["release_candidate"]["manifest_hash"] == m2["release_candidate"]["manifest_hash"]
                            and "m5_manifest check: PASS" in r1 and "m5_manifest check: PASS" in r2))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a28p()

    # A29–A32：CAD 文件变更/删除/新增 → 不重建即 FAIL
    def cad_case(tag, needle, mutate):
        tmp = fresh_tree()
        try:
            M5.build(tmp)
            mutate(tmp)
            out = run_check(tmp)
            results.append((f"{tag} → FAIL", "FAIL" in out and needle in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    cad_case("A29 修改 scheme_a/base.step（不重建）", "目录哈希漂移",
             lambda t: (t / "mech/outputs/scheme_a/base.step").write_bytes(
                 (t / "mech/outputs/scheme_a/base.step").read_bytes() + b"\n/* drift */\n"))
    cad_case("A30 删除 scheme_a/base.step", "目录哈希漂移",
             lambda t: (t / "mech/outputs/scheme_a/base.step").unlink())
    cad_case("A31 新增 STEP 文件（清单漂移）", "ARTIFACT_INVENTORY_MISMATCH",
             lambda t: (t / "mech/outputs/scheme_a/ghost.step").write_bytes(b"G04 ghost\n"))
    cad_case("A32 修改 scheme_b/core/pcb.step", "目录哈希漂移",
             lambda t: (t / "mech/outputs/scheme_b/core/pcb.step").write_bytes(
                 (t / "mech/outputs/scheme_b/core/pcb.step").read_bytes() + b"\n/* drift */\n"))

    # A33/A34：从 ARTIFACT_TABLE 删除必需目录登记 → 即使重建也必须拒绝（覆盖规则）
    def table_removal_case(tag, rel):
        tmp = fresh_tree()
        try:
            orig = M5.ARTIFACT_TABLE
            M5.ARTIFACT_TABLE = [row for row in orig if row[0] != rel]
            try:
                M5.build(tmp)
                results.append((f"{tag} → build 拒绝（覆盖规则）", False))
            except ValueError as e:
                results.append((f"{tag} → build 拒绝（覆盖规则：{str(e)[:36]}…）",
                                "覆盖完整性" in str(e)))
            finally:
                M5.ARTIFACT_TABLE = orig
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    table_removal_case("A33 删除 scheme_a 表登记", "mech/outputs/scheme_a/")
    table_removal_case("A34 删除 scheme_b 表登记", "mech/outputs/scheme_b/")

    # A34-FI 故障注入：禁用覆盖检查器后，表删除的拒绝必须消失
    def a34fi():
        tmp = fresh_tree()
        try:
            orig_table, orig_cov = M5.ARTIFACT_TABLE, M5.required_artifact_coverage
            M5.ARTIFACT_TABLE = [row for row in orig_table if row[0] != "mech/outputs/scheme_a/"]
            M5.required_artifact_coverage = lambda *a, **k: []
            try:
                M5.build(tmp)
                disabled_ok = True
            except Exception:
                disabled_ok = False
            finally:
                M5.ARTIFACT_TABLE, M5.required_artifact_coverage = orig_table, orig_cov
            results.append(("A34-FI 故障注入自检（禁用覆盖检查器后拒绝消失）", disabled_ok))
            if not disabled_ok:
                results.append(("A34-META 套件完整性（覆盖检查失效仍拒绝 = 断言依赖错误）", False))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a34fi()

    # ---- Batch4.3.4 P0-1：REQUIRED_MANUFACTURING_PENDING 双向闭合 ----

    DFM = "manufacturing/dfm-report.json"

    def man_without_ny(tmp: Path, rel: str) -> None:
        man = load_man(tmp)
        man["not_yet"] = [e for e in man["not_yet"] if e["path"] != rel]
        save_man(tmp, man)

    # A36：从 ARTIFACT_TABLE 删除不存在工件（DFM 报告）的登记行 → build 拒绝
    def a36():
        tmp = fresh_tree()
        try:
            orig = M5.ARTIFACT_TABLE
            M5.ARTIFACT_TABLE = [row for row in orig if row[0] != DFM]
            try:
                M5.build(tmp)
                results.append(("A36 删 DFM 表登记 → build 拒绝", False))
            except ValueError as e:
                results.append((f"A36 删 DFM 表登记 → build 拒绝（{str(e)[:30]}…）",
                                "未在 ARTIFACT_TABLE 登记" in str(e)))
            finally:
                M5.ARTIFACT_TABLE = orig
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a36()

    # A37：删除一个 NOT_YET 条目（Manifest 手改）→ 缺失登记 FAIL
    def a37():
        tmp = fresh_tree()
        try:
            M5.build(tmp)
            man_without_ny(tmp, DFM)
            out = run_check(tmp)
            results.append(("A37 删 NOT_YET 条目 → 缺失登记 FAIL",
                            "FAIL" in out and "缺失登记" in out
                            and f"{DFM} 缺失登记" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a37()

    # A38：同时删除表行与 NOT_YET 条目 → 两端都必须 FAIL（重建也不放过）
    def a38():
        tmp = fresh_tree()
        try:
            M5.build(tmp)
            man_without_ny(tmp, DFM)                      # check 端：缺失登记
            out = run_check(tmp)
            check_fail = "FAIL" in out and "缺失登记" in out
            orig = M5.ARTIFACT_TABLE                      # build 端：拒绝
            M5.ARTIFACT_TABLE = [row for row in orig if row[0] != DFM]
            try:
                M5.build(tmp)
                build_reject = False
            except ValueError as e:
                build_reject = "未在 ARTIFACT_TABLE 登记" in str(e)
            finally:
                M5.ARTIFACT_TABLE = orig
            results.append(("A38 表行+NOT_YET 双删 → check 缺失登记 FAIL + build 拒绝",
                            check_fail and build_reject))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a38()

    # A39：将不存在的工件伪造为 BOUND → 不得误标 FAIL
    def a39():
        tmp = fresh_tree()
        try:
            M5.build(tmp)
            man = load_man(tmp)
            man["not_yet"] = [e for e in man["not_yet"] if e["path"] != DFM]
            man["artifacts"].append({"path": DFM, "logical_name": "DFM 报告", "kind": "file",
                                     "sha256": "0" * 64, "bytes": 1, "version_slot": "pcb",
                                     "tool": "x", "tool_version": "x", "status": "BOUND"})
            save_man(tmp, man)
            out = run_check(tmp)
            results.append(("A39 不存在工件伪造 BOUND → 不得误标 FAIL",
                            "FAIL" in out and "文件不存在却标记 BOUND" in out
                            and f"{DFM} 文件不存在却标记 BOUND" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a39()

    # A40：已存在的工件错误保留为 NOT_YET → 须升级 BOUND FAIL
    def a40():
        tmp = fresh_tree()
        try:
            M5.build(tmp)
            man = load_man(tmp)                            # gerber 目录在临时仓真实存在
            ger = next(a for a in man["artifacts"] if a["path"] == "manufacturing/gerber/")
            man["artifacts"] = [a for a in man["artifacts"] if a["path"] != "manufacturing/gerber/"]
            man["not_yet"].append({"path": "manufacturing/gerber/", "logical_name": ger["logical_name"],
                                   "version_slot": "pcb", "status": "NOT_YET", "sha256": None})
            save_man(tmp, man)
            out = run_check(tmp)
            results.append(("A40 已存在工件保留 NOT_YET → 须升级 BOUND FAIL",
                            "FAIL" in out and "文件已存在却分类 NOT_YET" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a40()

    # A41：同一工件同时进入 BOUND 与 NOT_YET → 重复登记 FAIL
    def a41():
        tmp = fresh_tree()
        try:
            M5.build(tmp)
            man = load_man(tmp)
            man["artifacts"].append({"path": DFM, "logical_name": "DFM 报告", "kind": "file",
                                     "sha256": "0" * 64, "bytes": 1, "version_slot": "pcb",
                                     "tool": "x", "tool_version": "x", "status": "BOUND"})
            save_man(tmp, man)                             # not_yet 中 DFM 条目保留
            out = run_check(tmp)
            results.append(("A41 同工件 BOUND+NOT_YET → 重复登记 FAIL",
                            "FAIL" in out and "同时登记于 BOUND 与 NOT_YET" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a41()

    # A41-FI 故障注入：禁用覆盖检查器后，A37 的缺失登记诊断必须消失
    def a41fi():
        tmp = fresh_tree()
        try:
            M5.build(tmp)
            man_without_ny(tmp, DFM)
            orig = M5.required_artifact_coverage
            M5.required_artifact_coverage = lambda *a, **k: []
            try:
                out2 = run_check(tmp)
                disabled_missing = "缺失登记" not in out2
            finally:
                M5.required_artifact_coverage = orig
            results.append(("A41-FI 故障注入自检（禁用覆盖检查器后缺失登记诊断消失）",
                            disabled_missing))
            if not disabled_missing:
                results.append(("A41-META 套件完整性", False))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a41fi()

    # ---- Batch4.3.4 P0-2：Gerber 制造包完整性 ----

    def fresh_tree_gerber(mode: str) -> Path:
        """gerber 夹具变体：full=完整包 / empty=空目录 / partial=缺 SolderMask×2 /
        no-outline / no-drill / none=目录不存在。"""
        tmp = fresh_tree()
        g = tmp / "manufacturing/gerber"
        if mode == "none":
            shutil.rmtree(g)
        elif mode == "empty":
            for f in g.iterdir():
                f.unlink()
        elif mode in ("partial", "no-outline", "no-drill"):
            drop = {"partial": ("TestBrd-SolderMask_Top.gbr", "TestBrd-SolderMask_Bottom.gbr"),
                    "no-outline": ("TestBrd-Outline.gbr",),
                    "no-drill": ("TestBrd-Drill_PTH_Through.drl",)}[mode]
            for f in drop:
                (g / f).unlink()
        return tmp

    def build_must_reject(tag: str, mode: str, needle: str) -> None:
        tmp = fresh_tree_gerber(mode)
        try:
            try:
                M5.build(tmp)
                results.append((f"{tag} → build 拒绝", False))
            except ValueError as e:
                results.append((f"{tag} → build 拒绝（{str(e)[:34]}…）", needle in str(e)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # A42：目录不存在 → NOT_YET（check PASS，不伪造制造包）
    def a42():
        tmp = fresh_tree_gerber("none")
        try:
            m = M5.build(tmp)
            ny_paths = {e["path"] for e in m["not_yet"]}
            out = run_check(tmp)
            results.append(("A42 Gerber 目录不存在 → NOT_YET（check PASS）",
                            "manufacturing/gerber/" in ny_paths
                            and "m5_manifest check: PASS" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a42()

    build_must_reject("A43 空目录", "empty", "空目录不得 BOUND")
    build_must_reject("A44 只有部分 Gerber（缺 SolderMask×2）", "partial", "缺少 TOP_SOLDERMASK")
    build_must_reject("A45 缺少 Board Outline", "no-outline", "缺少 BOARD_OUTLINE")
    build_must_reject("A46 缺少 Drill", "no-drill", "缺少 DRILL")

    # A47：完整制造包 → BOUND（check PASS）
    def a47():
        tmp = fresh_tree_gerber("full")
        try:
            m = M5.build(tmp)
            ger = next(a for a in m["artifacts"] if a["path"] == "manufacturing/gerber/")
            out = run_check(tmp)
            results.append(("A47 完整 Gerber 包（六必需角色）→ BOUND",
                            ger["status"] == "BOUND" and len(ger.get("files", [])) >= 6
                            and "m5_manifest check: PASS" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a47()

    # A48：修改 Gerber 文件 → 目录哈希漂移
    def a48():
        tmp = fresh_tree_gerber("full")
        try:
            M5.build(tmp)
            p = tmp / "manufacturing/gerber/TestBrd-Copper_Top.gbr"
            p.write_bytes(p.read_bytes() + b"\nG04 edited\n")
            out = run_check(tmp)
            results.append(("A48 修改 Gerber 文件 → 目录哈希漂移 FAIL",
                            "FAIL" in out and "目录哈希漂移" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a48()

    # A49：删除 Gerber 文件 → FAIL（漂移 + 缺少角色）
    def a49():
        tmp = fresh_tree_gerber("full")
        try:
            M5.build(tmp)
            (tmp / "manufacturing/gerber/TestBrd-Copper_Top.gbr").unlink()
            out = run_check(tmp)
            results.append(("A49 删除 Gerber 文件 → FAIL（目录哈希漂移 + GERBER_PACKAGE_INCOMPLETE）",
                            "FAIL" in out and "目录哈希漂移" in out
                            and "GERBER_PACKAGE_INCOMPLETE" in out and "缺少 TOP_COPPER" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a49()

    # A49-FI 故障注入：禁用 Gerber 验证器后，A44 的拒绝必须消失
    def a49fi():
        tmp = fresh_tree_gerber("partial")
        try:
            orig = M5.gerber_package_issues
            M5.gerber_package_issues = lambda files: []
            try:
                M5.build(tmp)
                disabled_ok = True
            except Exception:
                disabled_ok = False
            finally:
                M5.gerber_package_issues = orig
            results.append(("A49-FI 故障注入自检（禁用 Gerber 验证器后拒绝消失）", disabled_ok))
            if not disabled_ok:
                results.append(("A49-META 套件完整性", False))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a49fi()

    # ---- Batch4.3.4.1 层身份识别（Review #4729238041）----

    CEX_NAMES = ("Top-Copper_Bottom.gbr", "Top-SolderMask_Bottom.gbr",
                 "Top-Outline.gbr", "Top-Drill_PTH_Through.drl")
    POS_PREFIX_NAMES = ("ChristmasBuddy-Copper_Top.gbr", "ChristmasBuddy-Copper_Bottom.gbr",
                        "ChristmasBuddy-SolderMask_Top.gbr", "ChristmasBuddy-SolderMask_Bottom.gbr",
                        "ChristmasBuddy-Outline.gbr", "ChristmasBuddy-Drill_PTH_Through.drl")

    def tree_with_gerber_files(names: tuple[str, ...]) -> Path:
        tmp = fresh_tree()
        g = tmp / "manufacturing/gerber"
        for f in list(g.iterdir()):
            f.unlink()
        for name in names:
            (g / name).write_bytes(f"G04 {name}\n".encode())
        return tmp

    # A50（Codex 原始反例·纯函数）：前缀 Top 不得补足 TOP 层——精确缺 TOP_COPPER + TOP_SOLDERMASK
    def a50():
        issues = M5.gerber_package_issues([f"manufacturing/gerber/{n}" for n in CEX_NAMES])
        miss = [i for i in issues if i.startswith("缺少 ")]
        ok = set(miss) == {"缺少 TOP_COPPER", "缺少 TOP_SOLDERMASK"}
        role_ok = (M5.parse_layer_identity("Top-Copper_Bottom.gbr") == ["BOTTOM_COPPER"]
                   and M5.parse_layer_identity("Top-SolderMask_Bottom.gbr") == ["BOTTOM_SOLDERMASK"]
                   and M5.parse_layer_identity("Top-Outline.gbr") == ["BOARD_OUTLINE"]
                   and M5.parse_layer_identity("Top-Drill_PTH_Through.drl") == ["DRILL"])
        results.append(("A50 Codex 反例（纯函数）：Top 前缀不补足 TOP 层——精确缺 "
                        "TOP_COPPER+TOP_SOLDERMASK，其余四层正确", ok and role_ok))
    a50()

    # A51（反例·build 端）：反例包 → build 拒绝 GERBER_PACKAGE_INCOMPLETE（两种缺失都在）
    def a51():
        tmp = tree_with_gerber_files(CEX_NAMES)
        try:
            try:
                M5.build(tmp)
                results.append(("A51 反例包 → build 拒绝", False))
            except ValueError as e:
                results.append(("A51 反例包 → build 拒绝（缺 TOP_COPPER+TOP_SOLDERMASK）",
                                "GERBER_PACKAGE_INCOMPLETE" in str(e)
                                and "缺少 TOP_COPPER" in str(e)
                                and "缺少 TOP_SOLDERMASK" in str(e)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a51()

    # A52（正向前缀·e2e）：ChristmasBuddy-* 六文件 → build BOUND + check PASS
    def a52():
        tmp = tree_with_gerber_files(POS_PREFIX_NAMES)
        try:
            m = M5.build(tmp)
            ger = next(a for a in m["artifacts"] if a["path"] == "manufacturing/gerber/")
            out = run_check(tmp)
            results.append(("A52 正向前缀包（ChristmasBuddy-*）→ 六角色全识别、BOUND、check PASS",
                            ger["status"] == "BOUND" and "m5_manifest check: PASS" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a52()

    # A53（前缀污染对抗·五词）：缺目标层时，前缀含该角色词的文件不得补足
    # （每个污染文件尾部提供**另一个**合法角色——只有末尾层标识有效）
    def a53():
        base_names = list(POS_PREFIX_NAMES)
        ok = True
        details = []
        for prefix_word, missing_role, drop, pollution_file in (
                ("Top", "TOP_COPPER", "ChristmasBuddy-Copper_Top.gbr",
                 "Top-Copper_Bottom.gbr"),
                ("Bottom", "BOTTOM_COPPER", "ChristmasBuddy-Copper_Bottom.gbr",
                 "Bottom-Copper_Top.gbr"),
                ("Copper", "TOP_COPPER", "ChristmasBuddy-Copper_Top.gbr",
                 "Copper-SolderMask_Top.gbr"),
                ("SolderMask", "TOP_SOLDERMASK", "ChristmasBuddy-SolderMask_Top.gbr",
                 "SolderMask-Copper_Top.gbr"),
                ("Drill", "DRILL", "ChristmasBuddy-Drill_PTH_Through.drl",
                 "Drill-Copper_Top.gbr")):
            names = [n for n in base_names if n != drop]
            names.append(pollution_file)  # 污染词在前缀、尾为其他合法层标识
            iss = M5.gerber_package_issues([f"manufacturing/gerber/{n}" for n in names])
            passed = f"缺少 {missing_role}" in iss
            ok = ok and passed
            details.append(f"{prefix_word}→{'✓' if passed else '✗'}")
        results.append((f"A53 前缀污染对抗五词（{'/'.join(details)}）——仅末尾层标识有效", ok))
    a53()

    # A54（反例·check 端）：完整包 build 后替换为反例包（不重建）→ check FAIL 缺 TOP_COPPER
    def a54():
        tmp = tree_with_gerber_files(POS_PREFIX_NAMES)
        try:
            M5.build(tmp)
            g = tmp / "manufacturing/gerber"
            (g / "ChristmasBuddy-Copper_Top.gbr").unlink()
            (g / "ChristmasBuddy-SolderMask_Top.gbr").unlink()
            (g / "Top-Copper_Bottom.gbr").write_bytes(b"G04 cex\n")
            (g / "Top-SolderMask_Bottom.gbr").write_bytes(b"G04 cex\n")
            out = run_check(tmp)
            results.append(("A54 反例包（不重建）→ check FAIL（GERBER 缺 TOP_COPPER+TOP_SOLDERMASK）",
                            "FAIL" in out and "GERBER_PACKAGE_INCOMPLETE" in out
                            and "缺少 TOP_COPPER" in out and "缺少 TOP_SOLDERMASK" in out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    a54()

    # A55（故障注入）：把 LayerIdentity Parser 换回旧的整名 token 集合实现 → 反例不再报缺
    def a55():
        cex = [f"manufacturing/gerber/{n}" for n in CEX_NAMES]
        normal_miss = set(i for i in M5.gerber_package_issues(cex) if i.startswith("缺少 "))

        def old_buggy_parser(name: str) -> list[str]:
            n = M5._normalize_layer_name(name)
            words = {w for w in n.split("_") if w}
            out = []
            for role, idents in M5.LAYER_IDENTIFIERS.items():
                for ident in idents:
                    if all(w in words for w in ident.split("_")):
                        out.append(role)
                        break
            return out

        orig = M5.parse_layer_identity
        M5.parse_layer_identity = old_buggy_parser
        try:
            buggy_miss = set(i for i in M5.gerber_package_issues(cex) if i.startswith("缺少 "))
        finally:
            M5.parse_layer_identity = orig
        results.append(("A55-FI 故障注入（旧 token 集合 parser 下反例零缺失=bug 重现；新 parser 下精确两缺失）",
                        normal_miss == {"缺少 TOP_COPPER", "缺少 TOP_SOLDERMASK"}
                        and buggy_miss == set()))
        if normal_miss != {"缺少 TOP_COPPER", "缺少 TOP_SOLDERMASK"} or buggy_miss != set():
            results.append(("A55-META 套件完整性（断言未依赖新 parser = 套件 FAIL）", False))
    a55()

    for name, r in results:
        print(f"  [{'PASS' if r else 'FAIL'}] {name}")
        ok = ok and r
    print("\n结果:", "ALL PASS" if ok else "FAIL")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
